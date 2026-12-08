#!/usr/bin/env bash
# Runs a service's tests inside a throwaway container (Jenkinsfile "Unit tests").
#   test-in-container.sh <image> <source dir> <report dir> <command> [cache volume:path]
# The source is copied in with `docker cp` rather than bind-mounted: Jenkins
# talks to the host's Docker daemon, which cannot see paths inside the Jenkins
# container. The command must write its reports to /src/test-results/, which is
# copied back to <report dir> even when the tests fail. The optional named
# volume keeps the pip/npm download cache between builds. TEST_DOCKER_ARGS adds
# `docker create` options, e.g. "--network <net> -e KEY=value" (integration.sh).
set -euo pipefail

image="$1" src="$2" reports="$3" cmd="$4" cache="${5:-}"

# shellcheck disable=SC2086  # TEST_DOCKER_ARGS is a list of options
cid=$(docker create -w /src ${cache:+-v "$cache"} ${TEST_DOCKER_ARGS:-} "$image" sh -c "$cmd")
trap 'docker rm -f "$cid" >/dev/null' EXIT

docker cp "$src/." "$cid:/src"
status=0
docker start -a "$cid" || status=$?

mkdir -p "$reports"
docker cp "$cid:/src/test-results/." "$reports/" 2>/dev/null || echo "no test-results/ in $src"
exit "$status"
