# Error investigation — operator runbook

**Purpose:** reproduce and narrate the required observability demo (README §10.1): Market Data goes down, the
failure surfaces in metrics, one request is traced across services in Loki, the root cause is named, and the
system recovers. Written so a second person can drive it while the presenter talks.

Owner: **Rayu**. Config sources: `infra/observability/**`, `infra/gateway/gateway.conf`,
`backend/services/portfolio/app/`, `backend/services/strategy/app/`, `backend/services/trading/app/`.

---

## 1. Prerequisites

| Check | Command / place | Expected |
|---|---|---|
| Application stack up | `docker compose ps` in the repo root | `gateway`, `market-data`, `strategy`, `trading`, `portfolio`, `notification`, `frontend` running |
| Observability stack up | `docker compose -f infra/observability/docker-compose.observability.yml up -d` | `prometheus`, `loki`, `promtail`, `grafana`, `node-exporter` running |
| Prometheus has targets | <http://localhost:9090/targets> | `market-data`, `strategy`, `trading`, `portfolio`, `notification` each `UP`; `gateway` scrapes `/healthz` |
| Alert rules | `promtool check rules infra/observability/prometheus/alerts.yml`; <http://localhost:9090/api/v1/rules> | `SUCCESS: 5 rules found`, and they **are loaded and evaluated** — `rule_files` points at `/etc/prometheus/alerts.yml`. `ServiceDown` will fire during the drill and is visible in `ALERTS{alertstate="firing"}`, so you may optionally show it. `alerting:` is still commented out and no Alertmanager exists, so no Telegram message is sent — do not promise one |
| Promtail is shipping | `docker logs promtail --tail 30` | a `tail routine` started line per container, no `final error sending batch` |
| Grafana reachable | <http://localhost:3000> (admin / admin) | Dashboards in folder **ATB** |
| Logs arrive | Grafana → Explore → Loki → `{job="docker"}` | Recent lines with `service`, `level`, `request_id` |

**Open these three dashboards before you start** (Grafana → Dashboards → ATB):

1. **Service Overview** — the "Targets currently down" table and the 5xx panel (this is where the failure first
   becomes visible).
2. **Trading Bot** — the `Orders by side and status` panel (this is where Trading's reaction becomes visible).
3. **Logs** — the `All logs (filtered)` and `Request trace ($request_id)` panels (this is where the trace
   happens).

Keep a second Grafana tab open on **Explore → Loki**. You will switch to it in §4.

> The root `docker-compose.yml` is owned by another lane. Until it exists, run whatever compose file defines the
> service names `prometheus.yml` assumes (`market-data`, `strategy`, `trading`, `portfolio`, `notification`,
> `gateway`). If a target shows `DOWN` because the service is absent, say so — that is a stack fact, not a
> demo failure.

---

## 2. Baseline first (30 seconds, do not skip)

Before breaking anything, show the healthy state so recovery has something to be measured against.

| Where | PromQL / LogQL | Healthy reading |
|---|---|---|
| Prometheus or Service Overview | `sum(up{job=~"market-data\|strategy\|trading\|portfolio\|notification"})` | `5` |
| Service Overview | `sum(rate(http_requests_total{status=~"5.."}[5m])) / clamp_min(sum(rate(http_requests_total[5m])), 1e-9)` | near `0` |
| Service Overview | `up{job="market-data"}` | `1` |
| Trading Bot | `atb_portfolio_equity_usd` | the seeded 10,000 (or current equity), flat |
| Explore (Loki) | `{service="portfolio"}` | JSON lines with `"level":"INFO"` and a `request_id` |

Note the equity value on the Trading Bot dashboard. You will compare it after recovery.

---

## 3. Reproduce the failure

```bash
docker compose stop market-data
```

Say what you are doing and why: *"I am removing one dependency, the price source. Nothing else changes."*

Watch, in order:

| Time | Watch | Query | What it shows |
|---|---|---|---|
| T+10 s | Prometheus → Targets | `up{job="market-data"}` | `0` |
| T+1 m | Service Overview → "Targets currently down"; Prometheus → Alerts | `up == 0`; `ALERTS{alertstate="firing"}` | the `market-data` row appears and stays, and `ServiceDown` begins firing once its 1 m `for:` elapses — visible in Prometheus `/alerts` and via `ALERTS{alertstate="firing"}`. No Telegram message arrives, because delivery (`alerting:` → Alertmanager) is not configured |
| T+~1 m | Service Overview → 5xx | `sum by (service) (rate(http_requests_total{service="strategy", status=~"5.."}[5m]))` | climbs once Strategy is asked to evaluate |
| T+2 m | Trading Bot → Orders | `sum by (side, status) (increase(atb_orders_total[$__rate_interval]))` | `REJECTED` appears next to `FILLED` |

Trigger the failing request deliberately rather than waiting for the scheduler:

```bash
# Strategy: fetch candles from a dead Market Data -> 503
curl -sS -i -X POST http://localhost:8080/api/strategy/strategies/<strategy_id>/run

# Trading: place an order -> 201 with status REJECTED (not an HTTP error)
curl -sS -i -X POST http://localhost:8080/api/trading/orders \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"BTC/USDT","side":"BUY","quantity":"0.01","signal_id":"demo-1"}'

# Portfolio: still healthy, but degraded
curl -sS http://localhost:8080/api/portfolio/performance
```

The two responses tell the whole fault-isolation story in one line each:

- Trading answers **201 Created** with `"status":"REJECTED"`, `"reject_reason":"DEPENDENCY_UNAVAILABLE"` and a
  `reject_detail` naming `GET /prices/BTCUSDT`. A rejected paper order is a business outcome, not a server
  error — that is why it does not show up as a 5xx.
- Portfolio answers **200** with `"mark_price_source":"fallback"` — the mark is the last cached price, or the entry price if nothing was cached. The book stays readable and never lies about where the price came from.

---

## 4. Find the failing request in the logs

### 4a. Start from the service that returns a 5xx

In Grafana → Explore → datasource **Loki**, run exactly:

```logql
{service="trading"} |= "ERROR"
```

> **Honest caveat, say it out loud if asked.** The Trading service currently logs plain text
> (`logging.basicConfig(..., "%(asctime)s %(levelname)s %(name)s %(message)s")`, `app/main.py`), and a
> dependency failure is logged at INFO. So this query will usually be **empty for a rejected order** — and an
> empty result is itself the finding: Trading did not crash, it refused. Use 4b or 4c instead. Making Trading
> emit JSON with `request_id` is a listed follow-up.

Use the same query against the services that do 5xx on a dependency failure:

```logql
{service="strategy"} |= "ERROR"
{service="portfolio"} |= "mark price unavailable"
```

The Portfolio warning is the clearest single line in the whole demo: it is logged with `request_id`, `symbol`
and `error`, so it names both the symptom and the dependency.

### 4b. Get a `request_id` from the gateway

Every request that passes the gateway carries one, because of the `map $http_x_request_id $req_id` block in
`infra/gateway/gateway.conf`. The gateway's JSON access log includes it:

```logql
{service="gateway"} |= "503"
```

Pick a line, copy the `request_id` value. (The gateway has no `level` field, so Promtail derives it from
`status`: 5xx → `ERROR`, 4xx → `WARN`, else `INFO` — which is why `{service="gateway", level="ERROR"}` also
works.)

If you prefer to start from the failure itself, grab the `order_id` that Trading logged:

```logql
{service="trading"} |= "REJECTED"
```

### 4c. Pivot: one id, every service

With the id in hand:

```logql
{job="docker"} |= "<request_id>"
```

`job="docker"` is set unconditionally by Promtail, and `service` is the compose service name, so this query
crosses every container at once. In Grafana you can also click the id: the Loki datasource declares a
`derivedFields` matcher on `"request_id"` that opens the same query.

What a good trace looks like, newest last:

| Service | Line | What it proves |
|---|---|---|
| `gateway` | `POST /api/trading/orders -> 201 (…)` with `upstream:"trading"` | the request entered here and was routed |
| `trading` | `order <id> BUY … BTC/USDT -> REJECTED DEPENDENCY_UNAVAILABLE` | the decision and its reason |
| `portfolio` | `request … path=/performance status=200` | the accounting book answered normally |
| `portfolio` | `mark price unavailable; using a fallback price` + `symbol` + `error` | the dependency is named, and degradation was deliberate |
| `market-data` | **nothing after T+0** | the silent service is the failing one |

That last row is the punchline: **absence is evidence.** The service with no log lines is the root cause.

---

## 5. State the conclusion

> "Market Data is down. Strategy can no longer read candles and correctly returns 503. Trading correctly
> refuses the order instead of filling it against a stale price. Portfolio deliberately keeps serving a
> number and marks it `fallback`, so the dashboard never shows a silently wrong equity. Only one component
> failed; three others degraded on purpose."

Then show the counter-evidence: `up{job="strategy"}`, `up{job="trading"}`, `up{job="portfolio"}` are all `1`.
Nothing else is broken.

---

## 6. Recover

```bash
docker compose start market-data
```

### "Healthy again" checklist

| Check | Query / place | Expected |
|---|---|---|
| Target back | `up{job="market-data"}` | `1` within one scrape interval (15 s) |
| Failure row gone | Service Overview → "Targets currently down" | `market-data` disappears |
| 5xx falling | `sum by (service) (rate(http_requests_total{status=~"5.."}[5m]))` | decays toward 0 within 5 m |
| Marks live again | `curl -sS http://localhost:8080/api/portfolio/performance` | `"mark_price_source":"market_data"` |
| Orders fill | Trading Bot → Orders; re-run the `curl` from §3 | `"status":"FILLED"` |
| Equity is live | Trading Bot → `atb_portfolio_equity_usd` | moves off the seeded value |
| Failure row cleared | Service Overview → "Targets currently down" | `market-data` gone, no `up == 0` rows |

Prometheus scrapes every 15 s, so allow up to one interval before the panel turns green.

---

## 7. Timeline template (narrate from this)

Fill the right-hand column live. Keep it to one line per beat.

| T | Event | Evidence (query / panel) | Observed at |
|---|---|---|---|
| T+0 | Market Data stopped | `docker compose stop market-data` | |
| T+0:15 | Scrape fails | `up{job="market-data"} == 0` | |
| T+1:00 | Scrape failure confirmed on a dashboard | `up{job="market-data"} == 0` | |
| T+1:30 | Strategy returns 503 | `{service="strategy"} \|= "ERROR"` | |
| T+2:00 | Trading rejects the order | `atb_orders_total{status="REJECTED"}` | |
| T+2:30 | Portfolio degrades, flags it | `mark_price_source=fallback` | |
| T+3:00 | Trace joined across services | `{job="docker"} \|= "<request_id>"` | |
| T+3:30 | Root cause named | Market Data has no lines after T+0 | |
| T+4:00 | Recovery starts | `docker compose start market-data` | |
| T+4:20 | Target up | `up{job="market-data"} == 1` | |
| T+5:00 | Healthy again | 5xx → 0, marks live, orders fill | |

---

## 8. Troubleshooting

### Loki shows nothing at all

1. Is Promtail running and reaching Loki?
   ```bash
   docker ps --filter name=promtail
   docker logs promtail --tail 50
   ```
   Healthy startup logs a `tail routine: started` line per container and, once lines flow, batch-send messages.
   `final error sending batch` means Loki rejected a push.
2. Is Loki up?
   ```bash
   curl -sS http://localhost:3100/ready        # expect: ready
   curl -sS http://localhost:3100/loki/api/v1/labels
   ```
3. Is the Docker socket mounted? Promtail discovers containers through it:
   `docker inspect promtail --format '{{json .Mounts}}'` must include
   `/var/run/docker.sock` → `/var/run/docker.sock` (the compose file mounts it `:ro`). Without it, Promtail
   starts cleanly and ships zero lines — the trap is that it *looks* fine.
4. Is the label wrong? `service` comes from `com.docker.compose.service`; a container started with
   `docker run` (no compose label) falls back to its name with the `/` and `-<n>` suffix stripped. Verify a
   label exists before blaming the pipeline:
   ```logql
   {job="docker"}                          # any line at all
   {job="docker"} | json | line_format "{{.service}} {{.message}}"
   ```
5. Container logging driver: Promtail reads the Docker `json-file` logs. If a service was started with a
   different driver (or `--log-driver none`), there is nothing to read.

### The `request_id` is missing from a line

1. Check the gateway's mapping block in `infra/gateway/gateway.conf`:
   ```nginx
   map $http_x_request_id $req_id {
       default $http_x_request_id;
       ""      $request_id;
   }
   ```
   and that `proxy_set_header X-Request-ID $req_id;` is inside the `location` that serves `/api/...`. If the
   mapping is commented out or the header line dropped, every downstream service mints its own id and the
   chain breaks silently.
2. Confirm the header survives the hop:
   ```bash
   curl -sS -i http://localhost:8080/api/portfolio/health | grep -i x-request-id
   ```
   No header echoed back → the gateway is not setting it. Each service's middleware echoes the id it used, so
   a per-service echo with a *different* value proves the gateway header was lost, not generated.
3. Confirm Promtail extracted it: the id is **structured metadata**, not a label. It will not appear in
   Grafana's label dropdown. Query it with a line filter (`{job="docker"} |= "<id>"`), or use the derived
   field link. `| request_id="<id>"` works in Explore because structured metadata is filterable.
4. If only the Trading lines lack it, that is expected today (plain-text logging, see §4a).

### A level filter hides a service's lines

The `level` label is not normalised across services: `strategy`, `portfolio` and `notification` emit the Python
level unchanged (`INFO`, `WARNING`, `ERROR`), the gateway template derives uppercase (`ERROR`/`WARN`/`INFO`),
and `market-data` lowercases it (`info`, `error`). So `level="ERROR"` silently drops `market-data`'s errors.
Use a case-insensitive regex (`level=~"(?i)error"`) or no level filter when you are chasing a missing line.

### The 5xx panel stays flat even though requests are failing

Check that Strategy is actually being exercised: `POST /api/strategy/strategies/{id}/run`. Also confirm the
request counter exists for that service — `http_requests_total` is emitted by
`prometheus-fastapi-instrumentator` on `market-data`, `strategy`, `portfolio` and `notification`; Trading
exposes business counters only (`atb_orders_total`), so use `atb_orders_total{status="REJECTED"}` for it.

### A target is `DOWN` before you start

That is a stack problem, not a demo problem. `up == 0` on a service that was never started means the compose
file does not define the service name `prometheus.yml` expects. Fix the stack, then reset the baseline in §2.

### Grafana panels are empty right after startup

Prometheus needs one scrape (15 s); Grafana provisioning polls every 30 s. Reload the dashboard before
investigating anything else.

---

## 9. After the demo

Write the postmortem while it is fresh: copy `docs/observability/postmortem-template.md`, keep the worked
example as the reference, and replace its timeline with the one you filled in §7.
