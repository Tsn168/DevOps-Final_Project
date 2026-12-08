# Autonomous Trading Bot

> **CADT Year 4 T1 — DevOps Final Project 2026 (Microservices Application)**
> Team: **Reach** (lead) · **Inike** · **Somnang** · **Taingchhay** · **Rayu**

An autonomous crypto **paper-trading** bot. It pulls live market data, runs a trading strategy on that data, places *simulated* orders, and tracks a virtual portfolio, all without anyone stepping in. We split the system into independent microservices and build, ship and monitor it with DevOps practices: Docker, CI/CD, a container registry, cloud deployment, centralized logging and metrics.

> ⚠️ **Educational project. It uses no real money and is not financial advice.** Orders are simulated against live public market prices.

**Status:** 🛠️ Implementation in progress. Completed work is marked in the owner checklists below; this README remains the source of truth for project scope.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Key Decisions](#2-key-decisions)
3. [Microservices](#3-microservices)
4. [Architecture](#4-architecture)
5. [Technology Stack](#5-technology-stack)
6. [Repository Structure](#6-repository-structure)
7. [Testing Strategy](#7-testing-strategy)
8. [CI/CD Pipeline](#8-cicd-pipeline)
9. [Deployment](#9-deployment)
10. [Observability](#10-observability)
11. [Security (DevSecOps)](#11-security-devsecops)
12. [Team Roles &amp; Responsibilities](#12-team-roles--responsibilities)
13. [Project Plan / Milestones](#13-project-plan--milestones)
14. [Requirements Traceability Matrix](#14-requirements-traceability-matrix)
15. [Submission: Report &amp; Presentation](#15-submission-report--presentation)
16. [Project Links](#16-project-links)
17. [Risks &amp; Mitigations](#17-risks--mitigations)
18. [Conventions &amp; Definition of Done](#18-conventions--definition-of-done)

---

## 1. Project Overview

### Problem

Manual crypto trading is emotional, slow, and the market never closes (24/7). Beginners and students who want to learn algorithmic trading run into two problems: (a) testing a strategy with real money is risky, and (b) it's hard to tell what a bot is doing, and why, once it runs on its own.

### Solution

The **Autonomous Trading Bot** watches the market continuously, makes rule-based decisions (for example, a moving-average crossover), and executes them against a **virtual balance**. Every decision, order and price fetch is **logged and measured**, so the team can watch what the bot does on a Grafana dashboard and use logs to investigate any failure.

### Intended Users

| User                        | Need                                                               |
| --------------------------- | ------------------------------------------------------------------ |
| Students / beginner traders | Learn and test trading strategies safely, without real money       |
| Strategy developers         | Plug in a strategy and watch its paper performance (PnL, win rate) |
| Operators / DevOps team     | Deploy, monitor and troubleshoot a distributed system              |

### In Scope

- Live crypto market data (e.g. `BTC/USDT`, `ETH/USDT`) from a public exchange API
- At least one automated strategy (SMA crossover, with an optional RSI filter)
- Simulated order execution with basic risk rules
- Virtual portfolio: balances, positions, trade history, PnL
- REST APIs for every service, plus service-to-service communication
- **Web dashboard (frontend)** to watch and control the bot
- Full DevOps lifecycle: Docker → Compose → GitHub Actions CI → Jenkins CD → Docker Hub → staging → production → logs + metrics

### Out of Scope

- Real-money trading and real exchange accounts
- High-frequency trading, ML/AI price prediction
- User authentication / multi-tenant accounts (one demo portfolio)
- Mobile app
- Kubernetes (stretch goal only)

---

## 2. Key Decisions

| Decision                        | Choice                                                                                                                   | Why                                                                                                                                                        |
| ------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Trading mode**          | **Paper trading** on **live** public prices                                                                  | Safe to demo, needs no API keys or funds, graders can run it anytime                                                                                       |
| **Market**                | **Crypto** (Binance public market data via `ccxt`)                                                               | Trades 24/7, so the demo works at any hour; free public API, no key needed                                                                                 |
| **Backend**               | **Python 3.12 + FastAPI**                                                                                          | Best trading/data ecosystem (`ccxt`, `pandas`), built-in OpenAPI docs, easy Prometheus instrumentation, `pytest`                                     |
| **Service communication** | **Synchronous REST (HTTP/JSON)** for the main flow + **async events (RabbitMQ)** for notifications           | REST is required by the brief and simple to trace; one async path demonstrates both Week 6 communication patterns                                          |
| **Frontend**              | **React + Vite + TypeScript**, served by Nginx                                                                     | Most common choice, fast dev server, type safety; page per service so each owner builds their own                                                          |
| **Testing**               | **Everyone tests their own code** (no separate QA role)                                                            | Shift-left (Week 2): tests are written alongside features, so no one waits for others to finish before they can start                                      |
| **Databases**             | **PostgreSQL, one per service**                                                                                    | Each service owns its data (Week 6: decentralized data management)                                                                                         |
| **CI/CD**                 | **GitHub Actions** (PR CI) + **Jenkins** (CD: build → scan → publish → staging → approval → production) | Actions gives fast feedback on every PR; Jenkins is the industry-standard pipeline server and gives full control over environments, approvals and rollback |
| **Registry**              | **Docker Hub**                                                                                                     | Named in the brief; free public repos                                                                                                                      |
| **Hosting**               | **Two cloud VMs + Docker Compose** (VM 1: Jenkins + staging, VM 2: production)                                     | Simple real cloud deployment with a separate staging environment; falls back to one 8 GB VM                                                                |
| **Observability**         | **Prometheus + Grafana** (metrics), **Loki + Promtail** (logs)                                               | Named in the brief; open source; one Grafana UI for both                                                                                                   |

### Why not MT5 (MetaTrader 5)?

We looked at MT5 and decided **not to use it for the core project**:

- The official `MetaTrader5` Python package is **Windows-only**. It talks to a running MT5 desktop terminal on the same machine, so it **can't run in our Linux Docker containers, CI runners or cloud VM** without workarounds like Wine. That breaks the Docker/CI/CD requirements.
- It needs a broker account (even for a demo account) and mainly covers forex/CFDs, not native crypto.
- An **MCP server** is a way for an AI assistant (like Claude) to call tools. It isn't a runtime component a production trading service should depend on.

**Stretch idea:** the Trading Service talks to exchanges through a `BrokerAdapter` interface (`PaperBroker` by default). A `BinanceTestnetBroker` or an `MT5Broker` (on a Windows host) could be added later without changing the other services.

### Why microservices for this project?

Week 6 teaches *"don't start with microservices"*. We use them here because the course requires it, and because the domain splits cleanly into separate capabilities: **data ingestion**, **decision-making**, **execution** and **accounting**. These scale differently (data polling is constant, execution is bursty) and fail differently (if the exchange API goes down, the portfolio should still be readable).

---

## 3. Microservices

The system has **4 core REST services** plus **1 event-driven Notification Service** (the brief requires 2–3 minimum), plus a **web dashboard frontend**, with an API gateway as the single entry point. Each service has **one responsibility**, **its own database**, and **talks to at least one other service**.

### 3.1 Market Data Service — owner: **Inike**

**Responsibility:** Fetch live prices and OHLCV candles from the exchange and serve them to the other services.

- Polls Binance public API (via `ccxt`) every *N* seconds for configured symbols
- Stores candles in **`marketdata-db`**
- Applies a timeout and retries on exchange errors; serves the last cached price if the exchange is down
- The public Binance API base URL is configurable with `MARKETDATA_BINANCE_API_URL`; the local `.env` is ignored by Git and `.env.example` is safe to commit.

**Implemented:** The FastAPI service, database schema and Alembic migration, background polling, cached-price fallback, bounded exchange retries, health and Prometheus metrics endpoints, and the Market dashboard are in `backend/services/marketdata/` and `frontend/src/pages/market/`. See the [Market Data service guide](backend/services/marketdata/README.md) to run it locally. Compose integration remains pending.

| Method | Endpoint                                    | Description                        |
| ------ | ------------------------------------------- | ---------------------------------- |
| GET    | `/symbols`                                | Tracked trading pairs              |
| GET    | `/prices/{symbol}`                        | Latest price                       |
| GET    | `/candles/{symbol}?interval=1m&limit=100` | Historical OHLCV candles           |
| GET    | `/health` · `/metrics`                 | Health check · Prometheus metrics |

### 3.2 Strategy Service — owner: **Somnang**

**Responsibility:** The "brain". Analyse market data and decide **BUY / SELL / HOLD**.

- Scheduler loop: every interval, **calls Market Data** for candles → computes indicators (SMA fast/slow, RSI)
- Stores every generated signal in **`strategy-db`**
- When a BUY/SELL signal fires, **calls the Trading Service** to place an order
- Strategy parameters can be configured via the API (symbol, SMA periods, on/off)

| Method | Endpoint                    | Description                           |
| ------ | --------------------------- | ------------------------------------- |
| GET    | `/strategies`             | List strategies + config              |
| PUT    | `/strategies/{id}`        | Update params / enable / disable      |
| GET    | `/signals?symbol=`        | Signal history                        |
| POST   | `/strategies/{id}/run`    | Trigger an evaluation manually (demo) |
| GET    | `/health` · `/metrics` | Health · metrics                     |

### 3.3 Trading (Order Execution) Service — owner: **Taingchhay**

**Responsibility:** Turn signals into (simulated) orders, applying risk rules.

- Receives order requests from the Strategy Service
- **Calls Portfolio** to check available balance → applies risk rules (max position size %, stop-loss, max open orders)
- **Calls Market Data** for the current price → fills the order (paper broker, with optional fee/slippage)
- **Calls Portfolio** to record the fill; stores orders in **`trading-db`**
- **Publishes** an `order.filled` / `order.rejected` event to RabbitMQ (consumed by the Notification Service)
- Uses timeouts and retries on downstream calls; rejects an order cleanly if a dependency is down (fault isolation)

| Method | Endpoint                               | Description                                         |
| ------ | -------------------------------------- | --------------------------------------------------- |
| POST   | `/orders`                            | Place order `{symbol, side, quantity, signal_id}` |
| GET    | `/orders` · `/orders/{id}`        | Order history / detail                              |
| GET    | `/risk-rules` · PUT `/risk-rules` | View / update risk limits                           |
| GET    | `/health` · `/metrics`            | Health · metrics                                   |

### 3.4 Portfolio Service — owner: **Rayu**

**Responsibility:** The accounting book: virtual balances, positions, trade ledger, profit & loss.

- Starts with a virtual balance (e.g. 10,000 USDT)
- Records trades, updates positions, computes realised and unrealised PnL (**calls Market Data** for mark prices)
- Stores everything in **`portfolio-db`**

| Method | Endpoint                        | Description                               |
| ------ | ------------------------------- | ----------------------------------------- |
| GET    | `/balance`                    | Cash balances                             |
| GET    | `/positions`                  | Open positions + unrealised PnL           |
| POST   | `/trades`                     | Record a filled trade (called by Trading) |
| GET    | `/trades` · `/performance` | Ledger · total PnL, win rate, equity     |
| POST   | `/reset`                      | Reset demo portfolio                      |
| GET    | `/health` · `/metrics`     | Health · metrics                         |

### 3.5 API Gateway — owner: **Reach**

**Nginx** reverse proxy: the single public entry point. Routes `/` to the **frontend** and `/api/market/*`, `/api/strategy/*`, `/api/trading/*`, `/api/portfolio/*`, `/api/notification/*` to the matching service, and adds an `X-Request-ID` header so a request can be traced through the logs of every service.

### 3.6 Notification Service — owner: **Somnang**

**Responsibility:** Tell the team what the bot is doing, in real time, without slowing the trading flow down.

- **Consumes events** from **RabbitMQ** (`order.filled`, `order.rejected`, `strategy.signal`) published by Trading and Strategy. This is the project's **asynchronous** communication path (Week 6): if Notification is down, trading keeps working and the messages wait in the queue.
- Sends messages to a **Telegram bot / group chat** (e.g. "🟢 BUY 0.01 BTC @ 97,250 USDT")
- Daily summary: **calls Portfolio** (`GET /performance`) and posts the PnL
- Stores the history of sent notifications and subscriber settings in **`notification-db`**

| Method     | Endpoint                    | Description                                                      |
| ---------- | --------------------------- | ---------------------------------------------------------------- |
| GET        | `/notifications`          | History of sent notifications                                    |
| GET · PUT | `/settings`               | Which events to notify, Telegram chat ID, mute on/off            |
| POST       | `/notifications/test`     | Send a test message (demo)                                       |
| POST       | `/notifications/pipeline` | Called by Jenkins with a build/deploy result → Telegram message |
| GET        | `/health` · `/metrics` | Health · metrics                                                |

### 3.7 Frontend: Web Dashboard — lead: **Taingchhay** (each page built by its service's owner)

**Responsibility:** One web app where a user can **watch and control the bot** without Postman: live prices, signals, orders, portfolio and notifications.

- **React + Vite + TypeScript** single-page app, built into static files and served by an **Nginx container** (`atb-frontend`)
- Talks to the backend **only through the API gateway** (`/api/...`), so there's no CORS setup and no direct access to internal services
- Auto-refreshes data every few seconds (polling with TanStack Query)
- **Vertical ownership:** whoever builds a backend service also builds its page, so everyone does both backend and frontend. Taingchhay builds the app shell everyone plugs into.

| Page          | Route              | What it shows / does                                                                                             | Calls               | Built by             |
| ------------- | ------------------ | ---------------------------------------------------------------------------------------------------------------- | ------------------- | -------------------- |
| App shell     | all                | Layout, navigation, shared API client, error/loading states, **system status bar** (green/red per service) | `/api/*/health`   | **Taingchhay** |
| Overview      | `/`              | Equity, today's PnL, bot on/off, last 5 trades                                                                   | Portfolio, Strategy | **Rayu**       |
| Market        | `/market`        | Live price ticker + candlestick chart with SMA lines                                                             | Market Data         | **Inike**      |
| Strategy      | `/strategy`      | Strategy settings form (enable, SMA periods), signal history, "Run now" button                                   | Strategy            | **Somnang**    |
| Orders & Risk | `/orders`        | Order history (filled/rejected), risk rules form                                                                 | Trading             | **Taingchhay** |
| Portfolio     | `/portfolio`     | Balances, open positions, trade ledger, equity curve, reset button                                               | Portfolio           | **Rayu**       |
| Notifications | `/notifications` | Notification feed, Telegram settings, "Send test" button                                                         | Notification        | **Somnang**    |

### 3.8 Optional / Stretch

- `BinanceTestnetBroker` adapter; Kubernetes (k3s) deployment

---

## 4. Architecture

### 4.1 Architecture Diagram

```mermaid
flowchart LR
    User["Browser"] --> GW["API Gateway<br/>(Nginx)"]
    Client["Postman / curl"] --> GW
    GW -->|"/"| FE["Frontend<br/>React dashboard (Nginx)"]

    subgraph Services
        MD["Market Data Service<br/>FastAPI"]
        ST["Strategy Service<br/>FastAPI + scheduler"]
        TR["Trading Service<br/>FastAPI"]
        PF["Portfolio Service<br/>FastAPI"]
        NT["Notification Service<br/>FastAPI + consumer"]
    end

    GW --> MD & ST & TR & PF & NT
    MQ[["RabbitMQ<br/>(events)"]]
    TR -. publish order.filled .-> MQ
    ST -. publish strategy.signal .-> MQ
    MQ -. consume .-> NT
    NT -->|GET performance| PF
    NT -.-> TG(["Telegram"])
    NT --- NDB[("notification-db<br/>PostgreSQL")]

    EX[("Binance Public API")] -.->|ccxt| MD
    ST -->|GET candles| MD
    ST -->|POST order| TR
    TR -->|GET price| MD
    TR -->|GET balance / POST trade| PF
    PF -->|GET mark price| MD

    MD --- MDB[("marketdata-db<br/>PostgreSQL")]
    ST --- SDB[("strategy-db<br/>PostgreSQL")]
    TR --- TDB[("trading-db<br/>PostgreSQL")]
    PF --- PDB[("portfolio-db<br/>PostgreSQL")]

    subgraph Observability
        PROM["Prometheus"] --> GRAF["Grafana"]
        PT["Promtail"] --> LOKI["Loki"] --> GRAF
    end

    MD & ST & TR & PF & NT -. /metrics .-> PROM
    MD & ST & TR & PF & NT -. stdout JSON logs .-> PT
```

### 4.2 Main Data Flow — one autonomous trade

```mermaid
sequenceDiagram
    participant MD as Market Data
    participant ST as Strategy
    participant TR as Trading
    participant PF as Portfolio
    participant NT as Notification
    loop every interval
        MD->>MD: fetch & store candles from exchange
        ST->>MD: GET /candles/BTCUSDT
        MD-->>ST: OHLCV data
        ST->>ST: SMA(9) crosses above SMA(21) → BUY
        ST->>TR: POST /orders {BUY, BTCUSDT, qty}
        TR->>PF: GET /balance
        PF-->>TR: 10,000 USDT available
        TR->>TR: risk check (≤10% of equity) ✅
        TR->>MD: GET /prices/BTCUSDT
        MD-->>TR: current price
        TR->>TR: simulate fill
        TR->>PF: POST /trades {fill}
        PF-->>TR: position updated
        TR-->>ST: order FILLED
        TR-)NT: event order.filled (via RabbitMQ, async)
        NT->>NT: send Telegram message
    end
```

### 4.3 Design principles applied (Week 6)

| Principle             | How we apply it                                                                                                                                           |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Single Responsibility | 5 services, 5 capabilities (data / decide / execute / account / notify)                                                                                   |
| Loose Coupling        | Services only talk through versioned REST APIs and events; no shared code or DB                                                                           |
| Decentralized Data    | One PostgreSQL database per service; no cross-DB queries                                                                                                  |
| Fault Isolation       | HTTP timeouts + retries; Market Data serves cached price; Trading rejects safely; notifications are queued, so a Notification outage never blocks trading |
| API-First             | OpenAPI (Swagger) contract per service, agreed **before** implementation                                                                            |

---

## 5. Technology Stack

| Layer              | Technology                                                                                                          |
| ------------------ | ------------------------------------------------------------------------------------------------------------------- |
| **Backend**  | Python 3.12, FastAPI, Uvicorn, Pydantic                                                                             |
| **Frontend** | React, Vite, TypeScript, Tailwind CSS, TanStack Query, React Router, Recharts / lightweight-charts; served by Nginx |
| HTTP client        | `httpx` (with timeouts and retries via `tenacity`)                                                              |
| Market data        | `ccxt` (Binance public endpoints)                                                                                 |
| Indicators         | `pandas` (SMA/RSI)                                                                                                |
| Messaging          | RabbitMQ (`aio-pika`), Telegram Bot API                                                                           |
| Database           | PostgreSQL 16 (one per service), SQLAlchemy + Alembic migrations                                                    |
| API Gateway        | Nginx                                                                                                               |
| Containers         | Docker (multi-stage, slim, non-root images), Docker Compose                                                         |
| CI/CD              | GitHub Actions (PR CI), Jenkins + JCasC (CD), Dependabot                                                            |
| Registry           | Docker Hub                                                                                                          |
| Cloud              | 2 Linux VMs (AWS EC2 / GCP / DigitalOcean / Azure student credit), ~2 vCPU / 4 GB each                              |
| Metrics            | Prometheus, `prometheus-fastapi-instrumentator`, node-exporter, cAdvisor                                          |
| Logs               | Loki + Promtail, structured JSON logs (`structlog` / `python-json-logger`)                                      |
| Dashboards         | Grafana (provisioned dashboards as code)                                                                            |
| Testing            | Backend: pytest, pytest-cov, Postman/Newman · Frontend: Vitest, React Testing Library, Playwright                  |
| Code quality       | Ruff (Python), ESLint + Prettier + `tsc` (TypeScript), pre-commit                                                 |
| Security           | Gitleaks, Bandit, Semgrep, pip-audit, hadolint, Trivy, Syft (SBOM), OWASP ZAP, cosign (stretch)                     |

---

## 6. Repository Structure

**Monorepo with separate backend and frontend parts:** one repo, with `backend/`, `frontend/` and `infra/` (DevOps) as top-level folders. Each service and the frontend are still built, tested, versioned and deployed **independently**.

```
.
├── backend/                      # ── BACKEND PART ──
│   ├── services/
│   │   ├── marketdata/            # Inike: FastAPI service, tests, migration, Dockerfile
│   │   │   ├── app/              # FastAPI app
│   │   │   ├── migrations/       # Alembic schema migration
│   │   │   ├── tests/            # unit + API tests
│   │   │   ├── .env.example      # local Binance API configuration
│   │   │   ├── Dockerfile
│   │   │   └── requirements.txt
│   │   ├── strategy/             # Somnang
│   │   ├── trading/              # Taingchhay
│   │   ├── portfolio/            # Rayu
│   │   └── notification/         # Somnang
│   ├── service-template/         # FastAPI skeleton: /health, /metrics, JSON logs, pytest setup (Inike)
│   └── tests/integration/        # cross-service tests + Postman collection (everyone adds their own)
├── frontend/                     # ── FRONTEND PART ── React + Vite + TypeScript
│   ├── src/
│   │   ├── app/                  # shell, routing, layout, API client, status bar (Taingchhay)
│   │   ├── components/           # shared UI: tables, charts, forms (Taingchhay + everyone)
│   │   └── pages/
│   │       ├── overview/         # Rayu
│   │       ├── market/           # Inike
│   │       ├── strategy/         # Somnang
│   │       ├── orders/           # Taingchhay
│   │       ├── portfolio/        # Rayu
│   │       └── notifications/    # Somnang
│   ├── tests/e2e/                # Playwright browser tests
│   ├── nginx.conf                # serves the built app
│   ├── Dockerfile                # node build → nginx (non-root)
│   └── package.json
├── infra/                        # ── DEVOPS / PLATFORM PART ──
│   ├── gateway/                  # Nginx API gateway: / → frontend, /api/* → services (Reach)
│   ├── observability/            # Rayu
│   │   ├── prometheus/  loki/  promtail/
│   │   └── grafana/provisioning/ (datasources + dashboards JSON)
│   ├── jenkins/                  # Jenkins in Docker + casc.yaml (JCasC) (Reach)
│   └── deploy/                   # staging/prod compose, VM setup script (Reach)
├── docs/                         # report, diagrams, screenshots, API contracts
├── .github/
│   ├── workflows/pr-ci.yml       # PR CI: backend + frontend jobs (Inike)
│   ├── workflows/release.yml     # GitHub Release notes (Somnang)
│   └── dependabot.yml            # pip, npm, Docker, Actions updates (Inike)
├── Jenkinsfile                   # CD pipeline (Reach; security stages: Taingchhay)
├── .pre-commit-config.yaml       # ruff, eslint, gitleaks before each commit (Inike)
├── docker-compose.yml            # local: frontend + services + DBs + RabbitMQ + observability
├── docker-compose.prod.yml       # cloud: pulls images from Docker Hub
├── .env.example                  # config template (never commit real .env)
└── README.md
```

---

## 7. Testing Strategy

Following Week 2 (continuous testing, shift-left): **there is no separate tester.** Whoever writes a feature writes its tests in the same PR, so testing happens from day one instead of waiting until everyone has finished. A PR without tests doesn't get merged.

| Level                        | What                                                                                                                                                                        | Tool                            | Who writes it                                                              |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------- | -------------------------------------------------------------------------- |
| **Linting**            | Style + static bugs, pre-commit and CI                                                                                                                                      | Ruff                            | Everyone (automatic)                                                       |
| **Unit**               | Indicator math, risk rules, PnL calculation, price parsing, message formatting (external calls mocked)                                                                      | pytest                          | Each service owner, for their own service                                  |
| **API**                | Each endpoint's status codes and schemas                                                                                                                                    | pytest + FastAPI `TestClient` | Each service owner                                                         |
| **Integration**        | Each service-to-service call is tested by the **caller's owner** (e.g. Somnang tests Strategy→Trading, Taingchhay tests Trading→Portfolio) on `docker compose up` | pytest                          | Owner of the calling service                                               |
| **End-to-end**         | Full flow: signal → order → portfolio updated → Telegram message                                                                                                         | pytest / Postman + Newman       | Shared; each owner adds their service's requests to the Postman collection |
| **Frontend component** | Each page renders data, handles loading/error states, forms validate                                                                                                        | Vitest + React Testing Library  | Each page owner                                                            |
| **Frontend E2E**       | Real browser on the running system: page loads, main action works                                                                                                           | Playwright                      | Each page owner (setup: Taingchhay)                                        |
| **Smoke**              | `/health` of every service after each staging/prod deploy                                                                                                                 | curl in Jenkins                 | Reach (part of CD)                                                         |
| **Coverage**           | **≥ 70 %** line coverage per service, enforced in CI                                                                                                                 | pytest-cov                      | Each owner; gate set up by Inike (GitHub Actions)                          |
| **Code review**        | Every PR is reviewed by one teammate who also runs the tests                                                                                                                | GitHub PR review                | Rotating reviewer                                                          |

> A dedicated **Testing & QA role** may be proposed later (e.g. in the final weeks, for performance/load testing with Locust or k6) once all services exist. Until then, quality is everyone's job.

Example BDD-style acceptance criterion:

> **Given** the portfolio has 10,000 USDT **and** SMA(9) crosses above SMA(21) on BTC/USDT, **When** the strategy evaluates, **Then** a BUY order ≤ 10 % of equity is filled **and** the portfolio shows an open BTC position.

---

## 8. CI/CD Pipeline

We use **two CI/CD tools, each with a clear job**:

| Tool                            | Role                                                              | Runs when                                 | Why this tool                                                                                                                |
| ------------------------------- | ----------------------------------------------------------------- | ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| **GitHub Actions**        | **CI: fast quality gate on every Pull Request**             | PR opened/updated → `main`             | Free, built into GitHub, shows ✅/❌ directly on the PR; blocks merging if red                                               |
| **Jenkins** (self-hosted) | **CD: build → test → scan → publish → deploy pipeline** | Merge to `main`, version tag `v*.*.*` | Industry-standard CI/CD server (Week 1 Release/Deploy stage); full control over stages, approvals, environments and rollback |

Both pipelines are **written as code** and live in the repo (`.github/workflows/*.yml`, `Jenkinsfile`). Jenkins itself is also configured as code (Jenkins Configuration as Code, **JCasC**) and runs in Docker, so it can be rebuilt from git.

### 8.1 Full flow

```mermaid
flowchart LR
    DEV[Developer<br/>feature branch] -->|pre-commit:<br/>ruff, gitleaks| PR[Pull Request]
    PR --> GHA["GitHub Actions — PR CI<br/>lint · tests · coverage<br/>SAST · secrets · deps · hadolint · build"]
    GHA -->|all green + 1 review| MERGE[Merge to main]
    MERGE -->|webhook| JK["Jenkins — CD pipeline"]
    JK --> HUB[(Docker Hub)]
    JK --> STG[Staging]
    STG -->|manual approval| PROD[Production]
    JK -.->|result| TG([Telegram])
    JK -.->|pipeline metrics| PROM[Prometheus/Grafana]
```

### 8.2 GitHub Actions: PR CI (`.github/workflows/pr-ci.yml`) — owner: **Inike**

Runs **only for the parts that changed** (path filters): a **backend** matrix with one job per changed service, and a **frontend** job when `frontend/**` changes. All run in parallel, with pip, npm and Docker layer caching to stay fast.

| Step                       | Backend job (per service)         | Frontend job                      |
| -------------------------- | --------------------------------- | --------------------------------- |
| 1. Lint & format           | Ruff                              | ESLint + Prettier                 |
| 2. Type check              | —                                | `tsc --noEmit`                  |
| 3. Tests                   | pytest (unit + API), JUnit report | Vitest + React Testing Library    |
| 4. Coverage gate (≥ 70 %) | pytest-cov                        | Vitest coverage                   |
| 5. Secret scan             | Gitleaks (whole repo)             | Gitleaks (whole repo)             |
| 6. SAST                    | Bandit, Semgrep                   | Semgrep (JS/TS rules)             |
| 7. Dependency scan         | pip-audit                         | `npm audit`                     |
| 8. Dockerfile lint         | hadolint                          | hadolint                          |
| 9. Build check (no push)   | `docker build`                  | `vite build` + `docker build` |

These are **required status checks**: branch protection blocks the merge until they're green and one teammate has approved.

Other GitHub automation:

- **Dependabot** (`.github/dependabot.yml`): weekly PRs to update pip packages, Docker base images and Actions versions
- **Release workflow** (`.github/workflows/release.yml`, owner **Somnang**): on tag `v*.*.*`, creates a GitHub Release with auto-generated release notes from merged PRs

### 8.3 Jenkins: CD pipeline (`Jenkinsfile`) — owner: **Reach**

Multibranch pipeline, triggered by a GitHub webhook on merge to `main` (and on version tags).

```mermaid
flowchart TD
    A[1. Checkout + detect changed services] --> B[2. Build images<br/>parallel per service]
    B --> C[3. Unit tests in container]
    C --> D[4. Integration + E2E tests<br/>docker compose -p ci up → pytest → down]
    D --> E[5. Security: Trivy image scan + SBOM]
    E --> F[6. Push to Docker Hub<br/>:sha  :latest  :vX.Y.Z]
    F --> G[7. Deploy to STAGING]
    G --> H[8. Smoke test + OWASP ZAP scan on staging]
    H --> I{9. Manual approval<br/>Jenkins input step}
    I -->|approve| J[10. Deploy to PRODUCTION]
    J --> K{11. Prod smoke test}
    K -->|pass| L[✅ Done]
    K -->|fail| R[↩ Auto-rollback to previous tag]
    L & R --> N[12. Post: Telegram notify · archive reports · metrics]
```

| Stage             | Details                                                                                                                                                                                                             |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Detect changes    | `git diff` against the last successful build → only rebuild changed services                                                                                                                                     |
| Build             | Multi-stage Dockerfiles for each backend service **and the frontend**, run in **parallel** stages                                                                                                       |
| Integration / E2E | Spins up the whole system in an isolated Compose project, runs the backend E2E suite (signal → order → portfolio → notification) **and the Playwright browser tests** against the dashboard, tears it down |
| Security          | Trivy fails the build on CRITICAL vulnerabilities; Syft generates an SBOM (archived)                                                                                                                                |
| Publish           | Images tagged with git SHA + `latest` (main) or `vX.Y.Z` (tags) and pushed to Docker Hub                                                                                                                        |
| Staging           | SSH → `docker compose pull && up -d` on the staging stack; Playwright smoke test on the staging dashboard                                                                                                        |
| DAST              | OWASP ZAP baseline scan against the staging gateway                                                                                                                                                                 |
| Approval gate     | A human clicks **Approve** in Jenkins (*Continuous Delivery*). Can be switched off for *Continuous Deployment*                                                                                            |
| Production        | Same deploy on the production VM                                                                                                                                                                                    |
| Rollback          | If the prod smoke test fails, Jenkins redeploys the previous image tag automatically                                                                                                                                |
| Post actions      | Telegram message with result + link (via the Notification Service); JUnit, coverage, Trivy, SBOM and ZAP reports archived in Jenkins                                                                                |

**Jenkins setup:** Jenkins controller in Docker (with Docker CLI access to build images), configured via JCasC (`infra/jenkins/casc.yaml`), plugins: Pipeline, GitHub Branch Source, Docker Pipeline, SSH Agent, Credentials Binding, Prometheus metrics, JUnit, HTML Publisher.
**Jenkins credentials store:** Docker Hub token, SSH deploy key, Telegram token. Never in the Jenkinsfile.

### 8.4 Versioning & releases

- Every image gets the **git SHA** tag (exact traceability: image ↔ commit)
- Releases use **semantic versioning** tags `vMAJOR.MINOR.PATCH`; Jenkins publishes `:vX.Y.Z`, GitHub creates the release notes
- **Image naming:** `<dockerhub-user>/atb-market-data`, `atb-strategy`, `atb-trading`, `atb-portfolio`, `atb-notification`, `atb-gateway`, `atb-frontend`

### 8.5 Pipeline observability & DORA metrics — owner: **Rayu**

Jenkins' Prometheus plugin exposes build metrics → Grafana **CI/CD dashboard**, tracking the 4 **DORA metrics** (Week 7):

| DORA metric           | How we measure it                                    |
| --------------------- | ---------------------------------------------------- |
| Deployment frequency  | Successful production deploys per week               |
| Lead time for changes | Time from merge to `main` → running in production |
| Change failure rate   | % of production deploys that triggered a rollback    |
| Time to restore       | Time from failed deploy → successful rollback/fix   |

### 8.6 Stretch CI/CD goals

- **Blue-green deployment** for one service: run `blue` + `green` containers, switch the Nginx upstream after the smoke test (Week 6 deployment strategies)
- **Image signing** with Sigstore **cosign**, and verifying the signature before deploy
- **Ansible playbook** to provision the VMs (Docker, users, firewall) as code
- Jenkins agents on a separate node instead of building on the controller

---

## 9. Deployment

| Environment              | Where                                                               | Deployed by                             | Purpose                                         |
| ------------------------ | ------------------------------------------------------------------- | --------------------------------------- | ----------------------------------------------- |
| **Local**          | Developer laptop, `docker compose up --build`                     | Developer                               | Development; whole system + observability       |
| **CI (ephemeral)** | Jenkins host, isolated Compose project                              | Jenkins                                 | Integration/E2E tests; destroyed after each run |
| **Staging**        | **VM 1** (with Jenkins)                                       | Jenkins, automatically after each merge | Final check + DAST before production            |
| **Production**     | **VM 2**, `docker-compose.prod.yml` pulling from Docker Hub | Jenkins, after manual approval          | Public demo for graders + observability stack   |

| VM                           | Size (approx.) | Runs                                                          |
| ---------------------------- | -------------- | ------------------------------------------------------------- |
| **VM 1: CI + Staging** | 2 vCPU / 4 GB  | Jenkins (Docker), staging stack (no observability)            |
| **VM 2: Production**   | 2 vCPU / 4 GB  | Gateway, 5 services, DBs, RabbitMQ, Prometheus, Loki, Grafana |

> If cloud credit is tight: one 8 GB VM running Jenkins, staging and production as separate Compose projects.

**VM setup (Reach):**

Step by step, with every command: [`infra/deploy/README.md`](infra/deploy/README.md).

1. Create both VMs (Ubuntu 24.04). Pick a region where Binance's public API isn't blocked (e.g. Singapore). Firewall: prod opens 80 (gateway) + 3000 (Grafana); VM 1 opens 8080 (Jenkins, login required) + 8081 (staging gateway).
2. Run `infra/deploy/provision.sh` on each: Docker + Compose plugin, a `deploy` user that only accepts the Jenkins SSH key, `/opt/atb/<env>`, the firewall above.
3. Put the env file on each server: `/opt/atb/<env>/.env.<env>` from [`infra/deploy/.env.example`](infra/deploy/.env.example) (secrets stay on the server, never in git).
4. Run Jenkins from `infra/jenkins/docker-compose.yml` with JCasC; set `DEPLOY_SSH_KEY_B64`, `STAGING_SSH`, `PRODUCTION_SSH`, `STAGING_URL` in its `.env`; add the GitHub webhook.

Deploys use [`infra/deploy/docker-compose.prod.yml`](infra/deploy/docker-compose.prod.yml) on top of the root `docker-compose.yml` (Docker Hub images, required passwords, public gateway) through [`infra/deploy/deploy.sh`](infra/deploy/deploy.sh): pull → wait until healthy → smoke test → automatic rollback.

**Rollback:** automatic on a failed smoke test (the previous tag is redeployed and smoke-tested), or manually on the server: `infra/deploy/deploy.sh production rollback`. Procedure and the database caveat: [`infra/deploy/README.md`](infra/deploy/README.md#rollback-procedure).

Local quick start (Docker Engine with the Compose v2 plugin required):

```bash
cp .env.example .env
docker compose up --build
# Dashboard:  http://localhost:8080
# Swagger:    http://localhost:8080/api/<service>/docs
# Grafana:    http://localhost:3000
# Prometheus: http://localhost:9090
```

The Compose stack also exposes RabbitMQ management at `http://localhost:15672`.
The checked-in `.env.example` credentials are for local development only;
change them in `.env` before sharing the stack or exposing any ports. Stop the
stack with `docker compose down`; named database volumes are retained.

---

## 10. Observability

Required by the brief: **centralized logging** + **metrics monitoring**. Owner: **Rayu**. Every service owner instruments their own service.

### 10.1 Centralized Logging (Loki + Promtail → Grafana)

- Every service writes **structured JSON logs** to stdout: `timestamp, level, service, request_id, message, ...`. No secrets or PII in logs.
- The gateway generates **`X-Request-ID`**; every service passes it along on downstream calls and includes it in each log line, so one request can be followed across all services.
- Promtail collects all container logs → Loki → queried in Grafana Explore.

**Error investigation demo (required):**

1. Stop the Market Data Service (`docker compose stop market-data`), or set a bad exchange URL.
2. The Strategy/Trading services start failing. Grafana shows the error rate spike.
3. In Loki: `{service="trading"} |= "ERROR"` → copy the `request_id` → `{job="docker"} |= "<request_id>"` shows the failing call chain → root cause: Market Data unreachable.
4. Restart the service, watch recovery on the dashboard, and write a short **blameless postmortem** (Week 7) in `docs/`.

### 10.2 Metrics Monitoring (Prometheus → Grafana)

Each service exposes `/metrics`. Prometheus also scrapes **node-exporter** (VM) and **cAdvisor** (containers).

| Category           | Metric                                                                                                                                                                                              | Method                |
| ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- |
| Availability       | `up{job=...}`, `/health` status                                                                                                                                                                 | Golden signal: errors |
| Request rate       | `http_requests_total` (rate)                                                                                                                                                                      | RED: Rate             |
| Errors             | `http_requests_total{status=~"5.."}`                                                                                                                                                              | RED: Errors           |
| Response time      | `http_request_duration_seconds` (p50/p95)                                                                                                                                                         | RED: Duration         |
| CPU / Memory       | `container_cpu_usage_seconds_total`, `container_memory_usage_bytes`, node CPU/RAM                                                                                                               | USE                   |
| **Business** | `atb_signals_total{signal}`, `atb_orders_total{side,status}`, `atb_portfolio_equity_usd`, `atb_exchange_fetch_errors_total`, `atb_notifications_sent_total{status}`, RabbitMQ queue depth | Domain                |

### 10.3 Grafana Dashboards (provisioned as code)

1. **Service Overview:** up/down per service, request rate, error rate, p95 latency
2. **Infrastructure:** VM and per-container CPU/memory
3. **Trading Bot:** equity curve, PnL, signals and orders over time, exchange fetch errors
4. **Logs panel:** live Loki log stream filtered by service and level
5. **CI/CD:** Jenkins build success/failure, duration and the DORA metrics (§8.5)

*Stretch:* Alertmanager rule `service down > 1m` or `error rate > 5%` → Telegram (can reuse Somnang's Telegram bot).

---

## 11. Security (DevSecOps)

Owner: **Taingchhay** (security stages in both pipelines). Following Week 7, security checks run **automatically in the pipeline**, early ("shift left"), instead of as one review at the end.

### 11.1 What each security check does

| Check                                                           | In plain words                                                                                                                   | Example of what it catches in *our* project                                                                         | Where it runs             | Tool                                 | Blocks the pipeline when            |
| --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | ------------------------- | ------------------------------------ | ----------------------------------- |
| **Secret scanning**                                       | Searches code and git history for passwords, API keys and tokens committed by accident                                           | Someone commits the Telegram bot token or the Docker Hub token in `config.py`                                       | pre-commit hook + PR CI   | Gitleaks                             | Any secret is found                 |
| **SAST** (Static Application Security Testing)            | Reads our **source code without running it** and flags dangerous patterns                                                  | SQL built with an f-string (SQL injection), `eval()`, an HTTP call with no timeout, a hard-coded password           | PR CI                     | Bandit, Semgrep                      | High-severity finding               |
| **SCA / dependency scan** (Software Composition Analysis) | Checks the **libraries we install** (Python *and* npm packages) against public databases of known vulnerabilities (CVEs) | We pin an old `fastapi`/`jinja2`/`requests` version that has a published vulnerability                          | PR CI + weekly Dependabot | pip-audit, `npm audit`, Dependabot | Critical/high CVE that has a fix    |
| **Dockerfile lint**                                       | Checks our Dockerfiles for unsafe or sloppy practices                                                                            | Container runs as `root`, base image uses `:latest` instead of a pinned version                                   | PR CI                     | hadolint                             | Error-level rule                    |
| **Container image scan**                                  | Scans the **finished image** (OS packages + Python libraries inside it) for known vulnerabilities                          | The `python:3.12-slim` base image contains a vulnerable `openssl`                                                 | Jenkins, after build      | Trivy                                | CRITICAL vulnerability              |
| **SBOM** (Software Bill of Materials)                     | Produces an "ingredient list" of everything inside each image. Not a pass/fail check                                             | When a new CVE is announced, we can answer "are we affected?" in seconds                                              | Jenkins                   | Syft                                 | Never (report only)                 |
| **DAST** (Dynamic Application Security Testing)           | **Attacks the running app from outside**, like a hacker would, without seeing the code                                     | Missing security headers / CSP on the dashboard, error pages leaking stack traces/DB details, exposed debug endpoints | Jenkins, on staging       | OWASP ZAP baseline                   | High-risk alert                     |
| **Image signing** *(stretch)*                           | Cryptographically signs images so we can prove they came from our pipeline and weren't tampered with                             | Someone pushes a modified image to our Docker Hub repo                                                                | Jenkins                   | cosign                               | Signature missing/invalid at deploy |

**Gate policy (Week 7):** block only on **leaked secrets** and **critical/high issues that can be fixed**. Everything else becomes a GitHub issue, so the scanners don't block every build.

### 11.2 How the checks map to OWASP Top 10:2025

| OWASP risk                                | Covered by                                                            |
| ----------------------------------------- | --------------------------------------------------------------------- |
| A02 Security Misconfiguration             | hadolint, ZAP (headers/debug), non-root containers                    |
| A03 Software Supply Chain Failures        | pip-audit, Dependabot, Trivy, SBOM, cosign (stretch), pinned versions |
| A04 Cryptographic Failures                | Gitleaks, secrets only in Jenkins/GitHub credential stores            |
| A05 Injection                             | Bandit/Semgrep, SQLAlchemy parameterised queries, Pydantic validation |
| A10 Mishandling of Exceptional Conditions | ZAP + generic error responses (no stack traces)                       |

### 11.3 Other security practices

- **Secrets:** never committed; `.env.example` only; GitHub Secrets for Actions, **Jenkins Credentials** store for CD; on a leak, **revoke first**, then clean history
- **Images:** multi-stage, slim, pinned base images, **non-root user**
- **Pipeline:** least-privilege GitHub workflow permissions, pinned action versions; Jenkins behind login, no anonymous access, webhook secret
- **Repo:** branch protection on `main`: PR + 1 review + all required checks green
- **App:** input validation with Pydantic; generic error messages; only the gateway is public, internal services and databases are not exposed
- **Threat model (STRIDE):** short table in the report (e.g. *Tampering*: order quantity validated server-side; *DoS*: rate limit at the gateway; *Elevation of privilege*: Jenkins admin restricted)

---

## 12. Team Roles & Responsibilities

Everyone **implements on both sides**: each person builds a backend service **and** its frontend page (vertical ownership), writes **their own tests**, and also builds **one DevOps/platform piece**. Nobody's role is "wait for the others and then test" (see [§7](#7-testing-strategy)).

### 12.1 Role summary

| Member                 | Backend                                                                          | Frontend                                                                                                   | DevOps / Platform                                                                                                      |
| ---------------------- | -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| **Reach** (lead) | API Gateway, system integration                                                  | Gateway routing for the frontend, final UI integration check                                               | **Jenkins CD**, Docker Hub, **cloud deployment** (staging/prod, approval, rollback); report & presentation |
| **Inike**        | **Market Data Service**, backend service template                          | **Market** page                                                                                      | **Docker Compose**, **GitHub Actions PR CI**, pre-commit, Dependabot                                       |
| **Somnang**      | **Strategy Service** + **Notification Service** (RabbitMQ, Telegram) | **Strategy** + **Notifications** pages                                                         | Pipeline notifications, GitHub Release workflow                                                                        |
| **Taingchhay**   | **Trading Service**                                                        | **Frontend lead**: app shell, shared components, frontend tests setup + **Orders & Risk** page | **Security** stages in GitHub Actions + Jenkins                                                                  |
| **Rayu**         | **Portfolio Service**                                                      | **Overview** + **Portfolio** pages                                                             | **Observability** (Prometheus, Loki, Grafana), CI/CD + DORA dashboard                                            |

> **Roles we may suggest later:** a dedicated *Testing & QA* role (load/performance tests, final regression pass) around Phase 4–5, once everything exists. It's not assigned now, so that everyone keeps building.

### 12.2 Checklists by part

Tick items in this README (or copy them into GitHub Projects issues) as they're merged to `main`.

---

### 🅰️ Part A: Backend

Every backend service also has to meet the **backend Definition of Done** in [§18](#18-conventions--definition-of-done).

#### A0. Backend foundation — **Inike**

- [x] `backend/service-template/`: FastAPI skeleton with `/health`, `/metrics`, JSON logging with `request_id`, settings from env vars
- [x] Shared `pytest` setup (fixtures, test database, mocked HTTP client) so everyone can test from day one
- [x] SQLAlchemy + Alembic migration setup example
- [x] Shared HTTP client helper with timeout + retry (`httpx` + `tenacity`) and `X-Request-ID` forwarding
- [x] Short "how to start a new service" guide in `backend/service-template/README.md`

#### A1. Market Data Service — **Inike**

- [x] Endpoints: `/symbols`, `/prices/{symbol}`, `/candles/{symbol}`
- [x] `ccxt` Binance poller running every *N* seconds for configured symbols
- [x] `marketdata-db` schema + migration (prices and candles tables)
- [x] Timeout + retry on exchange errors; last-known-price cache when the exchange is down
- [x] Unit tests (candle parsing, cache) with exchange mocked; API tests
- [x] Metrics: `atb_exchange_fetch_errors_total`, fetch duration
- [x] Non-root Dockerfile
- [x] Add Market Data service to Docker Compose

#### A2. Strategy Service — **Somnang**

- [ ] Endpoints: `/strategies`, `PUT /strategies/{id}`, `/signals`, `POST /strategies/{id}/run`
- [ ] Scheduler loop; SMA crossover strategy (+ optional RSI filter)
- [ ] Calls Market Data for candles, Trading to place orders
- [ ] Publishes `strategy.signal` events to RabbitMQ
- [ ] `strategy-db` schema + migration (strategies, signals)
- [ ] Unit tests for indicator math and crossover logic; API tests; integration test Strategy → Trading
- [ ] Metric: `atb_signals_total{signal}`; Dockerfile

#### A3. Trading Service — **Taingchhay**

- [ ] Endpoints: `POST /orders`, `/orders`, `/orders/{id}`, `GET/PUT /risk-rules`
- [ ] Risk engine: max position %, stop-loss, max open orders
- [ ] `PaperBroker` fill simulation (fee/slippage) behind a `BrokerAdapter` interface
- [ ] Calls Portfolio (balance, record trade) + Market Data (price) with timeout/retry; rejects safely if one is down
- [ ] Publishes `order.filled` / `order.rejected` events (message format agreed with Somnang)
- [ ] `trading-db` schema + migration (orders, risk rules)
- [ ] Unit tests for risk rules + fills; API tests; integration test Trading → Portfolio
- [ ] Metric: `atb_orders_total{side,status}`; Dockerfile

#### A4. Portfolio Service — **Rayu**

- [x] Endpoints: `/balance`, `/positions`, `POST /trades`, `/trades`, `/performance`, `POST /reset`
- [x] Starting virtual balance (10,000 USDT); position + average entry price tracking
- [x] Realised / unrealised PnL, equity, win rate (calls Market Data for mark prices)
- [x] `portfolio-db` schema + migration (balances, positions, trades)
- [x] Unit tests for PnL math; API tests; integration test Portfolio → Market Data
- [x] Metric: `atb_portfolio_equity_usd`; Dockerfile

#### A5. Notification Service — **Somnang**

- [ ] RabbitMQ consumer for `order.filled`, `order.rejected`, `strategy.signal` (durable queue)
- [ ] Telegram bot integration (token from secrets); message templates
- [ ] Endpoints: `/notifications`, `GET/PUT /settings`, `POST /notifications/test`, `POST /notifications/pipeline`
- [ ] Daily PnL summary (calls Portfolio `/performance`)
- [ ] `notification-db` schema + migration (history, settings)
- [ ] Unit tests (message formatting), consumer test with mocked Telegram API
- [ ] Metric: `atb_notifications_sent_total{status}`; Dockerfile

#### A6. API Gateway — **Reach**

- [ ] Nginx routes: `/` → frontend, `/api/market|strategy|trading|portfolio|notification/*` → services
- [ ] Generates `X-Request-ID` and passes it downstream
- [ ] Basic rate limiting + security headers
- [ ] JSON access logs (shipped to Loki)
- [ ] Routing tests (curl script run in CI)

---

### 🅱️ Part B: Frontend

Every page also has to meet the **frontend Definition of Done** in [§18](#18-conventions--definition-of-done).

#### B0. Frontend foundation / app shell — **Taingchhay** (frontend lead)

- [ ] Vite + React + TypeScript project in `frontend/`; ESLint + Prettier; Tailwind
- [ ] Routing + layout (sidebar navigation for all pages)
- [ ] Typed API client (one module per service, all via `/api/...`), TanStack Query setup with polling
- [ ] Shared components: data table, stat card, chart wrapper, form inputs, loading/error/empty states
- [ ] System status bar (calls every service's `/health`)
- [ ] Vitest + React Testing Library setup and one example test; Playwright setup and one example E2E test
- [ ] `Dockerfile` (node build → nginx, non-root) + `nginx.conf` (SPA fallback, cache headers, CSP)
- [ ] Short "how to add a page" guide in `frontend/README.md`

#### B1. Market page — **Inike**

- [x] Live price ticker for tracked symbols
- [x] Candlestick chart with symbol + interval selector
- [x] SMA fast/slow lines on the candlestick chart
- [x] Cached-price indicator when the exchange is unavailable
- [x] Component tests (Vitest)

###### B2. Strategy page — **Somnang**

- [ ] Strategy settings form (enable/disable, SMA periods) with validation → `PUT /strategies/{id}`
- [ ] Signal history table (BUY/SELL/HOLD, time, price)
- [ ] "Run now" button → `POST /strategies/{id}/run` with result toast
- [ ] Component tests

#### B3. Orders & Risk page — **Taingchhay**

- [ ] Order history table with status filter (filled / rejected) and rejection reason
- [ ] Risk rules form → `PUT /risk-rules`
- [ ] Component tests

#### B4. Overview + Portfolio pages — **Rayu**

- [x] Overview: equity, today's PnL, bot on/off status, last 5 trades
- [x] Portfolio: balances, open positions with unrealised PnL, trade ledger, equity-curve chart
- [x] "Reset portfolio" button with confirm dialog
- [x] Component tests

#### B5. Notifications page — **Somnang**

- [ ] Notification feed (latest first)
- [ ] Telegram settings form (events to notify, mute) + "Send test message" button
- [ ] Component tests

#### B6. Frontend end-to-end tests — **each page owner**, setup by Taingchhay

- [ ] Each owner adds one Playwright test for their page (page loads, main data shows, main action works)
- [ ] Full-flow test: change strategy → run now → order appears → portfolio updates → notification shows

---

### 🅲 Part C: DevOps & Platform

#### C1. Local environment — **Inike**

- [x] Root `docker-compose.yml`: frontend, gateway, 5 services, 5 Postgres DBs, RabbitMQ, observability
- [x] Healthchecks + `depends_on: condition: service_healthy`; named volumes; networks
- [x] `.env.example` with every variable documented
- [ ] One-command start works on a fresh clone (tested by another teammate)

#### C2. GitHub Actions PR CI — **Inike**

- [x] `pr-ci.yml` with path filters: backend matrix (one job per changed service) + frontend job
- [x] Backend job: Ruff → pytest + coverage ≥ 70 % → Docker build check
- [x] Frontend job: ESLint → `tsc` type check → Vitest + coverage → `vite build` → Docker build check
- [x] pip + npm + Docker layer caching
- [x] `.pre-commit-config.yaml` (Ruff, ESLint, Gitleaks); `dependabot.yml` (pip, npm, Docker, Actions)
- [ ] Branch protection: required checks + 1 review (with Reach)

> **Remaining follow-up:** verify `docker compose up --build` on a fresh clone
with another teammate, then have a repository admin enable branch protection
and require the PR CI checks plus one approval. Those require a running Docker
Compose installation and GitHub repository settings, respectively.

#### C3. Jenkins CD pipeline — **Reach**

- [ ] Jenkins in Docker with JCasC (`infra/jenkins/casc.yaml`): plugins, credentials, GitHub webhook
- [ ] `Jenkinsfile`: detect changes → parallel build (services + frontend) → tests → integration/E2E (API + Playwright)
- [ ] Push to Docker Hub with SHA, `latest` and semver tags
- [ ] Deploy to staging → smoke test → manual approval → deploy to production → smoke test
- [ ] Automatic rollback on failed production smoke test
- [ ] Archive JUnit, coverage, Playwright and scan reports
- [ ] *Stretch:* blue-green for one service; Ansible provisioning

#### C4. Cloud deployment — **Reach**

- [x] Docker Hub repos (`atb-*`) + access token
- [ ] VM 1 (Jenkins + staging) and VM 2 (production): Docker, `deploy` user, firewall
- [ ] `docker-compose.prod.yml` + `.env` on servers (not in git)
- [ ] Domain or public IP for the dashboard; documented rollback procedure

#### C5. Security — **Taingchhay**

- [ ] GitHub Actions: Gitleaks, Bandit + Semgrep, pip-audit, **npm audit**, hadolint
- [ ] Jenkins: Trivy (all images incl. frontend), Syft SBOM, OWASP ZAP baseline on staging (dashboard + API)
- [ ] Gate policy configured (block secrets + fixable critical/high only)
- [ ] Non-root check for every Dockerfile; security headers/CSP on frontend Nginx
- [ ] STRIDE threat model for the report; *stretch:* cosign signing

#### C6. Observability — **Rayu**

- [x] Prometheus (scrape all services, node-exporter, cAdvisor), Loki + Promtail, Grafana in Compose
- [x] Logging + metric naming conventions shared with the team
- [x] Dashboards as code: Service Overview, Infrastructure, Trading Bot, Logs, CI/CD + DORA
- [ ] Error-investigation demo rehearsed + blameless postmortem in `docs/` (runbook + worked postmortem written; **rehearsal pending** — needs the root `docker-compose.yml`)
- [ ] *Stretch:* Alertmanager → Telegram (rules load and evaluate in Prometheus; **delivery not wired** — no Alertmanager container, `alerting:` block still commented)

#### C7. Pipeline notifications & releases — **Somnang**

- [ ] Jenkins post-step → `POST /notifications/pipeline` → Telegram message with result + link
- [ ] `release.yml`: GitHub Release with auto-generated notes on `v*.*.*` tags

---

### 🅳 Part D: Project Management & Submission

#### D1. Setup & coordination — **Reach**

- [ ] GitHub repo, branch protection, PR template, issue labels, GitHub Projects board
- [ ] API contract session: OpenAPI per service + event message formats agreed and saved in `docs/`
- [ ] Weekly sync + twice-weekly stand-up message

#### D2. Report (4–5 pages) — **Reach** (editor), sections by **everyone**

- [ ] Each member writes their backend + frontend + DevOps section
- [ ] Architecture diagram exported to `docs/`
- [ ] Screenshots: dashboard, Jenkins pipeline, Docker Hub, Grafana, Loki error investigation, security reports
- [ ] All links filled in ([§16](#16-project-links))

#### D3. Presentation (10 min) — **everyone**

- [ ] Slides following [§15](#15-submission-report--presentation)
- [ ] Two full rehearsals under 10 minutes
- [ ] Backup screen recording of the full demo
- [ ] Everyone can explain the whole architecture (internal Q&A practice)

### 12.3 Shared responsibilities (everyone)

- **Write tests in the same PR as the feature** (backend: unit + API + integration for every service you call; frontend: component test + one Playwright test); a PR without tests isn't merged
- Add your service's requests to the shared Postman collection
- Keep CI green; review at least one teammate's PR per week and run their tests while reviewing
- **Understand the whole architecture.** The brief says every member must be able to explain it.

---

## 13. Project Plan / Milestones

> Deadline: **TBD** (fill in once confirmed). The plan below assumes ~5 weeks.

| Phase                                 | Week | Goals                                                                                                                                                                                 | Exit criteria                                                                                                     |
| ------------------------------------- | ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| **0. Scope**                    | 0    | This README, roles, repo setup                                                                                                                                                        | README approved by all 5 members                                                                                  |
| **1. Foundation**               | 1    | API contracts (OpenAPI), backend service template, **frontend app shell**, Compose skeleton, GitHub Actions PR CI (backend + frontend), pre-commit                              | Every service returns `/health` and the empty dashboard loads in `docker compose up`; PR checks green         |
| **2. Core features**            | 2    | **Backend:** market data, strategy signals, paper orders, portfolio ledger. **Frontend:** each owner's page showing real data. Each with its own tests                    | One full autonomous trade works locally and is visible on the dashboard                                           |
| **3. DevOps pipeline + events** | 3    | Jenkins up (JCasC), `Jenkinsfile`: build → Docker Hub → staging → approval → production + rollback; RabbitMQ + Notification Service                                             | Merge to `main` → Jenkins deploys staging, approve → production; trades and build results show up in Telegram |
| **4. Observability & security** | 4    | Loki + Prometheus + Grafana dashboards, CI/CD + DORA dashboard, all security stages (SAST, SCA, Trivy, SBOM, ZAP), E2E + Playwright tests in Jenkins; decide whether to add a QA role | Dashboards show live data; error-investigation demo works; security reports in Jenkins                            |
| **5. Polish & deliver**         | 5    | Report (4–5 pp), slides, demo rehearsal ×2, bug fixes                                                                                                                               | Report submitted; 10-min demo rehearsed under time                                                                |

**Ways of working:** GitHub Projects board · feature branches + PRs to `main` · short stand-up message 2×/week in the team chat · one weekly sync call.

---

## 14. Requirements Traceability Matrix

Every requirement from *DevOps_Project 2026.pdf* mapped to how we meet it and who owns it.

### Application Requirements (§2)

| #   | Requirement (from brief)                                                  | How we satisfy it                                                                                                                                                              | Owner                                             |
| --- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------- |
| R1  | At least 2–3 independent microservices, each with a clear responsibility | 5 services: Market Data, Strategy, Trading, Portfolio, Notification (§3)                                                                                                      | All                                               |
| R2  | REST APIs + communication between services                                | FastAPI REST + OpenAPI; Strategy→MarketData, Strategy→Trading, Trading→Portfolio/MarketData, Portfolio→MarketData, Notification→Portfolio; plus async events via RabbitMQ | All                                               |
| R3  | Each service owns its own data and database                               | 5 separate PostgreSQL DBs, no shared tables                                                                                                                                    | All                                               |
| R4  | Dockerfile per service + Docker Compose locally                           | `backend/services/*/Dockerfile`, `frontend/Dockerfile`, root `docker-compose.yml`                                                                                        | Each owner · Inike                               |
| R5  | CI/CD pipeline that runs tests and builds images                          | GitHub Actions on every PR + Jenkins CD pipeline on `main` (§8) run the tests every owner writes and build the images                                                       | Inike (Actions) · Reach (Jenkins) · All (tests) |
| R6  | Publish images to Docker Hub / registry                                   | Jenkins pushes `atb-*` images (SHA, `latest`, semver tags) after scans pass                                                                                                | Reach                                             |
| R7  | Deploy to a cloud/hosting platform                                        | Jenkins deploys to staging VM, then production VM after approval; auto-rollback                                                                                                | Reach                                             |
| R8a | Centralized logging, used to investigate an error                         | Loki + Promtail, `request_id` tracing, error demo (§10.1)                                                                                                                   | Rayu                                              |
| R8b | Metrics: availability, request rate, response time, CPU/memory            | Prometheus + Grafana, RED + USE + business metrics (§10.2)                                                                                                                    | Rayu                                              |

### Submission (§3)

| #  | Requirement                                                                                                                             | Plan                                                  | Owner          |
| -- | --------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- | -------------- |
| S1 | Concise report ~4–5 pages                                                                                                              | `docs/report.pdf`, each member writes their section | Reach (editor) |
| S2 | 10-minute presentation: overview, architecture diagram, service responsibilities, tech stack, implementation, deployment, observability | Slide plan in §15                                    | All            |
| S3 | All links (repo, images, deployed app) clearly listed in the report                                                                     | §16 Project Links, copied into the report            | Reach          |

### Presentation & Demonstration (§4)

| #  | Must explain/demo                                                         | Covered by                                                                                             | Presenter                              |
| -- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ | -------------------------------------- |
| P1 | Project overview: problem and intended users                              | §1                                                                                                    | Reach                                  |
| P2 | Services: what each does, and why we split them this way                  | §2, §3                                                                                               | Inike · Somnang · Taingchhay · Rayu |
| P3 | Architecture diagram: services, DBs, APIs, request/data flow              | §4                                                                                                    | Reach                                  |
| P4 | Implementation: tech, APIs, DBs, service-to-service communication         | §3, §5                                                                                               | Service owners                         |
| P5 | DevOps workflow demo: Docker/Compose, CI/CD, image publishing, deployment | §8, §9: PR checks in GitHub Actions, Jenkins pipeline run, Docker Hub tags, staging → production    | Reach · Inike · Taingchhay           |
| P6 | Observability: centralized logs + metrics dashboard and what they reveal  | §10                                                                                                   | Rayu                                   |
| P7 | Demo via Postman, curl, automated tests, or optional frontend             | **Web dashboard** (main demo) + Postman/curl + Playwright run + Grafana + live Telegram messages | All                                    |
| P8 | Every member understands the architecture and their contribution          | Internal walkthrough + Q&A rehearsal                                                                   | All                                    |

### Learning Outcomes (§5)

| Outcome                                                    | Demonstrated by                                                                |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Design & explain a microservices architecture              | §3–4, presentation                                                           |
| Build REST APIs & service-to-service communication         | 4 FastAPI services, HTTP calls between them                                    |
| Manage service-owned databases                             | 5 PostgreSQL DBs + migrations                                                  |
| Containerize & deploy applications                         | Dockerfiles, Compose, Docker Hub, cloud VM                                     |
| Implement a basic CI/CD workflow                           | GitHub Actions PR CI + Jenkins CD pipeline with staging, approval and rollback |
| Use centralized logs & metrics to monitor and troubleshoot | Loki/Prometheus/Grafana + error investigation demo                             |

---

## 15. Submission: Report & Presentation

### Report outline (4–5 pages)

1. Project overview: problem, users, scope (½ p)
2. Architecture diagram + service responsibilities (1 p)
3. Technology stack & implementation: APIs, DBs, communication (1 p)
4. DevOps workflow: Docker, Compose, CI/CD, registry, deployment (1 p)
5. Observability: logging, metrics, dashboards, error investigation case (1 p)
6. Security notes, challenges, lessons learned, future work (½ p)
7. **Links:** repo, Docker Hub images, deployed app, Grafana

### 10-minute presentation plan

| Time        | Section                                                                                                       | Presenter  |
| ----------- | ------------------------------------------------------------------------------------------------------------- | ---------- |
| 0:00–1:30  | Problem, users, overview, architecture diagram, dashboard tour                                                | Reach      |
| 1:30–3:00  | Market Data Service + Market page + Docker Compose (live `compose up`) + PR checks in GitHub Actions        | Inike      |
| 3:00–4:30  | Strategy + Notification Services: change a setting on the Strategy page → "Run now" → live Telegram message | Somnang    |
| 4:30–6:00  | Trading Service + Orders & Risk page, frontend architecture, security scan reports (what they caught)         | Taingchhay |
| 6:00–7:30  | Portfolio Service + Portfolio page, Grafana dashboards + error-investigation demo                             | Rayu       |
| 7:30–9:30  | Jenkins pipeline run → Docker Hub → staging → approve → production (+ Telegram build message)             | Reach      |
| 9:30–10:00 | Wrap-up / Q&A                                                                                                 | All        |

> Backup plan: record a screen capture of the full demo in case the network or cloud fails during the presentation.

---

## 16. Project Links

*(Fill in as they're created. These must also appear in the report.)*

| Item                     | Link                                                                                                                                         |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Source code (GitHub)     | _TBD_                                                                                                                                      |
| Docker Hub images        | [hub.docker.com/u/kaizen006](https://hub.docker.com/u/kaizen006) (`atb-market-data`, `atb-strategy`, `atb-trading`, `atb-portfolio`, `atb-notification`, `atb-gateway`, `atb-frontend`) |
| Web dashboard (frontend) | _TBD_                                                                                                                                      |
| Deployed API (gateway)   | _TBD_                                                                                                                                      |
| Swagger docs             | _TBD_                                                                                                                                      |
| Grafana dashboard        | _TBD_                                                                                                                                      |
| GitHub Actions runs      | _TBD_                                                                                                                                      |
| Jenkins (CD pipeline)    | _TBD_                                                                                                                                      |
| Staging gateway          | _TBD_                                                                                                                                      |
| Report / Slides          | _TBD_                                                                                                                                      |

---

## 17. Risks & Mitigations

| Risk                                                        | Impact                        | Mitigation                                                                                                                  |
| ----------------------------------------------------------- | ----------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Binance API blocked in the VM's region / rate limited       | No market data                | Pick an allowed region (e.g. Singapore); `ccxt` makes it easy to switch to Kraken/OKX; cached last price                  |
| Small VM runs out of RAM (5 DBs + RabbitMQ + observability) | Services crash                | 4 GB VM, memory limits per container; option: 1 Postgres instance with 5 separate databases/users                           |
| Telegram API unreachable / token missing                    | No notifications              | Events stay queued in RabbitMQ; notification history still visible via `/notifications`; token stored as a secret         |
| Free cloud credit runs out before the presentation          | No live demo                  | Track spend; shut down when unused; recorded backup demo                                                                    |
| Jenkins eats VM memory / needs maintenance                  | Slow or failed builds         | Separate VM from production, JCasC so it can be rebuilt in minutes, clean old builds/images                                 |
| Jenkins exposed to the internet                             | Pipeline takeover             | Login required, no anonymous access, webhook secret, credentials only in Jenkins store                                      |
| Frontend adds scope                                         | Pages unfinished at demo time | Pages are simple tables/forms/charts on a shared shell; the shell is ready in week 1; Postman/curl stays as a fallback demo |
| Integration breaks late                                     | Demo fails                    | API contracts agreed in week 1; integration test in CI from week 2                                                          |
| Uneven workload / blocked teammate                          | Delays                        | Weekly sync, board visibility, pair programming; the lead rebalances tasks                                                  |
| Secrets leaked to git                                       | Security incident             | Gitleaks pre-commit + CI; revoke first, then clean history                                                                  |

---

## 18. Conventions & Definition of Done

**Git**

- Branches: `feat/<service>-<short-desc>`, `fix/...`, `chore/...`
- Commits: Conventional Commits (`feat(trading): add risk rule for max position`)
- Every change goes through a PR into `main`, with ≥ 1 reviewer and green CI

**Backend: a service is "Done" when:**

- [ ] Code merged to `main` via a reviewed PR
- [ ] All GitHub Actions PR checks green (tests, coverage ≥ 70 %, SAST, secrets, dependencies, hadolint)
- [ ] Integration test for every service it calls
- [ ] Dockerfile builds a non-root image; it passes the Jenkins Trivy scan
- [ ] `/health` and `/metrics` work; logs are JSON with `request_id`
- [ ] OpenAPI docs are accurate; requests added to the Postman collection
- [ ] Runs in `docker compose up` and was deployed by Jenkins to staging and production
- [ ] Owner can explain it in the presentation

**Frontend: a page is "Done" when:**

- [ ] Code merged to `main` via a reviewed PR
- [ ] ESLint, `tsc`, Vitest (coverage ≥ 70 %) and `npm audit` checks green
- [ ] Shows real data from the backend through the gateway (no hard-coded mock data)
- [ ] Has loading, error and empty states; forms validate input
- [ ] One Playwright test for the page passes in Jenkins
- [ ] Works on the staging and production dashboard
- [ ] Owner can demo it in the presentation

---

<sub>CADT · Year 4 Term 1 · DevOps · Lecturer: Chandara Chea · 2026</sub>
