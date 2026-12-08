#!/usr/bin/env bash
# Jenkinsfile "Integration + E2E" (README §8.3 step 4, §9 "CI (ephemeral)").
# Starts the whole system from this build's images in an isolated Compose project,
# runs the API and browser tests against the gateway, then deletes it all.
#
#   infra/jenkins/scripts/integration.sh <project> <image-tag> <report dir>
#
# Images: ${DOCKERHUB_USER}/atb-<service>:<image-tag> must exist locally for every
# service (the Jenkinsfile tags images it did not rebuild from :latest first).
# Uses the same compose files as staging/production (infra/deploy/docker-compose.prod.yml),
# with throwaway passwords and no observability stack. The test containers join the
# project's network and call the gateway as http://gateway:8080; when this script itself
# runs in a container (Jenkins), that container joins the network too.
#
# Tests: gateway routing test, the Postman collection (newman) through the gateway,
# and every Playwright spec against the real dashboard (E2E_BASE_URL).
set -uo pipefail

[[ $# -eq 3 ]] || { sed -n '6p' "$0" >&2; exit 64; }
PROJECT=$1 TAG=$2 REPORTS=$3
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
SCRIPTS=$ROOT/infra/jenkins/scripts
NETWORK=${PROJECT}_backend
PLAYWRIGHT_IMAGE=${PLAYWRIGHT_IMAGE:-mcr.microsoft.com/playwright:v1.65.1-noble}
NODE_IMAGE=${NODE_IMAGE:-node:22.12.0-alpine3.20}
mkdir -p "$REPORTS"
REPORTS=$(cd "$REPORTS" && pwd)

secret() { tr -dc 'a-f0-9' < /dev/urandom | head -c 32; }
ENV_FILE=$(mktemp)
cat > "$ENV_FILE" <<EOF
DOCKERHUB_USER=${DOCKERHUB_USER:?set DOCKERHUB_USER}
APP_BIND=127.0.0.1
APP_PORT=0
RABBITMQ_MGMT_PORT=0
COMPOSE_PROFILES=
GRAFANA_ADMIN_PASSWORD=$(secret)
RABBITMQ_USER=atb
RABBITMQ_PASSWORD=$(secret)
MARKETDATA_DB_USER=marketdata
MARKETDATA_DB_PASSWORD=$(secret)
STRATEGY_DB_USER=strategy
STRATEGY_DB_PASSWORD=$(secret)
TRADING_DB_USER=trading
TRADING_DB_PASSWORD=$(secret)
PORTFOLIO_DB_USER=portfolio
PORTFOLIO_DB_PASSWORD=$(secret)
NOTIFICATION_DB_USER=notification
NOTIFICATION_DB_PASSWORD=$(secret)
EOF

compose() {
    IMAGE_TAG=$TAG docker compose -p "$PROJECT" --project-directory "$ROOT" --env-file "$ENV_FILE" \
        -f "$ROOT/docker-compose.yml" -f "$ROOT/infra/deploy/docker-compose.prod.yml" "$@"
}

SELF=""
cleanup() {
    compose logs --no-color > "$REPORTS/stack.log" 2>&1 || true
    [[ -n $SELF ]] && docker network disconnect "$NETWORK" "$SELF" >/dev/null 2>&1
    compose down -v --remove-orphans >/dev/null 2>&1 || true
    rm -f "$ENV_FILE"
}
trap cleanup EXIT

echo "== start $PROJECT ($TAG)"
if ! compose up -d --no-build --wait --wait-timeout 300; then
    compose ps -a
    echo "stack did not become healthy (logs: $REPORTS/stack.log)"
    exit 1
fi

failed=()

echo "== gateway routing test"
if [[ -f /.dockerenv ]]; then
    SELF=$(hostname)
    docker network connect "$NETWORK" "$SELF"
    gateway=http://gateway:8080
else
    gateway=http://127.0.0.1:$(compose port gateway 8080 | sed 's/.*://')
fi
GATEWAY_URL=$gateway "$ROOT/infra/gateway/tests/routing-test.sh" | tee "$REPORTS/routing-test.txt"
[[ ${PIPESTATUS[0]} -eq 0 ]] || failed+=(routing)

echo "== API tests: Postman collection via the gateway"
api=http://gateway:8080/api
TEST_DOCKER_ARGS="--network $NETWORK" "$SCRIPTS/test-in-container.sh" "$NODE_IMAGE" \
    "$ROOT/backend/tests/integration/postman" "$REPORTS/api" \
    "npx -y newman@6 run atb.postman_collection.json \
       --env-var marketUrl=$api/market --env-var strategyUrl=$api/strategy \
       --env-var tradingUrl=$api/trading --env-var portfolioUrl=$api/portfolio \
       --env-var notificationUrl=$api/notification --env-var gatewayUrl=$api \
       --reporters cli,junit --reporter-junit-export test-results/junit.xml" \
    atb-ci-npm-cache:/root/.npm || failed+=(api)

echo "== Playwright against the running dashboard"
TEST_DOCKER_ARGS="--network $NETWORK -e CI=1 -e E2E_BASE_URL=http://gateway:8080" \
    "$SCRIPTS/test-in-container.sh" "$PLAYWRIGHT_IMAGE" "$ROOT/frontend" "$REPORTS/playwright" \
    "npm ci --no-audit --no-fund && npx playwright test" \
    atb-ci-npm-cache:/root/.npm || failed+=(playwright)

if (( ${#failed[@]} )); then
    echo "integration failures: ${failed[*]} (reports in $REPORTS)"
    exit 1
fi
echo "integration + E2E passed"
