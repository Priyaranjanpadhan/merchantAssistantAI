---
doc_id: tech-server-500-v1
category: TECHNICAL
version: 1.0
status: active
---
# Handling 500 Internal Server Errors & Outages

If the payment API returns HTTP `500`, `502`, or `503` errors:

1. Direct the merchant to check our live status page at `status.merchantassist.io` for active incidents.
2. Advise them to implement **exponential backoff retries** (starting with a 5-minute retry window for batch jobs, or 2s/4s/8s for real-time checkouts) using an **idempotency key** so customers are never double-charged.