# DSH reader child-environment and executable-selection verification (L3)

Scope: the offline Node reader imports only node:fs and node:zlib, receives one synthetic session path, and requires no ambient credentials, proxy, module injection or user environment. Existing baseline forwards arbitrary ambient variables (except NODE_OPTIONS) to the child. The candidate resolves the operator-selected executable strictly, requires a regular file and a Windows .exe path, and constructs a minimal platform bootstrap environment. Explicit Node argument, AGENTOPS_NODE and default Node selection precedence remain. Windows shell wrappers are deliberately unsupported. Trusted operator PATH, SYSTEMROOT, interpreter authenticity for arbitrary installations and TOCTOU remain outside this proof.

## Reproduce

The exact baseline is db1bcba1cf0794a03d5490b7b473c0b172ee2550. Prepare a disposable directory containing baseline.py from git show db1bcba1cf0794a03d5490b7b473c0b172ee2550:src/agentops/dsh_import.py, candidate dsh_import.py and dsh_session_reader.mjs copied without changing bytes. Use an independently verified absolute Node executable and its SHA-256.

Run:

    python -I -B verification/dsh-reader-env/check.py --base <disposable-directory> --node <absolute-node> --node-sha256 <verified-sha256>

Repeat with python -I -B -O. Use only a synthetic fixture, no real DSH cache, user project, provider, or production data. The checker compiles only selected exact function bodies; it never executes module top-level imports. The reader itself is the pinned unmodified source. Actual local subprocess uses only vetted Node and synthetic session files (normal and invalid).

The finite model enumerates 1,536 environment projections (1,024 valid, 512 refused) and 192 resolver states (16 accepted, 176 refused). Independent expected key/value and selection contracts, non-vacuity, four mutants (ambient propagation, parent PATH, relative Windows root, shell-wrapper suffix guard), one baseline synthetic forwarding witness, and actual native valid and invalid reader outcomes. Scoped Linux and Windows receipts are included. Native Windows Node 24.22.1 Authenticode Valid OpenJS; Linux verified Node 24.22.3, isolated network-none non-root container. Baseline and candidate targeted tests: 39/39 each in Linux with 60 hash-verified lock-selected wheels, no live data; first baseline run stopped before collection because noexec tmpfs blocked rpds, corrected exec only inside disposable isolated container. Full native Windows suite, complete security gate, provenance of all arbitrary operators' executable paths, and all related finding clearance are not claimed.
