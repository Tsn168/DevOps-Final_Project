# Rayu — report sections (drop-in for the group report)

Scope: README §15 outline items 2, 3, 5 and the challenges item. Sources: README §3.4, §3.7, §8.5, §10,
§14; `docs/api/portfolio.openapi.yaml`; `backend/services/portfolio/`; `frontend/src/pages/{overview,portfolio}/`;
`infra/observability/`. Owner: **Rayu** (Portfolio Service, Overview + Portfolio pages, observability).

---

## 1. Portfolio Service — the accounting book

**Responsibility (README §3.4):** one service owns the ledger: virtual USDT cash, open positions, every
recorded fill, and realised / unrealised PnL. It is the only service that writes `portfolio-db`. Trading calls
it before risk-checking an order (to size it against cash and holdings) and again when a fill is recorded;
Notification calls it for the daily PnL summary.

**Contract:** `docs/api/portfolio.openapi.yaml` is authoritative. All money and quantities are decimal
**strings** with 8 decimal places (`Money = Decimal` + `f"{v:.8f}"` serialiser in `app/schemas.py`); no `float`
appears in the arithmetic. `portfolio-db` stores them as `Numeric(24, 8)`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/balance` | Cash — **one object** `{currency, cash, updated_at}` (Trading reads `balance["cash"]`) |
| GET | `/positions` | Open positions with mark-to-market unrealised PnL |
| POST | `/trades` | Record a filled trade — **idempotent on `order_id`** (201 created / 200 replay) |
| GET | `/trades?symbol=&limit=` | Ledger, newest first (default limit 100, max 1000) |
| GET | `/performance` | Equity, realised / unrealised PnL, **today's realised PnL**, win rate, trade count |
| POST | `/reset` | Restore the starting balance and delete positions + trades |
| GET | `/health` | Liveness |
| GET | `/metrics` | Prometheus text, incl. `atb_portfolio_equity_usd` |

### Ledger maths (`app/repository.py`)

| Action | Cash | Position | Realised PnL |
|---|---|---|---|
| `BUY qty @ price` | `-= qty·price + fee` | `qty += qty`; `avg_entry = (old_qty·old_avg + qty·price) / new_qty` | — |
| `SELL qty @ price` | `+= qty·price − fee` | `qty -= qty`; entry resets to 0 when flat | `+= (price − avg_entry)·qty − fee` |

- `equity = cash + Σ(quantity × mark price)`.
- `win_rate` = profitable closed SELL fills ÷ all closed SELL fills, **as a percentage in 0–100** rounded to
  2 dp (`62.5` = 62.5 %), `0.0` when nothing is closed. Both consumers render it with `%` (Overview page,
  Notification daily summary).
- A SELL larger than the quantity held raises 409 and leaves the book untouched.
- A fresh database is seeded with one account at `PORTFOLIO_STARTING_BALANCE` (10,000 USDT) on first use and
  in the app lifespan, so the demo never starts empty.

**Idempotency.** `POST /trades` first looks up `Trade.order_id`; a hit returns the stored trade with **200**
and writes nothing. The guarantee is also enforced in the schema by a **unique index**
(`ix_trades_order_id`, `alembic/versions/0001_initial.py`), so two concurrent replays cannot double-record.
Trading retries writes only on `ConnectError` / `ConnectTimeout` — cases where the request never reached the
server — and still sends `order_id` as the backstop (`backend/services/trading/app/clients.py`).

**Dependency on Market Data, and its degradation path (`app/service.py`, `app/market.py`).** Mark prices come
from `GET /prices/{SYMBOL}` (symbol with the slash dropped, e.g. `BTCUSDT`). A missing price never fails the
book:

1. fall back to the last price this process saw for that symbol, else
2. fall back to the position's average entry price (only then does unrealised PnL read exactly 0),

and flag the whole response with `"mark_price_source": "fallback"` (`"market_data"` when live). Recording
trades needs no market price at all, so an outage cannot corrupt the ledger.
`PORTFOLIO_MARKET_DATA_STRICT=true` switches to a 503 for callers that would rather fail than read a degraded
number. Reads retry transport errors twice (0.2 s fixed wait); a Market Data 503 (`no cached price yet`) is
treated as a transport error and retried too.

**Schema (`app/models.py` + migration `0001`).**

| Table | Key | Columns |
|---|---|---|
| `accounts` | `id` (always 1) | `currency`, `cash`, `updated_at` |
| `positions` | `symbol` | `quantity`, `avg_entry_price`, `realized_pnl` |
| `trades` | `id` + unique `order_id` | `symbol`, `side`, `quantity`, `price`, `fee`, `realized_pnl`, `created_at` |

**Business metric.** `atb_portfolio_equity_usd` is refreshed on every ledger change **and** immediately before
`/metrics` is scraped, using only cached prices — so a scrape is cheap and can never block on the network.
It is the series the Trading Bot dashboard plots as "Equity curve".

---

## 2. Overview + Portfolio pages

Both are thin clients over the gateway (`/api/portfolio/*`), TanStack Query, polled every **5 s**
(`POLL_INTERVAL_MS = 5_000`, `retry: 1`, `staleTime: 2_000`, refetch on window focus). Every region renders
through `QueryState`, which gives a loading state (`role="status"`), an error state (`role="alert"` with a
**Retry** button) and an empty state.

| Page | Route | Shows | Queries |
|---|---|---|---|
| Overview | `/` | Equity, **Today's PnL**, Win rate, Bot status cards; last 5 trades | `GET /portfolio/performance`, `GET /portfolio/trades?limit=5`, `GET /strategy/strategies` |
| Portfolio | `/portfolio` | Cash / Equity / Realised / Unrealised cards, open positions, equity curve, ledger, reset | `GET /portfolio/balance`, `/performance`, `/positions`, `/trades?limit=200` |

- **Isolation of failures.** Overview uses three independent queries, so a Portfolio outage still renders the
  bot-status card from Strategy. Both pages have an error-state test that mocks a 503 (`OverviewPage.test.tsx`,
  `PortfolioPage.test.tsx` "shows the error state when a region fails").
- **Honest labelling.** The Overview headline is **"Today's PnL"**, read straight from
  `performance.today_realized_pnl`: the realised PnL of fills closed since 00:00 UTC, so it is a **calendar-day**
  figure, not a rolling 24 h window. All-time realised PnL sits in the hint ("Realised today (UTC) · all-time
  realised …"). It deliberately excludes unrealised PnL, so today's number cannot move with a mark price the
  page does not control; the label states exactly what is measured rather than implying a total.
- **Reset flow.** Two clicks: "Reset portfolio" opens an inline confirmation, then `POST /portfolio/reset`;
  on success every query keyed `['portfolio']` is invalidated and the page refetches; failures render the error
  text. This is the one mutating action on the page, so it is deliberately not a single-click button.
- **Equity curve — an approximation, and it says so.** There is no `/equity-history` endpoint, so the chart
  starts at `starting_balance` and walks the ledger oldest → newest applying BUY outflows and SELL inflows
  minus fees (`pages/portfolio/equity.ts`). It ignores mark-to-market moves while a position is open, so the
  panel is titled **"Est. equity"** and the screen-reader text states "This is a cash-flow approximation, not
  mark-to-market equity." The curve is drawn with a hand-rolled SVG `<polyline>` because the frontend has no
  chart dependency (`frontend/package.json`).
- **A degraded mark price is badged, not silently zeroed.** `Position` and `Performance` both carry
  `mark_price_source: 'market_data' | 'fallback'` (`frontend/src/app/api/portfolio.ts:22,51`). On the Portfolio
  page the **Mark price** cell appends a muted `stale` badge when the source is `fallback`
  (`pages/portfolio/PositionsTable.tsx`), with a title explaining that Market Data was unreachable so the
  position is marked at its average entry price. The accompanying `unrealised PnL` therefore reads `0` by
  construction rather than by market movement, and the badge makes that visible instead of implying a
  confident zero.

---

## 3. Observability (DevOps area)

Two independent pipelines, one Grafana.

| Pipeline | Path | Config |
|---|---|---|
| Logs | container stdout (JSON) → **Promtail** (`docker_sd` on `/var/run/docker.sock`) → **Loki** → Grafana Explore | `infra/observability/promtail/promtail-config.yml`, `loki/loki-config.yml` |
| Metrics | each `/metrics` → **Prometheus** (15 s scrape) → Grafana | `prometheus/prometheus.yml`, `alerts.yml` |

Promtail turns the compose service name into a `service` label and hard-codes `job="docker"`, so the two
README §10.1 queries work unchanged: `{service="trading"}` and `{job="docker"} |= "<request_id>"`. Only
low-cardinality values become stream labels (`service`, `container`, `stream`, `level`); `request_id`,
`status`, `path`, `duration_ms` and friends are shipped as **structured metadata** so one request does not
create a new stream. Loki runs single-binary with filesystem storage, TSDB schema v13 and 168 h retention.
Loki's datasource declares a `derivedFields` matcher on `"request_id"` so the id is clickable in Grafana and
jumps to every other line carrying it.

**The `X-Request-ID` story.** The gateway keeps a caller-supplied `X-Request-ID` and otherwise mints one
(`map $http_x_request_id $req_id` in `infra/gateway/gateway.conf`), sets it on every proxied request and echoes
it to the browser (`api-headers.conf`). Market Data, Strategy, Portfolio and Notification each have middleware
that takes the header or generates a UUID, logs it on every line and forwards it on downstream calls (Portfolio
→ Market Data, Strategy → Market Data/Trading, Trading → Portfolio/Market Data). Events carry it too
(`docs/events/order-events.md`), so the pivot spans sync and async. **Trading is the exception**: it forwards
the header but logs plain text (see §4), so it is the one service whose lines cannot be pivoted on directly.

**Five provisioned dashboards** (`infra/observability/grafana/dashboards/`, provisioned as code, folder "ATB"):

| Dashboard | UID | Substance |
|---|---|---|
| Service Overview | `atb-service-overview` | `up` per service, request rate, 5xx ratio, p95 latency, "Targets currently down" (`up == 0`) |
| Infrastructure | `atb-infrastructure` | node CPU/RAM/load/filesystem, per-container CPU/memory/network (cAdvisor) |
| Trading Bot | `atb-trading-bot` | `atb_portfolio_equity_usd` (stat + curve), signals, orders by side/status, exchange fetch errors, fetch p95, notifications |
| Logs | `atb-logs` | log volume and errors per service, filtered stream, and a "Request trace ($request_id)" panel |
| CI/CD & DORA | `atb-cicd-dora` | deployment frequency, lead time, change failure rate, time to restore, build durations |

**Alert rules** (`prometheus/alerts.yml`): `ServiceDown` (`up == 0`, 1 m), `HighErrorRate` (5xx share > 5 %
over 5 m, per service), `HighLatencyP95` (> 1 s over 5 m), `ExchangeFetchFailing`
(`rate(atb_exchange_fetch_errors_total[5m]) > 0`), `NoTradesInAnHour` (bot up but idle). The rules are written,
lint-checked (`promtool check rules` in `infra/observability/tests/validate-configs.sh`) and **loaded and
evaluated** — `rule_files` in `prometheus.yml` points at `alerts.yml`, so all five appear in
`curl localhost:9090/api/v1/rules` and fire in `ALERTS{alertstate="firing"}` when their expression holds.
What is **not** configured is delivery: the `alerting:` block is still commented out and there is no
Alertmanager container, so an alert is visible in Prometheus and Grafana but never reaches Telegram.

**DORA mapping (README §8.5)** — the CI/CD dashboard reads the Jenkins Prometheus plugin:

| DORA metric | Panel | Query |
|---|---|---|
| Deployment frequency | Deployment frequency (/day, 7d) | `sum(increase(default_jenkins_builds_success_build_count_total{job="jenkins"}[7d])) / 7` |
| Lead time | Lead time (proxy, successful builds) | build-duration sum ÷ count, per successful build |
| Change failure rate | Change failure rate (7d) | `failed / (success + failed)` |
| Time to restore | Time to restore (proxy) | build-duration sum ÷ failed build count |

Two of the four are labelled **proxies** on purpose: the plugin exposes build counts and durations, not
merge-to-deploy timestamps or incident start/end. Reporting them as proxies is more useful than a number that
looks precise and is not.

---

## 4. The error-investigation case

The required demo (README §10.1): kill Market Data, watch the failure surface in metrics, then follow one
request through the logs.

| Step | What happens | Where it is visible |
|---|---|---|
| T+0 | `docker compose stop market-data` | Service Overview "Targets currently down" (`up == 0`) within one scrape |
| T+1 | Strategy cannot fetch candles | `POST /api/strategy/strategies/{id}/run` → **503** "Market Data unavailable: …" |
| T+1 | 5xx ratio climbs for `service="strategy"` | Service Overview 5xx panel (`HighErrorRate` evaluates the same ratio and fires once it has stayed above 5 % for its 5 m `for:` period) |
| T+2 | Portfolio degrades instead of failing | `/positions` and `/performance` return 200 with `mark_price_source: "fallback"`. The mark is the last price that process saw, or the entry price when nothing was cached (only then is unrealised PnL 0). Log line "mark price unavailable; using a fallback price" with `request_id`, `symbol`, `error` |
| T+2 | Trading refuses new orders | `atb_orders_total{status="REJECTED"}`; log line `order <id> BUY … BTC/USDT -> REJECTED DEPENDENCY_UNAVAILABLE` with detail `market-data: GET /prices/BTCUSDT failed: …` (log level INFO — a rejected paper order is not an error) |
| T+3 | Presenter pivots in Loki | `{service="trading"} \|= "REJECTED"` → the failing call; `{job="docker"} \|= "<request_id>"` → gateway ingress + the other services that saw the same id |
| T+4 | Root cause stated | Market Data is down, not Strategy, Trading or Portfolio: their own `up` is 1, their books are consistent, and every failure names `/prices/…` |
| T+5 | Recovery | `docker compose start market-data`; `up{job="market-data"}` → 1; 503s stop; `mark_price_source` → `market_data`; orders fill; equity moves |

Two honest notes that make the demo credible:

- The **error-rate spike is Strategy's**, because Strategy turns an unreachable dependency into a 503. Trading
  deliberately does **not**: a dependency failure comes back as a clean `REJECTED` order (HTTP 201), by design
  — a rejected paper order is not a server error. So the metric to point at for trading is
  `atb_orders_total{status="REJECTED"}`, not a 5xx ratio.
- Trading logs **plain text** (`logging.basicConfig(..., "%(asctime)s %(levelname)s …")`), so its lines carry no
  `request_id` and the `{service="trading"} |= "ERROR"` query returns nothing for a rejected order. The
  reliable entry point is the gateway line for the failing request (`"status":503`, which does carry
  `request_id`), or the trading line's `order_id`. Closing that gap is in "what I'd do next".

---

## 5. Challenges and lessons learned

| # | Problem | How it was caught | Resolution |
|---|---|---|---|
| 1 | `/balance` shape drift: a list vs a single object | Trading reads `balance["cash"]`; a list would raise `TypeError` at runtime, not at build time | Fixed as **one object in the contract first** (`portfolio.openapi.yaml`, "a single object (not a list)"), mirrored in the frontend `Balance` type, and locked by `test_balance_is_a_single_object_with_cash` plus an integration test that drives Trading's real `PortfolioClient` (runs when the Trading tree is present) |
| 2 | `win_rate` unit mismatch (0..1 vs 0–100) across three consumers | The frontend appends `%`, Notification formats `f"{win_rate:g}%"` — a 0..1 value would render "0.625 %" | Defined once as a percentage in the OpenAPI schema (`minimum: 0`, `maximum: 100`), asserted at 100.0 / 50.0 / 0.0 in ledger tests, and pinned by an integration test that checks the exact field access Notification performs (`win_rate` is a float, `equity`/`realized_pnl`/`unrealized_pnl` are strings) |
| 3 | No chart library in the frontend | `frontend/package.json` ships only React, React Router and TanStack Query — nothing that draws a chart | Hand-rolled SVG `<polyline>` with circles and `<title>` tooltips, plus `<p class="sr-only">` describing the series — works, is accessible, and adds no dependency to the bundle |
| 4 | Promtail had to parse three log shapes | One pipeline: FastAPI JSON (`timestamp`/`level`/`message`), gateway JSON (`time`/`uri`/`status`, no level or message), and Trading's plain `asctime` text | Ordered stages: `json` → `regex` (plain text) → `template` (derive `level` from status, build `message`, alias `time`→`timestamp`) → labels → `timestamp` with `RFC3339Nano` and asctime fallbacks (`action_on_failure: fudge`) |
| 5 | SQLite returns naive datetimes in tests | `datetime.fromisoformat(...)` would come back without `tzinfo`, so the API could ship a timestamp the browser reads as local time | `schemas.utc_iso` treats a naive value as UTC and emits RFC 3339 with an offset; `test_balance_is_a_single_object_with_cash` asserts `tzinfo is not None` |
| 6 | Float leakage in money paths | JSON floats like `0.1` cannot round-trip to 8 dp | Decimal end-to-end: `Numeric(24,8)` columns, `Decimal` arithmetic, `f"{v:.8f}"` serialiser, `:f` formatting in Trading's client, and a `test_amounts_never_lose_precision_to_float` |

The pattern behind all six: **write the contract first, then pin it with a test that fails loudly**. Every one
of these was a cross-service shape or unit question that no compiler could catch on its own.

---

## 6. What I'd do next

- **`GET /equity-history`** on Portfolio: persist a mark-to-market equity point per ledger change (or per
  scrape interval) so the Portfolio page plots real equity instead of the labelled cash-flow approximation.
- **Alertmanager → Telegram**, reusing Notification's bot: uncomment the `alerting:` block in
  `prometheus.yml`, add the container, route critical alerts to the group chat. The rules are already loaded
  and firing in Prometheus; only the delivery path is missing.
- **Finish the trace story**: JSON logs + `request_id` in Trading (so `{service="trading"} |= "ERROR"` works as
  written in README §10.1) and log the 503 detail in Strategy.
- **Enable the Jenkins scrape job** and a RabbitMQ target so the DORA and queue-depth panels show live data
  instead of waiting for the pipeline lane.
