#!/usr/bin/env bash
set -euo pipefail
umask 077
image='ghcr.io/google/osv-scanner:v2.8.0@sha256:50fc3820dc8119bb4475c8d2ae4a0c9483b66335595a9e0efa4dad230faa5b90'
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT

# Publishing effects, package installation and user data are out of scope.
# git show exports exact tracked files and never runs repository installers.
exported="$temp/locks"
tracked="$temp/tracked"
cache="$temp/cache"
mkdir -p "$exported" "$tracked" "$cache/osv-scalibr/PyPI" "$cache/osv-scalibr/npm"
printf '\n' >"$exported/osv-scanner.toml"
for lock in uv.lock package-lock.json; do
  mode=$(git ls-tree HEAD -- "$lock" | cut -d' ' -f1)
  if [[ "$mode" == 100644 ]] && git show "HEAD:$lock" >"$tracked/$lock" &&
    python3 verification/osv-report/report.py prepare "$tracked/$lock" "$exported/$lock" >/dev/null 2>&1; then
    continue
  fi
  rm -f -- "$exported/$lock"
done

# Explicit official public database endpoints. No repository data is sent.
# HTTP evidence is accepted only from the fresh, successful transfer itself.
for ecosystem in PyPI npm; do
  db="$cache/osv-scalibr/$ecosystem/all.zip"
  header="$temp/$ecosystem.headers"
  if ! status=$(curl --silent --fail --proto '=https' --max-time 180 \
     --max-filesize 536870912 --dump-header "$header" --output "$db" \
     --write-out '%{http_code}' "https://osv-vulnerabilities.storage.googleapis.com/$ecosystem/all.zip") ||
     [[ "$status" != 200 || ! -s "$db" ]] ||
     ! timeout 120s python3 verification/osv-report/report.py db "$header" "$db" "$ecosystem" >/dev/null 2>&1; then
    rm -f -- "$db"
  fi
done

# Avoid running any process in the scanner with network access or credentials.
# The report is scratch data only and is neither uploaded nor emitted verbatim.
pull_ok=0
if docker pull --platform=linux/amd64 "$image" >"$temp/pull.log" 2>&1; then
  pull_ok=1
fi
chmod -R a+rX "$exported" "$cache"

# The isolated runner owns this private scratch tree. The container sees only
# read-only mounts, and the companion checks these pre-scan byte identities
# against its post-scan reads. This is not a publisher signature.
stage_npm_coverage() {
  local lock="$exported/package-lock.json" db="$cache/osv-scalibr/npm/all.zip"
  local lock_sum db_sum commit
  cmp -s "$tracked/package-lock.json" "$lock" || return 1
  chmod a-w -- "$lock" "$db" "$exported/osv-scanner.toml" || return 1
  lock_sum=$(sha256sum -- "$lock") && db_sum=$(sha256sum -- "$db") &&
    commit=$(git rev-parse HEAD) || return 1
  printf '%s %s %s\n' "${lock_sum%% *}" "${db_sum%% *}" "$commit"
}

incomplete=0
for lock in uv.lock package-lock.json; do
  if [[ "$lock" == uv.lock ]]; then ecosystem=PyPI; else ecosystem=npm; fi
  if [[ "$pull_ok" != 1 || ! -s "$exported/$lock" || ! -s "$cache/osv-scalibr/$ecosystem/all.zip" ]]; then
    printf '%s: NOT SCANNED (scanner, manifest, or fresh database unavailable)\n' "$lock"
    incomplete=1
    if [[ "$ecosystem" == npm ]]; then
      printf '%s coverage: NOT VERIFIED (scan inputs unavailable)\n' "$lock"
    fi
    continue
  fi
  npm_identity=
  if [[ "$ecosystem" == npm ]]; then
    npm_identity=$(stage_npm_coverage 2>/dev/null) || npm_identity=
  fi
  code=0
  timeout 180s docker run --rm --platform=linux/amd64 --network=none --cap-drop=ALL --read-only \
    --security-opt=no-new-privileges --user 65534:65534 \
    --tmpfs /tmp:rw,nosuid,nodev \
    --env HOME=/tmp --env OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/db \
    --mount "type=bind,src=$exported,dst=/locks,readonly" \
    --mount "type=bind,src=$cache,dst=/db,readonly" \
    --workdir /locks "$image" scan source --offline --all-packages --format=json --verbosity=warn \
    --config /locks/osv-scanner.toml --lockfile "/locks/$lock" \
    >"$temp/report.json" 2>"$temp/scanner.log" || code=$?
  verdict=$(python3 verification/osv-report/report.py "$lock" "$code" \
    "$temp/report.json" "$temp/scanner.log" "$tracked/$lock") || incomplete=1
  printf '%s: %s\n' "$lock" "$verdict"
  if [[ "$ecosystem" == npm ]]; then
    coverage='NOT VERIFIED (staging identity unavailable)'
    if [[ -n "$npm_identity" ]]; then
      read -r npm_lock_sha npm_db_sha npm_commit <<<"$npm_identity"
      # Companion exit describes supporting evidence only, not the existing
      # report verdict. Suppress exception details and never emit raw JSON.
      coverage=$(timeout 45s python3 -B verification/osv-report/npm-coverage.py \
        --lock "$exported/$lock" --archive "$cache/osv-scalibr/npm/all.zip" \
        --archive-sha256 "$npm_db_sha" --receipt "$temp/report.json" --engine-exit "$code" \
        --runner-summary --lock-sha256 "$npm_lock_sha" --headers "$temp/npm.headers" \
        --stderr-file "$temp/scanner.log" --commit "$npm_commit" --image "$image" 2>/dev/null) ||
        coverage=${coverage:-'NOT VERIFIED (companion or scanner unavailable)'}
    fi
    printf '%s coverage: %s\n' "$lock" "$coverage"
  fi
done
# This manual-only workflow is not a required check. Operational failure
# stays visibly non-successful; reported vulnerabilities are advisory.
exit "$((incomplete * 2))"
