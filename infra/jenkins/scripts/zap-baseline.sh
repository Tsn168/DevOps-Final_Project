#!/usr/bin/env bash
# OWASP ZAP baseline scan (passive, safe against a live site) of the staging gateway:
# the dashboard and, through it, the API (README §11 DAST, Jenkinsfile "OWASP ZAP").
#
#   infra/jenkins/scripts/zap-baseline.sh <url> <report dir>
#
# Reports (HTML, JSON, Markdown) are copied out with `docker cp`, because the host's
# Docker daemon cannot see paths inside the Jenkins container. -I: warnings don't fail
# the build; FAIL-level alerts do (exit 1).
set -euo pipefail

[[ $# -eq 2 ]] || { sed -n '5p' "$0" >&2; exit 64; }
URL=$1 REPORTS=$2
IMAGE=${ZAP_IMAGE:-ghcr.io/zaproxy/zaproxy:stable}

cid=$(docker create -u zap "$IMAGE" sh -c \
    "mkdir -p /zap/wrk && cd /zap/wrk && zap-baseline.py -t '$URL' -I -r zap.html -J zap.json -w zap.md")
trap 'docker rm -f "$cid" >/dev/null' EXIT

status=0
docker start -a "$cid" || status=$?
mkdir -p "$REPORTS"
docker cp "$cid:/zap/wrk/." "$REPORTS/" || echo "no ZAP reports to copy"
exit "$status"
