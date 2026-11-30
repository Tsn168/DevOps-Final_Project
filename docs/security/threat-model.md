# STRIDE threat model

Owner: **Taingchhay** (README §11.3, C5). Scope: the system in README §4 (gateway, frontend, 5 FastAPI services, 5 PostgreSQL DBs, RabbitMQ, observability stack, Jenkins, Docker Hub, 2 VMs). It's a **paper-trading** demo with no real money and no user accounts, so the main assets are the **integrity** of the trading flow, the **secrets** (Telegram token, Docker Hub token, SSH deploy key, DB passwords), and **availability** for the live demo.

## Trust boundaries

1. **Internet → API gateway** (port 80) and **→ Grafana** (3000) / **Jenkins** (8080)
2. **Gateway → internal services** (Docker network; services and DBs are not published)
3. **Services → external APIs** (Binance public API, Telegram Bot API)
4. **GitHub → Jenkins → Docker Hub → VMs** (the supply chain)

## Threats and mitigations

| STRIDE | Threat (in our system) | Mitigation | Status |
|---|---|---|---|
| **S**poofing | Someone calls `POST /api/trading/orders` directly and pretends to be the Strategy Service | Internal-only routes: gateway rate limit; *stretch:* the gateway blocks public `POST /api/trading/orders` (only Strategy calls it, inside the Docker network) | Planned (A6 Reach) |
| Spoofing | Fake GitHub webhook triggers Jenkins builds | Webhook secret; Jenkins login required, no anonymous access | Planned (C3 Reach) |
| **T**ampering | Order with a negative / huge quantity or a malformed symbol | Pydantic validation server-side: `quantity > 0`, 8 dp max, symbol regex, `extra="forbid"` | ✅ Done (Trading `OrderRequest`, unit-tested) |
| Tampering | Risk rules set to unsafe values (e.g. 1000 % position) | `RiskRules` limits (0 < max_position_pct ≤ 100 …) enforced server-side and in the form | ✅ Done (Trading + Orders page) |
| Tampering | SQL injection via query parameters | SQLAlchemy bound parameters; Semgrep rule `atb-sql-string-formatting`; Bandit | ✅ Rule ready; ORM when DB is added |
| Tampering | Modified image pushed to our Docker Hub repo | Docker Hub token only in the Jenkins credentials store; images tagged by git SHA; *stretch:* cosign sign + verify | Partly planned |
| **R**epudiation | Can't tell who/what caused a trade or a failure | Every order stores `signal_id`; `X-Request-ID` is logged in every service and carried in events; Jenkins build history; PR reviews | ✅ Designed (events carry `request_id`) |
| **I**nformation disclosure | Secrets committed to git | Gitleaks pre-commit + CI; `.env` is git-ignored, only `.env.example` is committed | ✅ Config ready |
| Information disclosure | Stack traces / DB errors returned to the browser | FastAPI `debug` off (Semgrep rule); generic error responses; ZAP checks staging | ✅ Rule ready |
| Information disclosure | Internal services or DBs reachable from the internet | Only the gateway (80) and Grafana (3000) are published; DBs have no host ports; VM firewall | Planned (C1/C4) |
| Information disclosure | Secrets or PII in logs | Logging convention: no secrets in logs (README §10.1) | Planned (C6 Rayu) |
| **D**enial of service | Flood of requests to the gateway | Nginx rate limiting (`limit_req`) | Planned (A6 Reach) |
| Denial of service | Binance / Portfolio down makes Trading hang | Timeouts + retries on every call; Trading rejects with `DEPENDENCY_UNAVAILABLE`; Semgrep rule `atb-http-call-without-timeout` | ✅ Logic + rule ready |
| Denial of service | Notification down blocks trading | Async RabbitMQ events, durable queue; a publish failure never rejects a trade | ✅ Designed |
| Denial of service | Container eats all VM memory | Memory limits per container in Compose | Planned (C1 Inike) |
| **E**levation of privilege | Container escape / host takeover from a compromised service | Non-root containers (`check-nonroot.sh`, hadolint DL3002); slim pinned base images; Trivy | ✅ Checks ready; frontend runs as uid 101 |
| Elevation of privilege | Jenkins admin takeover → deploy anything to production | Jenkins behind login, admin restricted, JCasC; manual approval before production; least-privilege `deploy` SSH user | Planned (C3/C4 Reach) |
| Elevation of privilege | XSS on the dashboard runs code in an operator's browser | React escaping; no `dangerouslySetInnerHTML` (Semgrep rule); strict CSP `script-src 'self'` | ✅ Done |

## Residual risks (accepted for a student demo)

- No user authentication on the dashboard (out of scope, README §1). Anyone with the URL can change risk rules or reset the demo portfolio. Mitigation for the demo: share the URL only with graders. Production-grade fix: SSO or basic auth at the gateway.
- Grafana is public on port 3000. Keep the admin password in `.env` on the server and turn off anonymous editing.
