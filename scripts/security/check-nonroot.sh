#!/usr/bin/env bash
# Fails if the final stage of any Dockerfile runs as root (README §11.3).
# Usage: bash scripts/security/check-nonroot.sh [repo-root]
set -euo pipefail

root="${1:-.}"
failed=0
found=0

while IFS= read -r -d '' dockerfile; do
  found=$((found + 1))
  # USER resets at every FROM, so only the last stage's USER counts.
  user=$(awk '
    toupper($1) == "FROM" { user = "" }
    toupper($1) == "USER" { user = $2 }
    END { print user }
  ' "$dockerfile")

  if [[ -z "$user" || "$user" == "root" || "$user" =~ ^0(:|$) ]]; then
    echo "FAIL  $dockerfile: final stage runs as root (add a non-root USER)"
    failed=1
  else
    echo "OK    $dockerfile: USER $user"
  fi
done < <(find "$root" -type f \( -name Dockerfile -o -name '*.Dockerfile' \) \
  -not -path '*/node_modules/*' -not -path '*/.venv/*' -not -path '*/.git/*' -print0)

if [[ $found -eq 0 ]]; then
  echo "No Dockerfiles found under $root"
fi
exit $failed
