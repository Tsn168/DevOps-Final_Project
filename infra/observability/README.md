# Observability stack — Prometheus, Loki, Promtail, Grafana

Everything needed to satisfy README §10 (centralized logging §10.1, metrics §10.2, dashboards §10.3).

Two independent pipelines share one Grafana:

```
  APPLICATION SERVICES        PIPELINE              STORE         UI
  ────────────────────        ────────              ─────         ──

  market-data  ─┐
  strategy     ─┤  stdout, JSON or plain text
  trading      ─┤  one line per event
  portfolio    ─┼──────────────►  promtail  ──────►  loki   ──┐
  notification ─┤                (docker.sd)                    │
  gateway      ─┘                                               ├──► grafana
                                                                │     :3000
  market-data  ─┐                                               │
  strategy     ─┤  GET /metrics                                 │
  trading      ─┤  every 15 s                                   │
  portfolio    ─┼──────────────►  prometheus  ───────────────► │
  notification ─┤                                               │
  gateway      ─┤  (scrapes /healthz)                           │
  node-exporter┤                                               │
  cadvisor     ─┘                                               │
```

* **Logs:** service writes to container stdout → Promtail tails it via the Docker socket →
  Promtail labels and parses the line → pushes to Loki → Grafana Explore / Logs dashboard.
* **Metrics:** Prometheus scrapes `/metrics` on each service on the compose network → Grafana
  query panels.

This directory is self-contained. `docker-compose.observability.yml` runs it standalone today,
before the root compose exists.

---

## 1. Assumed compose hostnames

Every config file addresses the other containers **by compose service name** on the default
compose network. These names are a hard contract — `prometheus.yml` and `datasources.yml` will not
resolve anything else:

| Hostname | Port used | Who uses it |
|---|---|---|
| `market-data` | `8000` | Prometheus `market-data` job |
| `strategy` | `8000` | Prometheus `strategy` job |
| `trading` | `8000` | Prometheus `trading` job, `{service="trading"}` log queries |
| `portfolio` | `8000` | Prometheus `portfolio` job, `atb_portfolio_equity_usd` |
| `notification` | `8000` | Prometheus `notification` job |
| `gateway` | `8080` | Prometheus `gateway` job, scrapes `/healthz` (no `/metrics` on the Nginx gateway) |
| `prometheus` | `9090` | Grafana datasource, self-scrape |
| `loki` | `3100` | Promtail push target, Grafana datasource |
| `promtail` | — | no inbound traffic |
| `grafana` | `3000` | browser |
| `node-exporter` | `9100` | Prometheus host metrics |
| `cadvisor` | `8080` | Prometheus container metrics (not in the standalone compose — see §3) |
| `rabbitmq` | `15692` | Prometheus queue-depth job (**commented out** until the prometheus plugin is enabled) |

> **WARNING — the root `docker-compose.yml` does not exist yet.** These hostnames are an
> assumption, not a verified fact. If a target shows `DOWN` in <http://localhost:9090/targets>,
> first check that a container with exactly that compose service name is on the same Docker
> network. A missing service is a stack fact, not an observability bug. See §7 to wire this stack
> into the eventual root compose.

`job` and `service` are kept identical on purpose: `{service="trading"}` (Loki) and
`up{job="trading"}` (Prometheus) refer to the same container.

---

## 2. Environment variables

### Prometheus — `prometheus/prometheus.yml`

Reads **no environment variables**. All targets are literal and `external_labels.env` is hard-coded
to `local`. To change the environment label you must edit the file.

`prometheus/alerts.yml` is **loaded and evaluated** — `prometheus.yml` sets `rule_files` to
`/etc/prometheus/alerts.yml` and `docker-compose.observability.yml` mounts it, so all 5 rules appear in
<http://localhost:9090/api/v1/rules> (4 groups) and fire in `ALERTS{alertstate="firing"}` when their
expression holds. What is **not** configured is delivery: the `alerting:` block is still commented out and
there is no `alertmanager` container, so a firing alert is visible in Prometheus and Grafana but is not
sent to Telegram. See §9.

### Loki — `loki/loki-config.yml`

Reads **no environment variables**. Paths, retention (`168h`) and rate limits are literals.

### Promtail — `promtail/promtail-config.yml`

Reads **no environment variables**. The push URL is the literal `http://loki:3100/loki/api/v1/push`;
the Docker socket path is the literal `unix:///var/run/docker.sock`.

### Grafana datasources — `grafana/provisioning/datasources/datasources.yml`

| Variable | Default | Notes |
|---|---|---|
| `PROMETHEUS_URL` | none — **must be set** | Provisioned as `${PROMETHEUS_URL}`. Grafana expands only the bare `${VAR}` form and has **no** `${VAR:-default}` syntax (a default expression is provisioned as an empty string — noted against grafana/grafana-oss:11.3.0 in the file). `docker-compose.observability.yml` sets it to `http://prometheus:9090`. |
| `LOKI_URL` | none — **must be set** | Same rule. Compose sets `http://loki:3100`. |

If you start Grafana without compose, export both variables first, or every panel errors on an
empty datasource URL.

### Grafana container — `docker-compose.observability.yml`

| Variable | Value | Purpose |
|---|---|---|
| `PROMETHEUS_URL` | `http://prometheus:9090` | fills the datasource |
| `LOKI_URL` | `http://loki:3100` | fills the datasource |
| `GF_SECURITY_ADMIN_USER` | `admin` | bootstrap admin |
| `GF_SECURITY_ADMIN_PASSWORD` | `admin` | change for anything non-local |
| `GF_USERS_ALLOW_SIGN_UP` | `"false"` | no self-service accounts |
| `GF_AUTH_ANONYMOUS_ENABLED` | `"true"` | viewer access without login (demo convenience) |
| `GF_AUTH_ANONYMOUS_ORG_ROLE` | `Viewer` | read-only |
| `GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH` | `/var/lib/grafana/dashboards/service-overview.json` | landing dashboard |

### Validator — `tests/validate-configs.sh`

| Variable | Default | Purpose |
|---|---|---|
| `PROM_IMAGE` | `prom/prometheus:v3.1.0` | image used when `promtool` is not on PATH |
| `PROMTAIL_IMAGE` | `grafana/promtail:3.3.2` | idem |
| `LOKI_IMAGE` | `grafana/loki:3.3.2` | idem |

---

## 3. Run it standalone today

```bash
cd infra/observability
docker compose -f docker-compose.observability.yml up -d
docker compose -f docker-compose.observability.yml ps
```

Open:

| UI | URL | Credentials |
|---|---|---|
| Grafana | <http://localhost:3000> | `admin` / `admin` |
| Prometheus | <http://localhost:9090> | none |
| Loki (API) | <http://localhost:3100/ready> | none |

All published ports are bound to `127.0.0.1` only — nothing is exposed off-host.

What actually comes up: `prometheus`, `loki`, `promtail`, `grafana`, `node-exporter`.
**`cadvisor` is deliberately omitted** from the standalone file (it needs privileged host mounts).
The `cadvisor` scrape job in `prometheus.yml` will therefore show `DOWN` until you add it; that is
expected. The five application targets will also be `DOWN` — they are not part of this compose.

Tear down:

```bash
docker compose -f docker-compose.observability.yml down          # keep volumes
docker compose -f docker-compose.observability.yml down -v       # drop stored data
```

> Loki's image runs as uid/gid `10001`. If you bind-mount a **host** directory onto `/loki`
> instead of using the named volume, that directory must be writable by `10001`, otherwise Loki
> exits at startup.

Validate every config without starting anything:

```bash
bash tests/validate-configs.sh
docker compose -f docker-compose.observability.yml config >/dev/null && echo compose-valid
```

The validator always runs Python YAML/JSON parsing. If `promtool`, `promtail`, `loki` or the Docker
daemon are unavailable it prints `SKIP` for that check — it never silently passes.

---

## 4. Dashboard inventory

Provisioned from `grafana/dashboards/` into the Grafana folder **ATB**. Datasource UIDs are
hard-coded (`prometheus`, `loki`); there are **no `__inputs` placeholders** — renaming a datasource
uid breaks every panel.

| # | Dashboard | UID | Shows |
|---|---|---|---|
| 1 | **Service Overview** | `atb-service-overview` | Availability `up` per service (market-data, strategy, trading, portfolio, notification, gateway, prometheus), request rate and 5xx error rate from `http_requests_total`, p95 latency from `http_request_duration_seconds`, and a **Targets currently down** table (`up == 0`). This is where a Market Data outage first becomes visible. |
| 2 | **Infrastructure** | `atb-infrastructure` | USE metrics: node CPU/memory/load/filesystem from node-exporter, and per-container CPU, working-set memory and network receive from cadvisor. Filterable by `$container` / `$instance`. |
| 3 | **Trading Bot** | `atb-trading-bot` | Business metrics: live `atb_portfolio_equity_usd` (stat + equity curve), `atb_signals_total`, `atb_orders_total{side,status}`, `atb_exchange_fetch_errors_total`, exchange-fetch p95 duration, `atb_notifications_sent_total`. Filterable by `$signal` / `$side` / `$status`. |
| 4 | **Logs** | `atb-logs` | Loki: log volume and errors per service (`count_over_time`), an **All logs (filtered)** stream over `{job="docker", service=~"$service", level=~"$level"} \|~ "$search"`, and a **Request trace** panel running `{job="docker"} \|= "$request_id"`. Textbox variables: `request_id`, `search`. |
| 5 | **CI/CD & DORA** | `atb-cicd-dora` | Jenkins/DORA: deployment frequency, lead time (proxy), change-failure rate, time-to-restore (proxy), build success/failure, build-duration p50/p95 and the Jenkins health score. Requires a Jenkins target — the `jenkins` scrape job in `prometheus.yml` is commented out until `infra/jenkins/` exposes it, so these panels are empty today. |

---

## 5. How the log pipeline parses each service's output

`promtail-config.yml` handles three line shapes on one pipeline:

| Shape | Example | Handling |
|---|---|---|
| **FastAPI JSON** | `{"timestamp":"2026-12-07T12:00:00.123+00:00","level":"INFO","message":"request","request_id":"…","status":200,…}` | `json` stage extracts `timestamp`/`level`/`message`/`request_id`/… |
| **Gateway JSON** | `{"time":"2026-12-07T12:00:01+00:00","service":"gateway","uri":"/balance","status":502,"request_time":0.01}` | `json` stage extracts `time`/`uri`/`status`; a `template` derives `level` from the status (5xx→`ERROR`, 4xx→`WARN`, else `INFO`) and builds a `message` |
| **Trading plain text** | `2026-12-07 17:19:00,123 ERROR app.clients Failed to reach market data` | `json` stage fails safely; a `regex` stage parses `asctime`, `level`, `logger`, `message` |

Then: `level` is added as a stream label (low cardinality: `INFO`/`WARN`/`ERROR`/…); `request_id`,
`logger`, `method`, `path`, `uri`, `status`, `duration_ms`, `request_time`, `remote_addr`, `upstream`
go to **structured metadata** (queryable with `| request_id="…"`, without creating one stream per
request); and the app's own `timestamp` is used as the log timestamp so ordering in Grafana is true
event order, not ingest order.

The `template` stages re-render an existing value when it is present (`{{ if .level }}{{ .level }}
{{ else }}…{{ end }}`). A `{{ if not .level }}…{{ end }}` form renders an **empty string** for lines
that already have the field and then overwrites the good value — that silently wiped app timestamps
and the `level` label, which was verified and fixed against Loki 3.3.2.

---

## 6. Error investigation procedure (README §10.1)

Quoted verbatim from the root `README.md` §10.1:

> **Error investigation demo (required):**
>
> 1. Stop the Market Data Service (`docker compose stop market-data`), or set a bad exchange URL.
> 2. The Strategy/Trading services start failing. Grafana shows the error rate spike.
> 3. In Loki: `{service="trading"} |= "ERROR"` → copy the `request_id` → `{job="docker"} |= "<request_id>"` shows the failing call chain → root cause: Market Data unreachable.
> 4. Restart the service, watch recovery on the dashboard, and write a short **blameless postmortem** (Week 7) in `docs/`.

In practice:

1. **Stop Market Data** — `docker compose stop market-data`. Leave everything else running.
2. **Watch the error rate** — Grafana → **Service Overview**. `up{job="market-data"}` drops to 0 and
   appears in *Targets currently down*; Trading's 5xx rate rises in *5xx error rate by service*.
3. **Trace one request in Loki** — Grafana → Explore → Loki:
   * `{service="trading"} |= "ERROR"` → open a line, copy its `request_id`;
   * `{job="docker"} |= "<request_id>"` → the whole call chain across services, ending at the
     Market Data call that failed. Root cause: Market Data unreachable.
   * The **Logs** dashboard does the same with the `request_id` textbox.
4. **Recover and write it up** — `docker compose start market-data`, confirm `up` returns to 1 and
   the error rate falls, then write the blameless postmortem in `docs/`.

Detailed operator script: `docs/observability/error-investigation-runbook.md`.
Postmortem template + worked example: `docs/observability/postmortem-template.md`.

The alert rules **are loaded and evaluated** (§9), so you may optionally show `ServiceDown` firing in
Prometheus `/alerts` or `ALERTS{alertstate="firing"}` in Grafana. Do not promise a Telegram message: the
`alerting:` block is commented out and no Alertmanager exists, so the delivery path is absent.

---

## 7. Wiring into the root compose (for Inike)

The root `docker-compose.yml` does not exist yet. When you create it, paste this `services:` block
**unchanged**. Mount paths are relative to the root file, so they start with `infra/observability/`.
Named volumes are declared separately below the snippet.

```yaml
services:
  # ---------------------------------------------------------------------
  # Observability — paste into the root docker-compose.yml (from Inike).
  # Paths are relative to the ROOT file (repo root), hence infra/observability/.
  # ---------------------------------------------------------------------
  prometheus:
    image: prom/prometheus:v3.1.0
    container_name: prometheus
    command:
      - --config.file=/etc/prometheus/prometheus.yml
      - --storage.tsdb.path=/prometheus
      - --storage.tsdb.retention.time=15d
      - --web.enable-lifecycle
    volumes:
      - ./infra/observability/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - ./infra/observability/prometheus/alerts.yml:/etc/prometheus/alerts.yml:ro
      - prometheus-data:/prometheus
    ports:
      - "127.0.0.1:9090:9090"
    depends_on:
      - market-data
      - strategy
      - trading
      - portfolio
      - notification
      - gateway
      - node-exporter
      - cadvisor
    restart: unless-stopped

  loki:
    image: grafana/loki:3.3.2
    container_name: loki
    command: -config.file=/etc/loki/config.yml
    volumes:
      - ./infra/observability/loki/loki-config.yml:/etc/loki/config.yml:ro
      - loki-data:/loki
    ports:
      - "127.0.0.1:3100:3100"
    restart: unless-stopped

  promtail:
    image: grafana/promtail:3.3.2
    container_name: promtail
    command: -config.file=/etc/promtail/config.yml
    volumes:
      - ./infra/observability/promtail/promtail-config.yml:/etc/promtail/config.yml:ro
      # Docker service discovery: one target per container; the compose
      # service name comes from the com.docker.compose.service label.
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - promtail-positions:/tmp
    depends_on:
      - loki
    restart: unless-stopped

  grafana:
    image: grafana/grafana-oss:11.3.0
    container_name: grafana
    environment:
      # Grafana expands only bare ${VAR} — it has no ${VAR:-default} syntax,
      # so these must be supplied here, not in the provisioning file.
      PROMETHEUS_URL: http://prometheus:9090
      LOKI_URL: http://loki:3100
      GF_SECURITY_ADMIN_USER: admin
      GF_SECURITY_ADMIN_PASSWORD: admin
      GF_USERS_ALLOW_SIGN_UP: "false"
      GF_AUTH_ANONYMOUS_ENABLED: "true"
      GF_AUTH_ANONYMOUS_ORG_ROLE: Viewer
      GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH: /var/lib/grafana/dashboards/service-overview.json
    volumes:
      - ./infra/observability/grafana/provisioning:/etc/grafana/provisioning:ro
      - ./infra/observability/grafana/dashboards:/var/lib/grafana/dashboards:ro
      - grafana-data:/var/lib/grafana
    ports:
      - "127.0.0.1:3000:3000"
    depends_on:
      - prometheus
      - loki
    restart: unless-stopped

  node-exporter:
    image: prom/node-exporter:v1.8.2
    container_name: node-exporter
    command:
      - --path.procfs=/host/proc
      - --path.sysfs=/host/sys
      - --path.rootfs=/host/root
      - --collector.filesystem.mount-points-exclude=^/(sys|proc|dev|host|etc)($$|/)
    volumes:
      - /proc:/host/proc:ro
      - /sys:/host/sys:ro
      - /:/host/root:ro,rslave
    ports:
      - "127.0.0.1:9100:9100"
    restart: unless-stopped

  cadvisor:
    image: gcr.io/cadvisor/cadvisor:v0.49.1
    container_name: cadvisor
    privileged: true
    volumes:
      - /:/rootfs:ro
      - /var/run:/var/run:ro
      - /sys:/sys:ro
      - /var/lib/docker/:/var/lib/docker:ro
      - /dev/disk/:/dev/disk:ro
    devices:
      - /dev/kmsg
    ports:
      - "127.0.0.1:8081:8080"
    restart: unless-stopped
```

And in the root file's top-level `volumes:` section:

```yaml
volumes:
  prometheus-data:
  loki-data:
  promtail-positions:
  grafana-data:
```

Notes for the merge:

* **Port clash:** cAdvisor's container port is `8080`, the same as the gateway. It is published on
  host `8081` to avoid the collision; Prometheus scrapes `cadvisor:8080` inside the network, so the
  published port does not matter for metrics.
* Every application service in the root file **must** be named exactly as in §1, on the default
  network, for the scrape targets to resolve.
* `depends_on` lists the app services so Prometheus starts after them; it is not a health gate —
  a slow service simply shows `DOWN` for a few seconds.
* `promtail` needs `/var/run/docker.sock` readable. Do not set `read_only: true` on that container.

---

## 8. File map

| Path | Purpose |
|---|---|
| `docker-compose.observability.yml` | standalone observability stack (§3) |
| `prometheus/prometheus.yml` | scrape jobs for 5 services + gateway + prometheus + node-exporter + cadvisor |
| `prometheus/alerts.yml` | 5 alert rules (ServiceDown, HighErrorRate, HighLatencyP95, ExchangeFetchFailing, NoTradesInAnHour) — loaded and evaluated via `rule_files`; delivery through Alertmanager not configured |
| `loki/loki-config.yml` | single-binary Loki 3.x, filesystem storage, 7-day retention, structured metadata on |
| `promtail/promtail-config.yml` | Docker service discovery + JSON/text pipeline (§5) |
| `grafana/provisioning/datasources/datasources.yml` | Prometheus + Loki datasources, uids `prometheus`/`loki` |
| `grafana/provisioning/dashboards/dashboards.yml` | dashboard provider, folder `ATB`, 30 s refresh |
| `grafana/dashboards/*.json` | 5 dashboards (§4) |
| `tests/validate-configs.sh` | validates every YAML/JSON, plus real promtool/promtail/loki when available |

---

## 9. Known gaps

* **Alert rules are loaded, but delivery is not wired.** `rule_files` in `prometheus.yml` points at
  `alerts.yml` and the file is mounted, so the 5 rules are evaluated and appear in `/api/v1/rules` and
  `ALERTS`. The `alerting:` block is still commented out and there is no `alertmanager` service, so no
  alert reaches Telegram. Add Alertmanager, uncomment `alerting:`, and point it at a receiver.
* **No Alertmanager → Telegram.** README §10.3 lists this as a stretch goal; not implemented.
* **No `blackbox-exporter`.** The gateway exposes only `/healthz` and JSON access logs, so the
  `gateway` job yields `up` and `scrape_duration_seconds` but no HTTP request/latency metrics.
* **Jenkins and RabbitMQ scrape jobs are commented out** until those services exist.
* **Root `docker-compose.yml` missing.** The hostnames in §1 are assumptions until §7 is merged.

---

## 10. Conventions (log line + metric names)

Every service follows the same two contracts. A new service that follows them is picked up by
Grafana with no config change; one that does not is invisible.

### 10.1 The log line

Each service writes **one JSON object per line to stdout**. Required fields:

| Field | Example | Why it matters |
|---|---|---|
| `timestamp` | `"2026-12-07T12:00:00.123+00:00"` | Becomes the Loki entry's timestamp, so Grafana orders by event time, not ingest time. RFC 3339 with an offset. |
| `level` | `"info"` \| `"warn"` \| `"error"` | Promoted to a Loki **stream label**, so it must stay low-cardinality. Log it lowercase. |
| `service` | `"trading"` | Selector for `{service="trading"}` (root README §10.1). Use the compose service name. |
| `message` | `"upstream rejected the order"` | The human-readable line. |
| `request_id` | `"8f2c…"` | **The cross-service join key.** Every hop carries it in `X-Request-ID`; it is what lets `{job="docker"} \|= "<request_id>"` rebuild a whole call chain. |

Other structured fields (`symbol`, `status`, `duration_ms`, …) become Loki **structured metadata**,
not stream labels, so they stay queryable without creating one stream per request.

Two emitters deviate, and `promtail/promtail-config.yml` handles both:

- **The gateway** is nginx and writes `time` / `uri` / `status` / `request_time` instead. A
  `template` stage derives `level` from `status` (5xx→`error`, 4xx→`warn`, else `info`) and
  composes `message` from method + uri + status.
- **The trading service** logs plain text (`2026-12-07 17:19:00,123 ERROR app.clients …`). A
  `regex` stage parses `asctime`, `level`, `logger` and `message`.

### 10.2 The metric name

Business metrics carry the `atb_` prefix, because the namespace is shared with the library-supplied
`http_*` series and with node-exporter / cAdvisor.

- `_total` **only** for counters: `atb_signals_total`, `atb_orders_total`,
  `atb_exchange_fetch_errors_total`, `atb_notifications_sent_total`.
- `_seconds` for durations: `atb_exchange_fetch_duration_seconds`.
- A gauge already denominated needs no unit suffix: `atb_portfolio_equity_usd`.
- **No service name inside the metric name** — the scraped `job` label carries it, so
  `sum by (job) (atb_orders_total)` works across services.
- Labels stay low-cardinality and **never** hold a `request_id`, a symbol list, a timestamp or a
  free-text error. Those belong in logs.
- `http_requests_total` and `http_request_duration_seconds_*` come from
  `prometheus_fastapi_instrumentator` and are deliberately identical across services, so one panel
  can compare them with `sum by (job)`.

### 10.3 Adding a service

1. Log JSON to stdout with the five required fields above.
2. Expose `GET /health` and `GET /metrics` on the container port, with no path prefix.
3. If it emits business events, add an `atb_`-prefixed metric following §10.2.
4. Add a scrape job to `prometheus/prometheus.yml` and a row to the Service Overview dashboard.
