# Rayu — speaker notes, 6:00–7:30

Slot per README §15 / §12.2: **"Portfolio Service + Portfolio page, Grafana dashboards + error-investigation
demo"**. 90 seconds. Presenter: Rayu. Operator (if someone else drives the demo): follow
`docs/observability/error-investigation-runbook.md`.

Two things must land in the room: **the ledger is correct and idempotent**, and **one request can be followed
across every service**. Everything else is support.

---

## Before you stand up (60 s checklist)

| # | Do this | Why |
|---|---|---|
| 1 | Grafana open on **Service Overview**, second tab on **Explore → Loki** | the demo happens in these two tabs |
| 2 | **Trading Bot** dashboard open in a third tab | for the equity number after recovery |
| 3 | Portfolio page open at `/portfolio`, seeded (10,000, one BUY, one SELL) | a populated ledger tells the story better than an empty one |
| 4 | Terminal in the repo root, `docker compose ps` already run once | the one command you type is `stop` / `start` |
| 5 | Screen recording of this exact run exists and is openable | the fallback line at the bottom |
| 6 | Know your numbers: equity, trade count, win rate | you will be asked |

---

## Beat sheet (90 seconds)

| Beat | Clock | Say (exact) | Show |
|---|---|---|---|
| 1 | 0:00–0:20 | "I own the accounting book. It holds virtual cash, positions and every fill — and it is the only service that writes `portfolio-db`." | `/portfolio` page, top cards |
| 2 | 0:20–0:40 | "Every amount is a decimal string, 8 places, no floats. A replayed trade is not recorded twice: `order_id` is unique, so a replay returns the original with 200." | `POST /trades` twice via curl, or the ledger showing one row |
| 3 | 0:40–0:55 | "The page polls every five seconds. The equity curve is a cash-flow approximation and it is labelled as one, because there is no history endpoint yet." | "Est. equity" panel |
| 4 | 0:55–1:10 | "This is my DevOps half. Two pipelines: logs go stdout → Promtail → Loki; metrics go `/metrics` → Prometheus. One request id ties them together." | **Service Overview** dashboard |
| 5 | 1:10–1:22 | "Watch what one dependency failure does." *(operator: `docker compose stop market-data`)* "Trading now refuses the order instead of inventing a price, and Portfolio serves a number marked `fallback`." | 5xx panel + Trading Bot orders; `curl` the order |
| 6 | 1:22–1:30 | "Same request id across the gateway and the services. Root cause: Market Data. Restart it — and we are green again." | Loki `{job="docker"} \|= "<id>"`, then `start` |

**If you are running late, cut beat 3 first.** Never cut beats 5 and 6 — that is the required demo.

---

## Beat 1 — the service (20 s)

> "Portfolio is the accounting book. Virtual cash, open positions, and every fill ever recorded. It is the
> only service that writes `portfolio-db` — one database per service, no shared tables."

If a slide is up: the 8-endpoint table (`/balance`, `/positions`, `/trades` GET+POST, `/performance`,
`/reset`, `/health`, `/metrics`).

## Beat 2 — correctness (20 s)

> "Money is a decimal string with eight places. No float anywhere in the arithmetic — a float cannot
> round-trip eight decimals.
>
> Recording a trade is idempotent on `order_id`. There is a unique index on it, so if Trading retries, the
> replay returns the original trade with 200 and records nothing. That is a database guarantee, not a
> convention."

Point at the ledger row count on screen. One row after two identical `POST`s is more convincing than the
sentence.

## Beat 3 — the page, and one honest caveat (15 s)

> "This page polls every five seconds. Equity, cash, positions, ledger, and a reset button that asks twice.
>
> The curve is an estimate. There is no `/equity-history` endpoint yet, so it applies cash flows from the
> ledger and ignores mark-to-market while a position is open. That is why the panel is titled *Est. equity*
> and the accessible text says 'cash-flow approximation'."

Saying the caveat yourself is stronger than being caught by it.

## Beat 4 — observability (15 s)

> "Two pipelines. Logs: every container writes to stdout, Promtail ships them into Loki, Grafana queries them.
> Metrics: every service exposes `/metrics`, Prometheus scrapes it every fifteen seconds.
>
> The gateway sets `X-Request-ID` on every request, and the services log it, so a single id is a thread through
> the system."

Show the Service Overview dashboard: availability row, 5xx ratio, p95 latency.

## Beat 5 — the failure (12 s)

> "One dependency removed, nothing else changed."

*(operator stops `market-data`)*

> "Strategy cannot read candles, so it returns 503. Trading will not invent a fill price — the order comes
> back `REJECTED` with `DEPENDENCY_UNAVAILABLE`. Portfolio keeps serving the book, but every position is
> marked `fallback`. Three services, three correct behaviours."

Show: 5xx panel rising for `strategy`; the `curl` response with `"status":"REJECTED"`.

## Beat 6 — the trace and recovery (8 s)

> "Now the same request, one id, every service."

Run `{job="docker"} |= "<request_id>"` → gateway ingress, the Trading rejection, the Portfolio warning, and
**no Market Data line after T+0**.

> "Absence is the evidence. Restart it."

*(operator starts `market-data`)* → `up{job="market-data"}` returns to 1.

---

## Q&A — likely questions, tight answers

**1. Why weighted-average cost and not FIFO?**
> "One row per symbol holds `quantity`, `avg_entry_price` and realised PnL. FIFO needs a lot per buy and a
> matching rule per sell. For a paper-trading demo the average gives the same realised PnL when a position is
> fully closed, with a single row and no matching logic to get wrong. FIFO is a schema change, not a bug fix."

**2. How exactly is idempotency guaranteed?**
> "Three layers. The client sends Trading's `order_id`; the handler looks it up first and returns the stored
> trade with 200 if found; and `order_id` is a unique index, so a concurrent duplicate fails at the database
> rather than double-recording. Trading also only retries a write when the connection never opened."

**3. What happens when Market Data dies?**
> "Portfolio degrades: last known price, else average entry, and the response says `mark_price_source:
> fallback`. Recording trades never needs a price, so the book cannot be corrupted. Strategy returns 503.
> Trading returns a rejected order. Nothing invents a number silently."

**4. Why is the equity curve approximate?**
> "There is no equity history, and equity depends on mark prices over time, which we do not store. The curve
> replays cash flows from the ledger, which is exact for cash and ignores open-position repricing. It is
> labelled *Est. equity*, and the fix is an `/equity-history` endpoint — it is on the list."

**5. How is win rate defined?**
> "Profitable closed SELL fills over all closed SELL fills, times one hundred, two decimals. Zero when
> nothing is closed. Fees are inside realised PnL, so a sell that only wins before fees counts as a loss —
> there is a test for exactly that. Both the page and the Telegram summary render it with a percent sign."

**6. How does the `request_id` trace actually work?**
> "The gateway keeps an incoming `X-Request-ID` or mints one, sets it on the proxied request and echoes it to
> the browser. Market Data, Strategy, Portfolio and Notification log it on every line and forward it
> downstream. Trading forwards it but still logs plain text — that is the one gap, and it is on my list.
> Promtail extracts the id as structured metadata, and the Loki datasource makes it clickable. The event
> payloads carry it too, so the trace crosses the async path."

**7. Why Loki and Prometheus, not Prometheus alone?**
> "Metrics tell you *what* changed — 5xx went up, a target is down. They cannot tell you *which dependency*
> failed for *which request*. Logs give the request id, the failing URL and the error text. You need both:
> metrics for the shape of the failure, logs for the cause."

**8. What would you improve?**
> "`/equity-history` for a real equity curve; Alertmanager pushing to Telegram so you do not have to be
> watching a dashboard; JSON logs with `request_id` in Trading, which today logs plain text; and a
> `mark_price_source` badge on the page so degradation is visible, not just logged."

**9. (If asked about the DB)** "PostgreSQL in Docker, SQLite in the unit tests, same SQLAlchemy models and an
Alembic migration. The only trap was SQLite returning naive datetimes — the serialiser assumes UTC and emits
RFC 3339 with an offset, and a test asserts it."

---

## If the demo breaks

Say this, calmly, then switch to the recording:

> "The stack is not cooperating — that is Docker, not the design. I recorded this exact run, so let me show
> you the same sequence."

Then: screen recording → the same six beats, narrating over it. **Do not debug live on stage**; offer to debug
after the talk.

The README's own backup plan (§15) says the same thing: keep a screen capture of the full demo in case the
network or cloud fails.

If only one query is broken:

- **Loki empty** → fall back to `curl` + the Portfolio `mark_price_source` field, and say the log pipeline is a
  second artifact you can show after the talk.
- **Grafana empty** → show Prometheus at `:9090/graph` with `up{job="market-data"}`; it is the same data.
- **`stop market-data` does nothing visible** → run the `POST /api/trading/orders` `curl`; the rejected body is
  the proof, and it does not depend on any dashboard.
