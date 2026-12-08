#!/usr/bin/env bash
# Jenkins side of a deploy: copies the deploy bundle to a server over SSH, then runs
# infra/deploy/deploy.sh there. The SSH key comes from Jenkins (sshagent, credential
# id "deploy-ssh"); the server needs Docker and its env file (infra/deploy/provision.sh).
#
#   infra/deploy/remote-deploy.sh <user@host> <env> deploy <image-tag>
#   infra/deploy/remote-deploy.sh <user@host> <env> rollback
#
# The bundle goes to /opt/atb/<env> (DEPLOY_DIR overrides). It holds only what the
# stack reads at runtime: the compose files, observability configs and the smoke test.
# The env file (/opt/atb/<env>/.env.<env>) and deploy state already live there.
set -euo pipefail

[[ $# -ge 3 ]] || { sed -n '6,7p' "$0" >&2; exit 64; }
TARGET=$1 ENV_NAME=$2
shift 2
[[ $ENV_NAME =~ ^[a-z0-9-]+$ ]] || { echo "bad environment name: $ENV_NAME" >&2; exit 64; }
DIR=${DEPLOY_DIR:-/opt/atb/$ENV_NAME}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SSH=(ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new "$TARGET")

echo "[remote-deploy] bundle -> $TARGET:$DIR"
tar -C "$ROOT" -czf - \
    docker-compose.yml \
    infra/deploy/docker-compose.prod.yml infra/deploy/deploy.sh infra/deploy/.env.example \
    infra/gateway/tests/routing-test.sh \
    infra/observability/prometheus infra/observability/loki \
    infra/observability/promtail infra/observability/grafana \
  | "${SSH[@]}" "mkdir -p '$DIR' && tar -xzf - -C '$DIR'"

"${SSH[@]}" "'$DIR/infra/deploy/deploy.sh' '$ENV_NAME' $(printf "'%s' " "$@")"
