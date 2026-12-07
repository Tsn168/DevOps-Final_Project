# Postmortem — template and worked example

README §10.1 requires a short **blameless postmortem** in `docs/` after the error-investigation demo.
This file is two things: the template the team fills in for any future incident, and one **completed
example** (the Market Data outage that the demo deliberately creates) so there is a reference for what
"done" looks like.

Owner: **Rayu**. Related: `docs/observability/error-investigation-runbook.md`.

---

## How to use this file

1. Copy §"Template" into `docs/observability/postmortems/YYYY-MM-DD-<short-slug>.md`.
2. Fill every field. "Unknown" is an acceptable answer; a blank is not.
3. Keep it blameless: describe **systems and processes**, never people. Not "X forgot to add a timeout" but
   "the client had no timeout configured, and no test asserted one".
4. Add the one-line "lessons for the report" entry, so the group report can cite the incident.

**Blameless rules (non-negotiable):**

- No names in the timeline or the root cause. Roles are fine ("the on-call operator"), names are not.
- No "should have been more careful". Ask instead: what made the careful action hard, unlikely, or invisible?
- Every action item names a **mechanism** (a test, a check, a default, an alert), not an intention
  ("be careful" is not an action item).
- Assume everyone acted reasonably with the information they had at the time.

---

# Template

## 1. Summary

> Two or three sentences: what broke, for how long, who noticed, what fixed it. Someone who reads only this
> must still be correct.

## 2. Impact

| Dimension | Detail |
|---|---|
| User-visible effect | |
| Services affected | |
| Data affected | (none / degraded / lost — say which, and why) |
| Duration | start → detection → mitigation → resolution |
| Severity | (info / warning / critical) and why |

## 3. Detection

| Question | Answer |
|---|---|
| How was it noticed? | (dashboard / alert / log / a person) |
| How long until noticed? | |
| Did an alert fire, and when? | |
| What would have caught it sooner? | |

## 4. Timeline

All times UTC. Objective events only — commands run, responses returned, alerts changed state.

| Time | Event | Evidence |
|---|---|---|
| | | |

## 5. Root cause

> The mechanism, stated so that it could be reproduced. "The service was down" is a symptom; "the container
> was stopped and nothing restarted it because `restart:` was not set" is a root cause.

## 6. Contributing factors

> Conditions that made the failure more likely or the recovery slower. Not causes — contributors.

- 
- 

## 7. What went well

> Specific. "The fallback path meant the dashboard showed a flagged number instead of an error page."

- 

## 8. What was luck

> The honest section. Things that helped but were not designed to.

- 

## 9. Action items

| # | Action | Type (prevent / detect / mitigate) | Owner | Due | Issue |
|---|---|---|---|---|---|
| 1 | | | | | |

## 10. Lessons for the report

> One or two sentences the report can quote, and which section it belongs in (README §15 outline item 5 or 6).

---

# Worked example — Market Data outage, 2026-12-07

This is the incident the demo creates on purpose. It is written exactly as a real postmortem would be, so the
team has a filled-in reference.

## 1. Summary

During a rehearsed failure drill, the Market Data Service was stopped. Strategy could no longer read candles
and returned `503` on evaluation. Trading refused orders with `status: REJECTED`,
`reject_reason: DEPENDENCY_UNAVAILABLE`. Portfolio kept answering `200` and marked every price as
`mark_price_source: "fallback"`. No ledger data was lost. The failure was detected
from the Service Overview dashboard (`up{job="market-data"} == 0`), traced to its source in Loki using a
single `request_id`, and resolved by restarting one container.

## 2. Impact

| Dimension | Detail |
|---|---|
| User-visible effect | New orders were rejected instead of filled; the Portfolio page showed marks flagged `fallback`, so unrealised PnL reflected the last cached price rather than a live one |
| Services affected | `market-data` (failed); `strategy`, `trading` (degraded, rejected); `portfolio` (degraded but correct) |
| Data affected | **None.** No trade was recorded during the outage window; positions, cash and the ledger were unchanged |
| Duration | stopped at T+0, seen on the dashboard ≈ T+0:15 (one scrape), mitigated at T+4:00, fully healthy ≈ T+5:00 |
| Severity | **warning** — no data loss, no silent wrong number, one dependency removed |

## 3. Detection

| Question | Answer |
|---|---|
| How was it noticed? | `up{job="market-data"} == 0` on the Service Overview dashboard — a human watching a panel |
| How long until noticed? | ≈ 15 s, the scrape interval — the panel was already on screen |
| Did an alert fire, and when? | **Yes.** `ServiceDown` (`up == 0`, `for: 1m`) began firing at T+1:00 — visible in `curl localhost:9090/api/v1/rules`, on Prometheus `/alerts`, and via `ALERTS{alertstate="firing"}` in Grafana. Nobody was notified, because delivery is not configured (`alerting:` is commented out and there is no Alertmanager) |
| What would have caught it sooner? | An Alertmanager → Telegram route pushing to the group chat instead of requiring a dashboard to be watched. The rule evaluated correctly; the delivery path is not deployed |

## 4. Timeline

All times UTC relative to the drill start.

| Time | Event | Evidence |
|---|---|---|
| T+0:00 | `market-data` container stopped | `docker compose stop market-data` |
| T+0:15 | First failed scrape | `up{job="market-data"} == 0` |
| T+0:15 | Service Overview "Targets currently down" gains a row | `up == 0` |
| T+1:00 | Down state confirmed on the dashboard and by `curl`; `ServiceDown` starts firing | `up{job="market-data"} == 0`; `curl` to `/api/...` fails; `ALERTS{alertstate="firing"}` |
| T+1:30 | Strategy evaluation returns 503 | `POST /api/strategy/strategies/{id}/run` → `503 Market Data unavailable: …` |
| T+1:30 | 5xx ratio rises for `service="strategy"` | `sum by (service) (rate(http_requests_total{status=~"5.."}[5m]))` |
| T+2:00 | Trading rejects an order | `201` body `"status":"REJECTED"`, `reject_reason: DEPENDENCY_UNAVAILABLE`; `atb_orders_total{status="REJECTED"}` increments |
| T+2:00 | Portfolio logs the fallback warning | `mark price unavailable; using a fallback price`, with `request_id`, `symbol`, `error` |
| T+2:30 | Portfolio answers 200 with `mark_price_source: "fallback"` | `GET /api/portfolio/performance` |
| T+3:00 | Trace joined across services from one `request_id` | `{job="docker"} \|= "<request_id>"` |
| T+3:30 | Root cause identified | no `market-data` log lines after T+0; every failure names `GET /prices/BTCUSDT` |
| T+4:00 | `market-data` restarted | `docker compose start market-data` |
| T+4:20 | Target back up | `up{job="market-data"} == 1` |
| T+5:00 | Health restored | 5xx → 0, `mark_price_source: "market_data"`, orders fill, `atb_portfolio_equity_usd` moves |

## 5. Root cause

The Market Data Service process was absent, so its HTTP endpoint was unreachable. Every consumer handles that
case explicitly, so the outage surfaced as **three different, correct behaviours** rather than one generic
failure:

- Strategy fetches candles synchronously to evaluate a strategy; with no upstream it cannot produce a signal
  and returns `503` with the dependency named in `detail`.
- Trading fetches a price and an account snapshot before deciding; with no price it returns a `REJECTED` order
  (HTTP 201) carrying `DEPENDENCY_UNAVAILABLE` and the failing path. It does not invent a fill price.
- Portfolio fetches a mark price only for valuation; with no price it falls back to the last known price,
  then to the average entry price, sets `mark_price_source: "fallback"` and keeps the book readable.

The system behaved as designed. The incident is therefore about **the missing dependency**, not about any
service mishandling it.

## 6. Contributing factors

- The observability stack scrapes every 15 s, so the "down" signal can lag the stop by up to one interval.
- The alert rules are loaded and `ServiceDown` did fire, but delivery is unconfigured: the `alerting:` block is commented out and no Alertmanager container exists, so a firing alert had no path to a human and detection depended entirely on someone having the right dashboard open.
- The Trading service logs plain text without `request_id`, so a trace cannot *start* from a Trading error
  line; it has to start from the gateway or from Strategy/Portfolio.

## 7. What went well

- **Fault isolation held.** Three consumers survived one dead dependency without a single 5xx from Trading or
  Portfolio, and without an invented price.
- **Degradation was labelled.** `mark_price_source: "fallback"` made the degraded number self-describing, so
  nobody could mistake it for a live mark.
- **The book stayed consistent.** No trade was recorded, so no cash or position moved; recovery needed no
  reconciliation.
- **One id was enough.** `X-Request-ID` propagated through the gateway and the services that log JSON, so a
  single query showed the whole chain.

## 8. What was luck

- The drill was performed while no order was in flight; a rejected order is clean, but a stop landing between
  a fill and the Portfolio `POST /trades` would have exercised a rarer path.
- The demo had a human watching the dashboard, which is why detection took 15 s. Without that, the first
  notification would have been a failed order.
- The seeded demo account held no open position at T+0, so the fallback path was exercised in its simplest form. With an open position, the panel would have shown a stale-but-flagged mark — still correct, but harder to explain live.

## 9. Action items

| # | Action | Type | Owner | Due | Issue |
|---|---|---|---|---|---|
| 1 | Make Trading emit JSON logs including `request_id`, so `{service="trading"} \|= "ERROR"` works as README §10.1 describes | detect | Rayu | next sprint | — |
| 2 | Add Alertmanager + a Telegram receiver (reuse Notification's bot) and uncomment the `alerting:` block in `prometheus.yml`, so a firing alert reaches the group chat (`rule_files` is already active; only delivery is missing) | detect | Rayu | next sprint | — |
| 3 | Surface `mark_price_source` as a badge on the Portfolio and Overview pages so degradation is visible, not just logged | mitigate | Rayu | next sprint | — |
| 4 | Add a compose `healthcheck` to every service (the observability stack already uses `restart: unless-stopped`) so a *crashed* process self-heals; a deliberate `docker compose stop` still needs an explicit `start`, which is what makes it a usable drill | prevent | Inike | with root compose | — |
| 5 | Log the 503 `detail` in Strategy at WARNING with `request_id`, so the trace can start from the failing service | detect | Somnang | next sprint | — |

## 10. Lessons for the report

> "One dependency was removed and three services failed in three different, *correct* ways: two refused work
> and one served a labelled approximation. Fault isolation is not one behaviour — it is a decision per
> consumer about whether to fail, refuse, or degrade."

Belongs in README §15 outline item 5 (observability / error investigation), with a cross-reference from
item 6 (challenges and lessons learned).
