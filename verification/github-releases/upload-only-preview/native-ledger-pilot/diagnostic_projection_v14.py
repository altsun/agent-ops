"""Exact local V14 dual-timestamp read-only workflow projection. No provider or registration."""
import hashlib
from pathlib import Path
import textwrap

HERE=Path(__file__).resolve().parent
PRECHECK_SHA256="708d817140040653a6def9baaff7cb6546e0ea5934c71cd339f0b6264ef48e41"
COND="${{ github.actor_id == '23631165' && github.repository == 'altsun/agent-ops' && github.repository_id == '1450053763' && github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && github.run_attempt == 1 }}"

def canonical_source(path):
    raw=path.read_bytes().replace(b"\r\n",b"\n")
    if b"\r" in raw:
        raise ValueError("canonical-lf")
    return raw

def inline_source():
    raw=canonical_source(HERE/"diagnostic_precheck_v14.py")
    if hashlib.sha256(raw).hexdigest()!=PRECHECK_SHA256:
        raise ValueError("precheck-source-pin")
    return raw.decode("utf-8").rstrip("\n")+"""

import os
import stat
import time
from pathlib import Path
try:
    receipt=decide(os.environ,time.time_ns()//1_000_000_000)
    value=base64.b64encode(canonical(receipt))
    need(0<len(value)<=2048)
    target=Path(os.environ["GITHUB_OUTPUT"])
    root=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    need(root.is_dir() and target.parent.resolve(strict=True).is_relative_to(root))
    info=os.lstat(target)
    need(stat.S_ISREG(info.st_mode) and info.st_size==0 and not os.path.islink(target))
    flags=os.O_WRONLY|os.O_APPEND|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_BINARY",0)
    fd=os.open(target,flags)
    with os.fdopen(fd,"ab") as stream:
        readback=os.fstat(stream.fileno())
        need(stat.S_ISREG(readback.st_mode) and readback.st_size==0
             and (readback.st_dev,readback.st_ino)==(info.st_dev,info.st_ino))
        stream.write(b"receipt_b64="+value+b"\\n")
except Exception:
    print('{"result":"HOLD","write_authority":false,"stage":"context","route":"none","reason":"dual-read-only-diagnostic-denied"}')
    raise SystemExit(2) from None
"""

def render():
    first="""# V14 dual-timestamp read-only diagnostic candidate; no writer, environment or artifact.
name: Expiring synthetic ledger dual-timestamp diagnostic (one attempt)
on:
  workflow_dispatch:
    inputs:
      dual_diagnostic_b64:
        description: Exact canonical V14 dual-timestamp owner read-only envelope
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
    steps:
      - name: Exact read-only expiring owner gate before checkout
        id: admission
        shell: bash
        env:
          LEDGER_DUAL_DIAGNOSTIC_B64: ${{ inputs.dual_diagnostic_b64 }}
        run: |
          set -euo pipefail
          python3 -I -B - <<'PY'
"""
    final="""          PY
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          ref: ${{ github.workflow_sha }}
          persist-credentials: false
      - name: Fixed read-only diagnostic (no manifest or writer)
        shell: bash
        env:
          LEDGER_DUAL_DIAGNOSTIC_B64: ${{ inputs.dual_diagnostic_b64 }}
          LEDGER_DUAL_PREFLIGHT_B64: ${{ steps.admission.outputs.receipt_b64 }}
          GITHUB_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          python3 -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/diagnostic_native_entry_v14.py --registered-read-only
"""
    return (first+textwrap.indent(inline_source().rstrip("\n"),"          ")+"\n"+final).encode("utf-8")

if __name__=="__main__":
    print(hashlib.sha256(render()).hexdigest())
