#!/usr/bin/env bash
# Lint-validate every config in infra/observability (README §10, checklist C6).
#
#   bash tests/validate-configs.sh
#
# Runs the strongest checks available locally and SKIPs (never silently
# passes) the ones that need tools which may not be installed:
#   * promtool     -> real Prometheus config + rule syntax (needs Docker or a
#                     promtool binary on PATH)
#   * promtail     -> real Promtail pipeline syntax (needs Docker)
#   * loki         -> real Loki config validation (needs Docker)
# Python YAML/JSON parsing always runs and is authoritative for "is it valid
# YAML/JSON at all".
#
# Exit code: 0 = everything that could run passed, 1 = at least one failure.

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

PROM_IMAGE="${PROM_IMAGE:-prom/prometheus:v3.1.0}"
PROMTAIL_IMAGE="${PROMTAIL_IMAGE:-grafana/promtail:3.3.2}"
LOKI_IMAGE="${LOKI_IMAGE:-grafana/loki:3.3.2}"

failures=0
skips=0

pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; failures=$((failures + 1)); }
skip() { printf 'SKIP  %s\n' "$1"; skips=$((skips + 1)); }

has_docker() { command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; }

run_docker() { # run an image entrypoint with cwd mounted read-only at /w
    docker run --rm --entrypoint "$1" -v "$PWD:/w:ro" -w /w "$2" "${@:3}" 2>&1
}

# prometheus.yml references rule files by their in-container absolute path
# (/etc/prometheus/alerts.yml). promtool run from the repo root cannot see
# that path, so stage a copy with the path rewritten to the local alerts.yml.
# Without this the check fails with a misleading "does not point to an
# existing file" even though the compose stack loads the rules correctly.
stage_prom_config() {
    # $1 = path prefix for alerts.yml as seen by promtool (defaults to the
    # staged host directory; pass /stage when promtool runs in a container).
    local stage prefix
    prefix=${1:-}
    stage=$(mktemp -d)
    cp prometheus/alerts.yml "$stage/alerts.yml"
    sed "s#/etc/prometheus/alerts.yml#${prefix:-$stage}/alerts.yml#g" \
        prometheus/prometheus.yml > "$stage/prometheus.yml"
    # promtool runs as an unprivileged user inside the container, and mktemp
    # creates the dir as 0700, so make the staged copy readable.
    chmod 0755 "$stage"
    chmod 0644 "$stage/prometheus.yml" "$stage/alerts.yml"
    printf '%s' "$stage"
}

echo "== YAML syntax (Python yaml.safe_load) =="
if python3 -c "import yaml" >/dev/null 2>&1; then
    yaml_files=()
    while IFS= read -r f; do yaml_files+=("$f"); done < <(find . -name '*.yml' -o -name '*.yaml' | sort)
    yaml_out=$(python3 - "${yaml_files[@]}" <<'PY' 2>&1
import sys
import yaml

bad = 0
for path in sys.argv[1:]:
    try:
        with open(path) as fh:
            yaml.safe_load(fh)
        print(f"ok    {path}")
    except Exception as exc:  # noqa: BLE001 - report every parse failure
        print(f"error {path}: {exc}")
        bad += 1
sys.exit(1 if bad else 0)
PY
)
    printf '%s\n' "$yaml_out"
    if [[ ${PIPESTATUS[0]:-0} -ne 0 ]] || grep -q '^error ' <<<"$yaml_out"; then
        fail "one or more YAML files do not parse"
    else
        pass "${#yaml_files[@]} YAML file(s) parse"
    fi
else
    skip "python3 + PyYAML not available"
fi

echo
echo "== Dashboard JSON (json.load) =="
if command -v python3 >/dev/null 2>&1; then
    json_out=$(python3 - <<'PY' 2>&1
import glob
import json
import sys

bad = 0
files = sorted(glob.glob("grafana/dashboards/*.json"))
if not files:
    print("error no dashboards found under grafana/dashboards/")
    sys.exit(1)
for path in files:
    try:
        with open(path) as fh:
            dash = json.load(fh)
        missing = [k for k in ("uid", "title", "schemaVersion", "panels") if k not in dash]
        if missing:
            print(f"error {path}: missing keys {missing}")
            bad += 1
        elif "__inputs" in dash:
            print(f"error {path}: contains __inputs (breaks provisioning)")
            bad += 1
        else:
            print(f"ok    {path}  uid={dash['uid']}  "
                  f"{len(dash['panels'])} panel(s)  schema={dash['schemaVersion']}")
    except Exception as exc:  # noqa: BLE001 - report every parse failure
        print(f"error {path}: {exc}")
        bad += 1
sys.exit(1 if bad else 0)
PY
)
    printf '%s\n' "$json_out"
    if grep -q '^error ' <<<"$json_out"; then
        fail "one or more dashboard JSON files are invalid"
    else
        pass "all dashboard JSON files parse and look provisionable"
    fi
else
    skip "python3 not available"
fi

echo
echo "== Prometheus config (promtool check config) =="
if command -v promtool >/dev/null 2>&1; then
    prom_stage=$(stage_prom_config)
    trap 'rm -rf "$prom_stage"' EXIT
    if out=$(promtool check config "$prom_stage/prometheus.yml" 2>&1); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "promtool check config prometheus/prometheus.yml"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "promtool check config prometheus/prometheus.yml"
    fi
elif has_docker; then
    prom_stage=$(stage_prom_config /stage)
    trap 'rm -rf "$prom_stage"' EXIT
    if out=$(docker run --rm --entrypoint promtool -v "$prom_stage:/stage:ro" "$PROM_IMAGE" \
            check config /stage/prometheus.yml 2>&1); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "promtool check config prometheus/prometheus.yml (docker)"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "promtool check config prometheus/prometheus.yml (docker)"
    fi
else
    skip "promtool not on PATH and Docker daemon not reachable"
fi

echo
echo "== Prometheus rules (promtool check rules) =="
if command -v promtool >/dev/null 2>&1; then
    if out=$(promtool check rules prometheus/alerts.yml 2>&1); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "promtool check rules prometheus/alerts.yml"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "promtool check rules prometheus/alerts.yml"
    fi
elif has_docker; then
    if out=$(run_docker promtool "$PROM_IMAGE" check rules prometheus/alerts.yml); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "promtool check rules prometheus/alerts.yml (docker)"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "promtool check rules prometheus/alerts.yml (docker)"
    fi
else
    skip "promtool not on PATH and Docker daemon not reachable"
fi

echo
echo "== Promtail pipeline (promtail -check-syntax) =="
if command -v promtail >/dev/null 2>&1; then
    if out=$(promtail -check-syntax -config.file=promtail/promtail-config.yml 2>&1); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "promtail -check-syntax promtail/promtail-config.yml"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "promtail -check-syntax promtail/promtail-config.yml"
    fi
elif has_docker; then
    if out=$(run_docker /usr/bin/promtail "$PROMTAIL_IMAGE" \
            -check-syntax -config.file=promtail/promtail-config.yml); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "promtail -check-syntax promtail/promtail-config.yml (docker)"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "promtail -check-syntax promtail/promtail-config.yml (docker)"
    fi
else
    skip "promtail not on PATH and Docker daemon not reachable"
fi

echo
echo "== Loki config (loki -verify-config) =="
if command -v loki >/dev/null 2>&1; then
    if out=$(loki -config.file=loki/loki-config.yml -verify-config 2>&1); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "loki -verify-config loki/loki-config.yml"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "loki -verify-config loki/loki-config.yml"
    fi
elif has_docker; then
    if out=$(run_docker /usr/bin/loki "$LOKI_IMAGE" \
            -config.file=loki/loki-config.yml -verify-config); then
        printf '%s\n' "$out" | sed 's/^/      /'
        pass "loki -verify-config loki/loki-config.yml (docker)"
    else
        printf '%s\n' "$out" | sed 's/^/      /'
        fail "loki -verify-config loki/loki-config.yml (docker)"
    fi
else
    skip "loki not on PATH and Docker daemon not reachable"
fi

echo
echo "== Grafana provisioning keys =="
for key in "uid: prometheus" "uid: loki" "editable: false" \
           "disableDeletion: true" "updateIntervalSeconds: 30" \
           "foldersFromFilesStructure: false"; do
    if grep -rqs -- "$key" grafana/provisioning; then
        pass "grafana/provisioning contains '$key'"
    else
        fail "grafana/provisioning is missing '$key'"
    fi
done

echo
if [[ $failures -gt 0 ]]; then
    printf 'RESULT: %d failure(s), %d skip(s)\n' "$failures" "$skips"
    exit 1
fi
printf 'RESULT: all checks passed (%d skip(s))\n' "$skips"
exit 0
