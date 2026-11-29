import fakeredis
import pytest
from fastapi.testclient import TestClient
from rq import Queue

from app.config import settings
from app.main import app
from app.worker import get_redis_conn, process_tickets


class FakeAgent:
    def invoke(self, state: dict) -> dict:
        return{
            **state,
            "category": "BILLING",
            "resolution": "Mock resolution: wait 3 business days for settlement."
        }


@pytest.fixture
def fake_redis():
    """
    Runs before each test: creates a fresh in-memory FakeRedis and swaps it
    into FastAPI's Depends(get_redis_conn) battery slot.
    Runs after each test: clears the override cleanly.
    """
    redis_client = fakeredis.FakeRedis()
    app.dependency_overrides[get_redis_conn] = lambda: redis_client
    yield redis_client
    app.dependency_overrides.clear()


@pytest.fixture
def client(fake_redis):
    """Creates a TestClient already wired to the fake_redis fixture"""
    return TestClient(app)

# Test 1: Does POST /api/tickets return 'queued' AND actually add a job to RQ?
def test_create_ticket_enqueues_job(client, fake_redis):
    response = client.post(
        "/api/tickets",
        json={
            "merchant_id": "gyana",
            "issue_text": "My 500rs payment is stuck."
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "queued"
    assert data["merchant"] == "gyana"
    assert "ticket_id" in data

    # verify RQ actually received 1 job inside our fake Redis queue!
    queue = Queue(settings.queue_name, connection=fake_redis)
    assert len(queue) == 1

# Test 2: Does GET return 'processing' when the worker hasn't finished yet?
def test_get_ticket_returns_processing_before_worker_finished(client):
    response = client.get("/api/tickets/non-existent-id-123")
    assert response.status_code == 200
    assert response.json() == {
        "ticket_id": "non-existent-id-123",
        "status": "processing"
    }

# Test 3: Does the worker save the result to Redis WITH a 1-hour TTL?
def test_worker_saves_result_with_ttl(fake_redis):
    ticket_id = "ticket-ttl-test"

    result = process_tickets(
        ticket_id=ticket_id,
        merchant_id="gyana",
        issue_text="Money deducted but not credited.",
        agent=FakeAgent(),
        redis_conn=fake_redis
    )

    assert result["status"] == "completed"
    assert result["category"] == "BILLING"

    # Check that Redis actually has a TTL set(not -1 which means never expire)
    ttl = fake_redis.ttl(f"result:{ticket_id}")
    assert 0 < ttl <= settings.result_ttl_seconds

def test_get_ticket_returns_completed_and_deletes_on_read(client, fake_redis):
    ticket_id = "ticket-delete-test"

    # Simulate the background worker finishing the ticket
    process_tickets(
        ticket_id=ticket_id,
        merchant_id="gyana",
        issue_text="Money deducted but not credited.",
        agent=FakeAgent(),
        redis_conn=fake_redis
    )

    # First GET: should return the full completed ticket
    first_response = client.get(f"/api/tickets/{ticket_id}")
    assert first_response.status_code == 200
    body = first_response.json()
    assert body["status"] == "completed"
    assert body["category"] == "BILLING"
    assert body["resolution"] == "Mock resolution: wait 3 business days for settlement."

    # verify Delete-on-Read: Key must be gone from redis RAM now
    assert fake_redis.get(f"result:{ticket_id}") is None

    # Second GET: since it was deleted, API should no longer find it
    second_response = client.get(f"/api/tickets/{ticket_id}")
    assert second_response.json()["status"] == "processing"