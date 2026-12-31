---
doc_id: tech-webhooks-apikeys-v1
category: TECHNICAL
version: 1.0
status: active
---
# API Key Failures & Webhook Delivery Issues

## Failing API Keys (HTTP 401 / 403)
- Verify the API secret key in the Developer Dashboard under **Settings -> API Keys**.
- Confirm the merchant is not using a **Test Mode** key (`sk_test_...`) against the **Live** endpoint (`api.merchantassist.io`).

## Missing Webhook Events
- Confirm the webhook endpoint URL is publicly accessible over **HTTPS** and returns HTTP `200 OK` within **5 seconds**.
- Verify the `X-Signature` HMAC-SHA256 header using the Webhook Secret from the dashboard. Failed deliveries are retried automatically up to **5 times** over 24 hours.