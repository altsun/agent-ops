#!/usr/bin/env bash
set -euo pipefail
umask 077

npm_only=0
pypi_only=0
case "$#:${1-}" in
  0:) ;;
  1:--npm-only) npm_only=1 ;;
  1:--pypi-only) pypi_only=1 ;;
  *) printf '%s\n' 'Usage: bash scripts/report-osv.sh [--npm-only|--pypi-only]' >&2; exit 2 ;;
esac
manifests=(uv.lock package-lock.json)
ecosystems=(PyPI npm)
if [[ "$npm_only" == 1 ]]; then
  manifests=(package-lock.json)
  ecosystems=(npm)
  printf '%s\n' 'uv.lock: NOT SCANNED (automatic report covers npm only)'
elif [[ "$pypi_only" == 1 ]]; then
  manifests=(uv.lock)
  ecosystems=(PyPI)
  printf '%s\n' 'package-lock.json: NOT SCANNED (automatic report covers PyPI only)'
fi
image='ghcr.io/google/osv-scanner:v2.8.0@sha256:50fc3820dc8119bb4475c8d2ae4a0c9483b66335595a9e0efa4dad230faa5b90'
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT

# Publishing effects, package installation and user data are out of scope.
# git show exports exact tracked files and never runs repository installers.
exported="$temp/locks"
tracked="$temp/tracked"
cache="$temp/cache"
mkdir -p "$exported" "$tracked"
for ecosystem in "${ecosystems[@]}"; do
  mkdir -p "$cache/osv-scalibr/$ecosystem"
done
printf '\n' >"$exported/osv-scanner.toml"
for lock in "${manifests[@]}"; do
  mode=$(git ls-tree HEAD -- "$lock" | cut -d' ' -f1)
  if [[ "$mode" == 100644 ]] && git show "HEAD:$lock" >"$tracked/$lock" &&
    python3 verification/osv-report/report.py prepare "$tracked/$lock" "$exported/$lock" >/dev/null 2>&1; then
    continue
  fi
  rm -f -- "$exported/$lock"
done

# Explicit official public database endpoints. No repository data is sent.
# HTTP evidence is accepted only from the fresh, successful transfer itself.
for ecosystem in "${ecosystems[@]}"; do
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

# The PyPI scanner's projection is not byte-equal to uv.lock. Seal and hash
# both, then bind them to the independently checked receipt.
stage_pypi_coverage() {
  local original="$tracked/uv.lock" lock="$exported/uv.lock" db="$cache/osv-scalibr/PyPI/all.zip"
  local wheel="$temp/packaging-26.3-py3-none-any.whl" response a b c commit
  local url='https://files.pythonhosted.org/packages/63/34/ba1c580383c9eada3711951fef0795c80b829a078d72188184bcab9dd527/packaging-26.3-py3-none-any.whl'
  response=$(curl -q --silent --fail --proto '=https' --max-time 45 --max-filesize 129956 \
    --output "$wheel" --write-out '%{http_code}' "$url") &&
  [[ "$response" == 200 ]] &&
  chmod a-w -- "$original" "$lock" "$db" "$wheel" "$exported/osv-scanner.toml" &&
  a=$(sha256sum -- "$original") && b=$(sha256sum -- "$lock") && c=$(sha256sum -- "$db") &&
  commit=$(git rev-parse HEAD) || return 1
  printf '%s %s %s %s\n' "${a%% *}" "${b%% *}" "${c%% *}" "$commit"
}

# This receipt is supplemental; it cannot change the existing exit gate.
emit_pypi_status() {
  local scan="$1" agreement="$2" observed="$3" state
  case "$scan:$agreement:$observed" in
    usable:yes:yes) state=MATCH ;;
    usable:yes:no) state=VERIFIED_NO_MATCH ;;
    usable:no:yes|usable:no:no|missing:no:unknown) state=UNVERIFIED ;;
    *) state=SCANNER_ERROR; observed=unknown ;;
  esac
  printf 'uv.lock status: %s; observed_findings=%s\n' "$state" "$observed"
}

incomplete=0
for lock in "${manifests[@]}"; do
  if [[ "$lock" == uv.lock ]]; then ecosystem=PyPI; else ecosystem=npm; fi
  if [[ "$pull_ok" != 1 || ! -s "$exported/$lock" || ! -s "$cache/osv-scalibr/$ecosystem/all.zip" ]]; then
    printf '%s: NOT SCANNED (scanner, manifest, or fresh database unavailable)\n' "$lock"
    incomplete=1
    if [[ "$ecosystem" == npm ]]; then
      printf '%s coverage: NOT VERIFIED (scan inputs unavailable)\n' "$lock"
    elif [[ "$pypi_only" == 1 ]]; then
      if [[ "$pull_ok" == 1 ]]; then
        emit_pypi_status missing no unknown
      else
        emit_pypi_status failed no unknown
      fi
    fi
    continue
  fi
  npm_identity=
  pypi_identity=
  if [[ "$ecosystem" == npm ]]; then
    npm_identity=$(stage_npm_coverage 2>/dev/null) || npm_identity=
  elif [[ "$pypi_only" == 1 ]]; then
    pypi_identity=$(stage_pypi_coverage 2>/dev/null) || pypi_identity=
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
  verdict_status=0
  verdict=$(python3 verification/osv-report/report.py "$lock" "$code" \
    "$temp/report.json" "$temp/scanner.log" "$tracked/$lock") || verdict_status=$?
  if [[ "$npm_only" == 0 && "$pypi_only" == 0 ]]; then
    if [[ "$verdict_status" != 0 ]]; then incomplete=1; fi
    printf '%s: %s\n' "$lock" "$verdict"
  fi
  if [[ "$ecosystem" == npm ]]; then
    coverage='NOT VERIFIED (staging identity unavailable)'
    coverage_status=2
    if [[ -n "$npm_identity" ]]; then
      read -r npm_lock_sha npm_db_sha npm_commit <<<"$npm_identity"
      # Preserve the manual verdict while binding the automatic verdict to
      # same-run agreement. Never emit raw diagnostics or report JSON.
      coverage_status=0
      coverage=$(timeout 45s python3 -B verification/osv-report/npm-coverage.py \
        --lock "$exported/$lock" --archive "$cache/osv-scalibr/npm/all.zip" \
        --archive-sha256 "$npm_db_sha" --receipt "$temp/report.json" --engine-exit "$code" \
        --runner-summary --lock-sha256 "$npm_lock_sha" --headers "$temp/npm.headers" \
        --stderr-file "$temp/scanner.log" --commit "$npm_commit" --image "$image" 2>/dev/null) || {
          coverage_status=$?
          coverage=${coverage:-'NOT VERIFIED (companion or scanner unavailable)'}
        }
    fi
    if [[ "$npm_only" == 1 ]]; then
      if [[ "$coverage_status" == 0 && "$coverage" == 'TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT;'* ]]; then
        case "$verdict_status:$code:$verdict" in
          '2:0:NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)')
            verdict='NO KNOWN FINDINGS (same-run npm advisory tuple agreement)' ;;
          '0:1:FINDINGS') ;;
          *) verdict='NOT SCANNED (scanner and independent receipt inconsistent)'; incomplete=1 ;;
        esac
      else
        # Do not hide observed findings, but do not report the scan complete.
        incomplete=1
        if [[ "$verdict" == FINDINGS ]]; then
          verdict='FINDINGS (advisory match coverage unverified)'
        elif [[ "$verdict" == 'NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)' ]]; then
          :
        else
          verdict='NOT SCANNED'
        fi
      fi
      printf '%s: %s\n' "$lock" "$verdict"
    fi
    printf '%s coverage: %s\n' "$lock" "$coverage"
  elif [[ "$pypi_only" == 1 ]]; then
    coverage='NOT VERIFIED (PyPI staging or approved PEP 440 wheel unavailable)'
    coverage_status=2
    if [[ -n "$pypi_identity" ]]; then
      read -r original_sha staged_sha archive_sha pypi_commit <<<"$pypi_identity"
      coverage_status=0
      coverage=$(timeout 120s python3 -IB verification/osv-report/pypi-coverage.py \
        --lock "$tracked/$lock" --lock-sha256 "$original_sha" \
        --staged "$exported/$lock" --staged-sha256 "$staged_sha" \
        --archive "$cache/osv-scalibr/PyPI/all.zip" --archive-sha256 "$archive_sha" \
        --receipt "$temp/report.json" --diagnostics "$temp/scanner.log" --headers "$temp/PyPI.headers" \
        --engine-exit "$code" --commit "$pypi_commit" --image "$image" \
        --wheel "$temp/packaging-26.3-py3-none-any.whl" 2>/dev/null) || {
          coverage_status=$?
          coverage=${coverage:-'NOT VERIFIED (PyPI verifier or scanner unavailable)'}
        }
    fi
    if [[ "$coverage_status" == 0 && "$coverage" == 'TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT;'* ]]; then
      case "$verdict_status:$code:$verdict" in
        '2:0:NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)')
          verdict='NO KNOWN FINDINGS (same-run PyPI advisory tuple agreement)' ;;
        '0:1:FINDINGS') ;;
        *) verdict='NOT SCANNED (scanner and independent receipt inconsistent)'; incomplete=1 ;;
      esac
    else
      incomplete=1
      if [[ "$verdict" == FINDINGS ]]; then
        verdict='FINDINGS (advisory match coverage unverified)'
      elif [[ "$verdict" != 'NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)' ]]; then
        verdict='NOT SCANNED'
      fi
    fi
    printf '%s: %s\n%s coverage: %s\n' "$lock" "$verdict" "$lock" "$coverage"
    case "$verdict_status:$code:$verdict" in
      '0:1:FINDINGS') emit_pypi_status usable yes yes ;;
      '2:0:NO KNOWN FINDINGS (same-run PyPI advisory tuple agreement)')
        emit_pypi_status usable yes no ;;
      '0:1:FINDINGS (advisory match coverage unverified)')
        emit_pypi_status usable no yes ;;
      '2:0:NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)')
        emit_pypi_status usable no no ;;
      *) emit_pypi_status failed no unknown ;;
    esac
  fi
done
# Neither report is a required check. Operational failure stays visibly
# non-successful; any reported vulnerabilities remain advisory.
exit "$((incomplete * 2))"
