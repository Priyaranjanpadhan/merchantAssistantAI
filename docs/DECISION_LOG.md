# Engineering Decision & Known-Issues Log

Tracks deliberate Phase 1 trade-offs and known production gaps deferred to later phases so RAG work is not blocked by premature optimization.

## Known Issues Deferred by Phase

### Concurrency & State
- **Blocking Redis/RQ calls inside `async def` FastAPI routes (`app/main.py`):** Both endpoints are declared `async def` but call synchronous `redis-py` and `rq` methods, which can block the ASGI event loop under high concurrency. *Plan:* Keep as-is and prove the bottleneck quantitatively during Phase 5 load testing before switching routes to sync `def` (threadpool) or async Redis.
- **Two sources of truth for ticket results:** RQ stores job return values internally while `app/worker.py` also writes `result:{ticket_id}` to Redis. *Plan:* Decide on a single canonical result store when implementing Phase 2 reliability/persistence.
- **Redis memory backpressure:** When Redis reaches `--maxmemory 256mb` (`noeviction`), enqueue writes fail and `POST /api/tickets` currently returns HTTP `500`. *Plan:* Catch `redis.exceptions.ResponseError` / OOM errors and return a deliberate HTTP `503 Service Unavailable`.

### Phase 2 — Reliability
- Add explicit RQ job timeouts, retry policies with backoff, and a dead-letter queue (DLQ) for permanently failing tickets.
- Support client-supplied idempotency keys on `POST /api/tickets` to prevent duplicate ticket enqueueing on client retries.
- Attach a safe, sanitized failure reason (not raw stack traces) when `GET /api/tickets/{ticket_id}` returns `"status": "failed"`.

### Phase 5 — Deployment & Operations
- Build and tag Docker images by commit SHA in GitHub Actions (push to container registry) instead of building in place on AWS EC2.
- Add a post-deploy health check, rollback strategy, and GitHub Actions concurrency guard so overlapping merges cannot race during deployment.
- Add a container `healthcheck` to the `api` service and run `api` and `worker` containers as a non-root user.
- Expand CI beyond `SimpleWorker` + `FakeLLM` to exercise the production forking `Worker` path and scheduled/gated live Gemini smoke checks.

### Phase 6 — Security
- Add API authentication, per-merchant authorization on `GET /api/tickets/{ticket_id}` (preventing IDOR access by anyone holding a `ticket_id`), rate limiting, and HTTPS/TLS termination.
- Restrict public exposure of `/docs` in production.
- Add post-generation output validation so specialist nodes (especially billing) cannot promise refunds or actions outside retrieved policy bounds.

### Phase 7 — Observability
- Replace `print()` calls in `app/worker.py` with structured JSON logging and correlation IDs (`ticket_id` / request ID) across API and worker logs.