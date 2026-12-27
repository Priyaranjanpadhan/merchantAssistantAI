import json
from typing import Annotated
from uuid import uuid4

from fastapi import Body, Depends, FastAPI, HTTPException
from redis import Redis
from rq import Queue
from rq.job import JobStatus

from app.config import settings
from app.redis_client import get_redis_conn
from app.schemas import TicketRequest

app = FastAPI(title="MerchantAssist AI Backend", version="1.0.0")
# Dotted import path passed to RQ so FastAPI enqueues jobs without importing 
# app.worker, LangGraph, LangChain or future RAG libraries into API memory
PROCESS_TICKETS_JOB = "app.worker.process_tickets"

def get_ticket_queue(redis_conn: Annotated[Redis, Depends(get_redis_conn)]) -> Queue:
    """FastAPI dependency that builds the RQ queue using the injected Redis client."""
    return Queue(settings.queue_name, connection=redis_conn)

@app.post("/api/tickets")
async def generate_ticket(
        ticket: Annotated[
            TicketRequest,
            Body(
                examples={
                    "billing_stuck":{
                        "summary": "1. Billing: Stuck ₹500 Payment",
                        "value": {
                            "merchant_id": "gyana",
                            "issue_text": "My customer paid 500rs, money was deducted, but it never reached my account."
                        }
                    },
                    "billing_wrong_person":{
                        "summary": "2. Billing: Sent to wrong person",
                        "value": {
                            "merchant_id": "razor_merchant",
                            "issue_text": "I accidentally transferred 500rs to the wrong account, please reverse it."
                        }
                    },
                    "tech_server_down":{
                        "summary": "3. Technical: Payment server 500 error",
                        "value": {
                            "merchant_id": "razor_merchant",
                            "issue_text": "Your payment server is down and returning a 500 error."
                        }
                    },
                    "tech_webhook_fail": {
                        "summary": "4. Technical: API key / Webhook Failing",
                        "value": {
                            "merchant_id": "razor_merchant",
                            "issue_text": "My API key is failing and my webhook URL is not receiving events."
                        }
                    }
                }
            )
        ],
        ticket_queue: Annotated[Queue, Depends(get_ticket_queue)]
    ):
    # Generate a fresh ID every time a request hits this endpoint.
    unique_id = str(uuid4())

    # enqueue function to the queue
    ticket_queue.enqueue(
        PROCESS_TICKETS_JOB,
        unique_id,
        ticket.merchant_id,
        ticket.issue_text,
        job_id=unique_id,
        result_ttl=settings.result_ttl_seconds,
        failure_ttl=settings.result_ttl_seconds,
    )
    return {"ticket_id": unique_id, "status": "queued", "merchant": ticket.merchant_id}

@app.get("/api/tickets/{ticket_id}")
async def get_ticket_status(
    ticket_id: str,
    redis_conn: Annotated[Redis, Depends(get_redis_conn)],
    ticket_queue: Annotated[Queue, Depends(get_ticket_queue)],
):
    key = f"result:{ticket_id}"
    saved_data = redis_conn.get(key)

    if saved_data is not None:
        result_dict = json.loads(saved_data)
        return {
            "ticket_id": ticket_id,
            "status": "completed",
            "merchant_id": result_dict["merchant_id"],
            "category": result_dict["category"],
            "issue_text": result_dict["issue_text"],
            "resolution": result_dict["resolution"],
        }

    job = ticket_queue.fetch_job(ticket_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    job_status = job.get_status(refresh=True)
    if job_status in {JobStatus.FAILED, JobStatus.STOPPED, JobStatus.CANCELED}:
        return {"ticket_id": ticket_id, "status": "failed"}
    if job_status in {
        JobStatus.CREATED,
        JobStatus.QUEUED,
        JobStatus.DEFERRED,
        JobStatus.SCHEDULED,
    }:
        return {"ticket_id": ticket_id, "status": "queued"}
    if job_status == JobStatus.STARTED:
        return {"ticket_id": ticket_id, "status": "processing"}
    if job_status == JobStatus.FINISHED:
        raise HTTPException(
            status_code=410,
            detail="Ticket result has expired.",
        )

    raise HTTPException(status_code=500, detail="Unknown ticket job status.")
