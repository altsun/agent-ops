"""Generate the exact inactive V10 workflow preview; no registration or network."""
import hashlib
from pathlib import Path
import textwrap

HERE=Path(__file__).resolve().parent
PRECHECK_SHA256="e91e1d2fc3c21677998a503632b92e69265759866242b7156620bfb7d29a0642"
PROJECTION=HERE/"expiring.workflow.yml.disabled"
PREFIX="verification/github-releases/upload-only-preview/native-ledger-pilot/"
COND="${{ github.actor_id == '23631165' && github.repository == 'altsun/agent-ops' && github.repository_id == '1450053763' && github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && github.run_attempt == 1 }}"

def need(ok,reason):
    if not ok:raise ValueError(reason)

def canonical_source(path):
    raw=path.read_bytes().replace(b"\r\n",b"\n")
    need(b"\r" not in raw,"canonical-lf")
    return raw

def inline_source(phase):
    need(phase in ("prepare","pilot"),"phase")
    raw=canonical_source(HERE/"expiring_precheck.py")
    need(hashlib.sha256(raw).hexdigest()==PRECHECK_SHA256,"precheck-source-pin")
    # Source is copied verbatim, plus one narrow bounded output adapter.
    return raw.decode("utf-8").rstrip("\n")+"""

import os
import stat
import time
from pathlib import Path

try:
    receipt=decide("""+repr(phase)+""",os.environ,time.time_ns()//1_000_000_000)
    value=base64.b64encode(canonical(receipt))
    need(0<len(value)<=2048)
    target=Path(os.environ["GITHUB_OUTPUT"])
    root=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    need(root.is_dir() and target.parent.resolve(strict=True).is_relative_to(root))
    # GitHub supplies this fresh per-step file. Refuse existing data,
    # nonregular files or links; emit exactly one safe key/value line.
    info=os.lstat(target)
    need(stat.S_ISREG(info.st_mode) and info.st_size==0 and not os.path.islink(target))
    flags=os.O_WRONLY|os.O_APPEND|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_BINARY",0)
    fd=os.open(target,flags)
    with os.fdopen(fd,"ab") as stream:
        readback=os.fstat(stream.fileno())
        need(stat.S_ISREG(readback.st_mode) and readback.st_size==0
             and (readback.st_dev,readback.st_ino)==(info.st_dev,info.st_ino))
        stream.write(b"receipt_b64="+value+b"\\n")
except (ValueError,TypeError,KeyError,OSError,UnicodeError,RecursionError):
    raise SystemExit(2) from None
"""

def precheck_step(phase):
    script=inline_source(phase)
    return """      - name: Exact expiring owner gate before checkout
        id: admission
        shell: bash
        env:
          LEDGER_PILOT_SETUP_B64: ${{ inputs.setup_b64 }}
        run: |
          set -euo pipefail
          python3 -I -B - <<'PY'
"""+textwrap.indent(script.rstrip("\n"),"          ")+"\n          PY\n"

def render():
    # Deliberately outside .github/workflows. The direct entry is hard HOLD
    # without explicit injected offline factories; later real binding and
    # projection registration require separately reviewed explicit authority.
    first="""# V10 OFFLINE PREVIEW ONLY — never register this artifact as-is.
# No persistent repository activation flag; real transport is not wired.
name: Expiring synthetic release ledger CAS (preview only)
on:
  workflow_dispatch:
    inputs:
      setup_b64:
        description: Exact canonical V10 public owner setup envelope
        required: true
        type: string
permissions: {}
concurrency:
  group: mana-release-ledger-cas-pilot-20261231-01
  cancel-in-progress: false
jobs:
  prepare:
    name: prepare
    if: """+COND+"""
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
      actions: read
    outputs:
      artifact_id: ${{ steps.transfer.outputs.artifact-id }}
      artifact_digest: ${{ steps.transfer.outputs.artifact-digest }}
"""
    checkout="""      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          ref: ${{ github.workflow_sha }}
          persist-credentials: false
"""
    p="""      - name: Prepare fixed read-only manifest (preview inert entry)
        shell: bash
        env:
          LEDGER_PILOT_SETUP_B64: ${{ inputs.setup_b64 }}
          LEDGER_PILOT_PREFLIGHT_B64: ${{ steps.admission.outputs.receipt_b64 }}
          GITHUB_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          python3 -I -B """+PREFIX+"""expiring_entry.py prepare
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
        id: transfer
        with:
          path: ${{ runner.temp }}/ledger-cas-pilot-manifest.json
          archive: false
          overwrite: false
          if-no-files-found: error
          retention-days: 1
      - name: Exact owner approval comment digest (no token)
        shell: bash
        env:
          LEDGER_PILOT_SETUP_B64: ${{ inputs.setup_b64 }}
          LEDGER_PILOT_PREFLIGHT_B64: ${{ steps.admission.outputs.receipt_b64 }}
          ARTIFACT_ID: ${{ steps.transfer.outputs.artifact-id }}
          ARTIFACT_DIGEST: ${{ steps.transfer.outputs.artifact-digest }}
        run: |
          set -euo pipefail
          python3 -I -B """+PREFIX+"""expiring_entry.py receipt
  pilot:
    name: pilot
    if: """+COND+"""
    needs: prepare
    runs-on: ubuntu-latest
    timeout-minutes: 5
    environment: release-ledger-cas-pilot-20261231-01
    permissions:
      contents: write
      actions: read
    steps:
"""
    last="""      - uses: actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333
        with:
          artifact-ids: ${{ needs.prepare.outputs.artifact_id }}
          path: ${{ runner.temp }}/ledger-cas-pilot-manifest
          skip-decompress: true
          digest-mismatch: error
      - name: Exact approved synthetic pair (preview inert entry)
        shell: bash
        env:
          LEDGER_PILOT_SETUP_B64: ${{ inputs.setup_b64 }}
          LEDGER_PILOT_PREFLIGHT_B64: ${{ steps.admission.outputs.receipt_b64 }}
          ARTIFACT_ID: ${{ needs.prepare.outputs.artifact_id }}
          ARTIFACT_DIGEST: ${{ needs.prepare.outputs.artifact_digest }}
          GITHUB_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          python3 -I -B """+PREFIX+"""expiring_entry.py pilot
"""
    # First step must exist in each job, before any checkout/action.
    return (first+"    steps:\n"+precheck_step("prepare")+checkout+p+precheck_step("pilot")+checkout+last).encode("utf-8")
