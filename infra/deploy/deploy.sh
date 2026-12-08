#!/usr/bin/env bash
# Deploys one environment of the trading bot from Docker Hub images, smoke-tests it,
# and rolls back to the last good tag when the smoke test fails (README §8.3, C3/C4).
# Runs on the host that runs the stack: Jenkins calls it over SSH via remote-deploy.sh.
#
#   infra/deploy/deploy.sh <env> deploy <image-tag>   # git SHA (12 chars) or vX.Y.Z
#   infra/deploy/deploy.sh <env> rollback             # back to the previous good tag
#   infra/deploy/deploy.sh <env> status
#
# <env> is staging or production (any [a-z0-9-] name works). Compose project: atb-<env>.
# Env file: <bundle root>/.env.<env> (see infra/deploy/.env.example), or DEPLOY_ENV_FILE.
# Exit codes: 0 deployed, 1 failed (rolled back, or nothing to roll back to),
#             2 failed AND the rollback failed too (stack needs a human).
#
# Optional: DEPLOY_PULL=0 uses images already on this host (local testing),
#           DEPLOY_WAIT_TIMEOUT (seconds, default 300), DEPLOY_STATE_DIR.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)

usage() { sed -n '6,8p' "$0" >&2; exit 64; }
[[ $# -ge 2 ]] || usage
ENV_NAME=$1 CMD=$2
[[ $ENV_NAME =~ ^[a-z0-9-]+$ ]] || { echo "bad environment name: $ENV_NAME" >&2; exit 64; }

ENV_FILE=${DEPLOY_ENV_FILE:-$ROOT/.env.$ENV_NAME}
STATE_DIR=${DEPLOY_STATE_DIR:-$ROOT/.deploy-state}/$ENV_NAME
PROJECT=atb-$ENV_NAME
[[ -f $ENV_FILE ]] || { echo "missing env file $ENV_FILE (copy infra/deploy/.env.example)" >&2; exit 64; }
mkdir -p "$STATE_DIR"

log() { echo "[deploy:$ENV_NAME] $*"; }

compose() { # <tag> <compose args...>
    local tag=$1; shift
    IMAGE_TAG=$tag docker compose -p "$PROJECT" --project-directory "$ROOT" --env-file "$ENV_FILE" \
        -f "$ROOT/docker-compose.yml" -f "$ROOT/infra/deploy/docker-compose.prod.yml" "$@"
}

state() { cat "$STATE_DIR/$1" 2>/dev/null || true; }

up() { # <tag>: pull and start, wait until every container is healthy
    local tag=$1
    if [[ ${DEPLOY_PULL:-1} == 1 ]]; then
        compose "$tag" pull --quiet || return 1
    fi
    compose "$tag" up -d --no-build --remove-orphans --wait --wait-timeout "${DEPLOY_WAIT_TIMEOUT:-300}"
}

smoke() { # <tag>: gateway routing test against the stack's own published port
    local tag=$1 addr url
    addr=$(compose "$tag" port gateway 8080) || return 1
    url=http://127.0.0.1:${addr##*:}
    for attempt in 1 2 3; do
        log "smoke test $url (attempt $attempt)"
        GATEWAY_URL=$url "$ROOT/infra/gateway/tests/routing-test.sh" && return 0
        sleep 5
    done
    return 1
}

diagnose() { # <tag>: what Jenkins shows when a deploy fails
    compose "$1" ps -a || true
    compose "$1" logs --no-color --tail 30 || true
}

release() { # <tag>: up + smoke
    up "$1" && smoke "$1"
}

deploy() { # <tag>: release it; on failure roll back to the running tag
    local tag=$1 current
    current=$(state current)
    log "deploying $tag (running: ${current:-nothing})"
    if release "$tag"; then
        if [[ -n $current && $current != "$tag" ]]; then echo "$current" > "$STATE_DIR/previous"; fi
        echo "$tag" > "$STATE_DIR/current"
        log "OK: $tag is live"
        return 0
    fi
    log "FAILED: $tag"
    diagnose "$tag"
    if [[ -z $current || $current == "$tag" ]]; then
        log "no earlier good tag to roll back to"
        return 1
    fi
    log "rolling back to $current"
    if release "$current"; then
        log "ROLLED BACK: $current is live again"
        return 1
    fi
    log "ROLLBACK FAILED: $current did not come back healthy"
    diagnose "$current"
    return 2
}

case $CMD in
    deploy)
        [[ $# -eq 3 && -n $3 ]] || usage
        deploy "$3"
        ;;
    rollback)
        previous=$(state previous)
        current=$(state current)
        [[ -n $previous ]] || { log "no previous tag recorded"; exit 1; }
        log "rollback: $current -> $previous"
        if release "$previous"; then
            echo "$previous" > "$STATE_DIR/current"
            echo "$current" > "$STATE_DIR/previous"
            log "OK: $previous is live"
        else
            log "FAILED: $previous did not come up; trying $current again"
            diagnose "$previous"
            release "$current" || exit 2
            exit 1
        fi
        ;;
    status)
        log "current: $(state current) previous: $(state previous)"
        compose "$(state current)" ps 2>/dev/null || compose none ps
        ;;
    *) usage ;;
esac
