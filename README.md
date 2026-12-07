# MerchantAssist AI — Asynchronous Multi-Agent Support Triage Engine

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)
![Redis](https://img.shields.io/badge/Redis_Queue_(RQ)-DC382D?style=flat&logo=redis&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-1C3C3C?style=flat)
![Google Gemini](https://img.shields.io/badge/Google_Gemini-3.8_Flash-4285F4?style=flat&logo=google&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat&logo=docker&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/CI%2FCD-GitHub_Actions-2088FF?style=flat&logo=github-actions&logoColor=white)
![AWS EC2](https://img.shields.io/badge/AWS-EC2-FF9900?style=flat&logo=amazon-aws&logoColor=white)

An event-driven, asynchronous AI backend that triages, routes, and resolves merchant support tickets using **FastAPI**, **Redis & Python RQ**, **LangGraph**, and **Google Gemini**, containerized with **Docker Compose** and continuously deployed to **AWS EC2** via **GitHub Actions**.

> **Project Status (Phase 1 Hardened Core — Preparing for Phase 2 RAG):**
> This repository implements the **modular, production-hardened asynchronous core** of the system—featuring dependency injection, fail-closed multi-agent routing, input/prompt-injection guardrails, 20 offline unit tests, and automated CI/CD. Upcoming iterations will integrate **Retrieval-Augmented Generation (RAG)** over live merchant policy knowledge bases.

---

## 1. The Engineering Problem & Solution

### The Problem: Synchronous LLM Bottlenecks
In payment gateways and merchant platforms (e.g., Razorpay, Stripe), thousands of merchants submit support tickets simultaneously regarding stuck settlements, failed webhooks, or 500 server errors. Calling an LLM directly inside a synchronous HTTP `POST` request blocks the web server thread for **5 to 15 seconds** per ticket, quickly exhausting worker threads and causing cascading timeouts under load.

### The Solution: Decoupled Producer–Consumer Architecture
**MerchantAssist AI** decouples ticket ingestion from AI inference:
1. **Validated, Non-Blocking Ingestion:** FastAPI strictly validates incoming merchant payloads via Pydantic (`TicketRequest`), assigns a unique `ticket_id` (UUID4), enqueues the job into **Redis**, and immediately returns `"status": "queued"`.
2. **Background Multi-Agent Execution:** An isolated **Python RQ Worker** pops jobs from Redis (FIFO) and runs a **LangGraph `StateGraph`** workflow. A fail-closed Router Agent normalizes classification (`BILLING`, `TECHNICAL`, or `UNCLASSIFIED`) and routes tickets to specialized domain sub-agents—or deterministically escalates ambiguous/suspicious tickets without calling the LLM a second time.
3. **Explicit Lifecycle & Idempotent Polling:** Completed resolutions are stored in Redis under a namespaced key (`result:{ticket_id}`) with a 1-hour TTL (`ex=3600`). `GET /api/tickets/{ticket_id}` tracks full RQ job states (`queued`, `processing`, `completed`, `failed`, `404` unknown ticket, `410` expired result) and supports safe repeated reads without deleting data on `GET`.

---

## 2. System Architecture & Data Flow

```text
[Client / Merchant System (tests/manual_client.py or Swagger UI)]
   │
   ├──► 1. POST /api/tickets (merchant_id, issue_text)
   │         │
   │         ▼
   │    [FastAPI Web Server (app/main.py)]
   │      • Validates payload via Pydantic (app/schemas.py: regex + length caps)
   │      • Generates UUID4 ticket_id & reuses cached Redis pool (app/redis_client.py)
   │      • Enqueues job into Redis Queue ("support_tickets") with job_id=ticket_id
   │      • Instantly returns {"ticket_id": "...", "status": "queued"}
   │
   │    =======================================================================
   │    ASYNC BACKGROUND PIPELINE (Decoupled from HTTP Thread)
   │
   │    [Isolated Redis Broker] ──► [RQ Worker (app/worker.py)]
   │    (Internal network, AOF)          │
   │                                     ▼ Invokes LangGraph (app/agent/graph.py)
   │                            ┌──────────────────────────┐
   │                            │       router_node        │
   │                            │ (XML-delimited + strict  │
   │                            │   category allowlist)    │
   │                            └────────────┬─────────────┘
   │                                         │ Fail-Closed Conditional Edge
   │                    ┌────────────────────┼────────────────────┐
   │                    ▼                    ▼                    ▼
   │          ┌──────────────────┐ ┌──────────────────┐ ┌────────────────────┐
   │          │   billing_node   │ │    tech_node     │ │  escalation_node   │
   │          │ (Settlement &    │ │ (500 Errors, API │ │ (Deterministic —   │
   │          │  Refund Policy)  │ │  Key & Webhooks) │ │  NO second LLM)    │
   │          └────────┬─────────┘ └────────┬─────────┘ └─────────┬──────────┘
   │                   └────────────────────┼─────────────────────┘
   │                                        ▼
   │                  Writes JSON to Redis (`result:{ticket_id}`, ex=3600)
   │    =======================================================================
   │
   └──► 2. GET /api/tickets/{ticket_id} (Idempotent Polling)
             │
             ├──► Unknown ID:       HTTP 404 Not Found
             ├──► Queued / Started: {"status": "queued"} / {"status": "processing"}
             ├──► Worker Failed:    {"status": "failed"}
             ├──► Completed:        {"status": "completed", ...} (re-readable until TTL)
             └──► Result Expired:   HTTP 410 Gone
```

---

## 3. Key Engineering Highlights

- **Modular Package & Dependency Injection:** Cleanly separated into `app/main.py`, `app/worker.py`, `app/config.py` (`pydantic-settings`), `app/schemas.py`, `app/redis_client.py` (`@lru_cache` connection pool reuse), and the `app/agent/` subpackage (`state`, `prompts`, `nodes`, `graph`, `llm`).
- **Fail-Closed Routing & Prompt-Injection Guardrails:**
  - Strict Pydantic validation rejects whitespace-only payloads, caps `issue_text` at 2,000 characters, and restricts `merchant_id` to `^[a-zA-Z0-9_-]+$` (max 64 chars).
  - Untrusted ticket text is wrapped in `<merchant_issue>` XML delimiters with angle-bracket escaping (`<`/`>` $\rightarrow$ `&lt;`/`&gt;`).
  - `normalize_category()` enforces a strict allowlist (`BILLING`, `TECHNICAL`); any unrecognized or injected output routes to a deterministic `escalation_node` without making another LLM call.
- **Pluggable LLM Provider Boundary (`app/agent/llm.py`):** Defines an `LLMClient` `Protocol` with Gemini primary $\rightarrow$ backup `.with_fallbacks()` resilience, timeouts, and retries—keeping all test doubles strictly inside `tests/` and out of production `app/` code.
- **Hardened Redis Deployment (`docker-compose.yml`):** Isolated inside Docker's internal network (no public port `6379` exposure), AOF persistence on a named Docker volume (`redis_data`), a 256 MB memory cap (`--maxmemory-policy noeviction`), and container health checks (`condition: service_healthy`).
- **Automated Testing & CI/CD (`GitHub Actions` $\rightarrow$ `AWS EC2`):**
  - **20 Offline Unit Tests (`pytest`):** Covers multi-block Gemini extraction, fail-closed routing, delimiter escaping, FastAPI lifecycle states (`404`/`410`/`queued`/`processing`/`failed`/`completed`), Redis TTL, and parametrized input validation using `FakeLLM` and `fakeredis`.
  - **Continuous Integration (CI):** Runs on every Pull Request and push to `main`—executes `ruff` linting, `pytest`, and an end-to-end Docker Compose smoke test (using `docker-compose.ci.yml` to mount `tests/ci_worker.py` read-only) with readiness retries and full ticket polling.
  - **Continuous Deployment (CD):** Gated strictly to merges on `main` (`if: github.event_name == 'push' && github.ref == 'refs/heads/main'`) with `set -e` fail-fast SSH deployment to AWS EC2.

---

## 4. Accessing the FastAPI Interface (`/docs`)

FastAPI automatically generates an interactive **OpenAPI (Swagger UI)** dashboard where you can inspect schemas and trigger the asynchronous pipeline directly from your browser:

- **Live AWS Cloud Deployment:** `http://<AWS_EC2_PUBLIC_IP>:8000/docs`
- **Local Development:** `http://localhost:8000/docs`

### How to Test via Swagger UI
1. Expand **`POST /api/tickets`**, click **Try it out**, pick one of the built-in examples (or enter a `merchant_id` and `issue_text`), and click **Execute**.
2. Copy the returned `ticket_id` UUID from the response body.
3. Expand **`GET /api/tickets/{ticket_id}`**, paste the `ticket_id`, and click **Execute** to track status transitions until `"status": "completed"` returns the AI resolution.

---

## 5. Repository Structure

```text
merchantAssistantAI/
├── .github/
│   └── workflows/
│       └── deploy.yml          # GitHub Actions CI (Ruff, Pytest, Docker smoke) & AWS CD
├── app/
│   ├── agent/
│   │   ├── __init__.py         # Public package facade exports
│   │   ├── graph.py            # LangGraph StateGraph wiring
│   │   ├── llm.py              # LLMClient protocol & Gemini fallback factory
│   │   ├── nodes.py            # Node factories, extract_text, fail-closed routing & escalation
│   │   ├── prompts.py          # XML-delimited, injection-hardened prompt builders
│   │   └── state.py            # TicketState TypedDict schema
│   ├── config.py               # Centralized Pydantic BaseSettings
│   ├── main.py                 # FastAPI endpoints & Depends() injection
│   ├── redis_client.py         # Cached shared Redis connection pool
│   ├── schemas.py              # Validated Pydantic API schemas
│   └── worker.py               # RQ background consumer & Redis TTL persistence
├── tests/
│   ├── ci_worker.py            # CI-only RQ worker harness wired to FakeLLM
│   ├── fakes.py                # Shared FakeLLM & FakeResponse test doubles
│   ├── manual_client.py        # Local automated polling client script
│   ├── test_agent.py           # Routing, extraction, provider & guardrail unit tests
│   └── test_api.py             # FastAPI lifecycle, TTL & input-validation tests
├── Dockerfile                  # Python 3.12-slim image with layer caching
├── docker-compose.yml          # Production stack (isolated Redis + API + Worker)
├── docker-compose.ci.yml       # CI-only worker override (mounts tests/ read-only)
├── requirements.txt            # Production Python dependencies
├── requirements-dev.txt        # Dev & CI dependencies (pytest, fakeredis, httpx, ruff)
├── .dockerignore               # Excludes tests/, dev deps, .env & caches from prod image
└── .gitignore                  # Protects secrets (.env) and local artifacts from Git
```

---

## 6. Running the Project Locally

### Option A: Run with Docker Compose (Recommended)

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/Priyaranjanpadhan/merchantAssistantAI.git](https://github.com/Priyaranjanpadhan/merchantAssistantAI.git)
   cd merchantAssistantAI
   ```
2. **Create your `.env` file:**
   ```bash
   echo "GEMINI_API_KEY=your_google_gemini_api_key" > .env
   ```
3. **Build and start all 3 containers (`redis`, `api`, `worker`):**
   ```bash
   docker compose up -d --build
   ```
4. **Access the API:**
   - Interactive Swagger UI: `http://localhost:8000/docs`
   - Or run the polling script in a separate terminal:
     ```bash
     python3 tests/manual_client.py
     ```

### Option B: Run Offline Tests & Linter (No Docker or API Key Needed)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# Run Ruff linter and all 20 offline unit tests
ruff check app tests
python -m pytest -v
```

### Option C: Run Manually with Python Virtual Environment

1. **Start Redis via Docker:**
   ```bash
   docker run -d --name merchant-redis -p 6379:6379 redis:7-alpine
   ```
2. **Start the FastAPI Server (Terminal 1):**
   ```bash
   uvicorn app.main:app --reload
   ```
3. **Start the RQ Background Worker (Terminal 2):**
   ```bash
   # On Linux:
   rq worker support_tickets

   # On macOS (avoids Objective-C fork() safety crashes):
   rq worker -w rq.SimpleWorker support_tickets
   ```
4. **Run the Polling Client (Terminal 3):**
   ```bash
   python3 tests/manual_client.py
   ```

---

## 7. CI/CD & AWS EC2 Deployment Setup

The `.github/workflows/deploy.yml` pipeline runs in two stages:

1. **Continuous Integration (`build-and-test` — runs on Pull Requests & pushes to `main`):** Installs dependencies, runs `ruff check app tests`, executes all 20 `pytest` unit tests, builds the Docker stack with `docker-compose.ci.yml`, waits for `/docs` readiness, submits a real ticket via `POST /api/tickets`, and polls `GET /api/tickets/{id}` until `"completed"`.
2. **Continuous Deployment (`deploy-to-aws` — pushes/merges to `main` ONLY):** Connects to EC2 over SSH (`set -e` fail-fast), pulls `main`, writes the production `GEMINI_API_KEY` to `.env`, rebuilds and restarts containers (`sudo docker compose up -d --build`), and prunes unused images.

### EC2 Prerequisites

- Ubuntu with the `ubuntu` SSH user, Git, Docker Engine, and Docker Compose plugin (`docker compose`)
- AWS Security Group allowing inbound TCP port `8000` (API) and port `22` (SSH) — **port `6379` must NOT be exposed publicly**

Add the following Repository Secrets under **GitHub Settings $\rightarrow$ Secrets and variables $\rightarrow$ Actions**:

| Secret Name | Description |
| :--- | :--- |
| `EC2_HOST` | Public IPv4 address of the target AWS EC2 instance |
| `EC2_SSH_KEY` | Full contents of the `.pem` private key for the `ubuntu` user |
| `GEMINI_API_KEY` | Production Google Gemini API key injected into `.env` on EC2 |

### Deployment Troubleshooting

- **`Error: missing server host`:** Verify the secret is named `EC2_HOST` and contains the EC2 public IPv4 address or public DNS name.
- **`ssh: no key found` / `Permission denied (publickey)`:** Ensure `EC2_SSH_KEY` contains the full private `.pem` file (including `BEGIN`/`END` lines), username is `ubuntu`, and Security Group allows TCP port `22`.
- **Containers start but API is unreachable:** Confirm port `8000` is open in the EC2 Security Group and inspect logs:
  ```bash
  sudo docker compose ps
  sudo docker compose logs --tail=100 api worker redis
  ```
- **Inspecting isolated Redis inside Docker:** Because port `6379` is intentionally not published to the host, connect through Docker directly:
  ```bash
  sudo docker compose exec redis redis-cli ping
  ```