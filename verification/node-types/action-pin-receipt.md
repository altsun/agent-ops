# Full commit pins for existing CI actions

Risk L3: workflow dependency identity. This local patch replaces five mutable references in CI, without changing action version, job steps, permissions, triggers, runners, required checks, or deployment. Existing setup-node and all CI execution conditions remain enforced.

Baseline db1bcba1cf0794a03d5490b7b473c0b172ee2550. Public GitHub tag/release metadata queried 2026-12-25 ICT: actions/checkout major v7 and stable v7.0.1 both resolve to 3d3c42e5aac5ba805825da76410c181273ba90b1; astral-sh/setup-uv major v7 and stable v7.6.0 both resolve to 37802adc94f370d6bfd71619e3f0bf239e1f3b78. Both target commit verification statuses true/valid, releases not drafts or prereleases. Provider verification is not a local signature verification.
The three floating checkout and two floating uv references are replaced with those exact identities, all four checkout steps use consistent label, and the existing setup-node remains unchanged.

Independent YAML parse/projection on PyYAML 6.0.4: exact five uses-only semantic changes, 3/3 negative controls. Reviewed local tool version; project uv.lock pins 6.0.5, installed/hosted acceptance NOT RUN. Existing Node verifier static mode Node 24.22.3: 12960 tuple states +7 mutants, 96 policy states +5 mutants, 63 regression input controls, 12 accepted/960 rejected setup-node pin pairs; new other-action model 18 accepted, 3984 rejected across LF/CRLF/mixed including duplicate controls. Oracle pre-labels reference identities; all repeated refs must share a stable syntactically valid identity. Three verifier mutations (count, syntax, agreement) all fail intended independent model counterexamples. No new CI.

Actual pinned Semgrep1.188.0 single-rule regression on both baseline and patched CI, read-only container without network, both paths scanned, 5 baseline mutable-action-tag candidates and zero patched, exit1 due to baseline, no diagnostics. Receipt SHA256 ff97b4d3e81c1ab0a06675f2d2bb5ccf320eef4bb904cdae488646a1dc4f6636. Earlier wider workflow-rule after-scan emitted JSON but timed out; NOT ACCEPTED as full scan.

Commands:
- node verification/node-types/check.mjs
- python verification/node-types/check_action_pin_projection.py
- python verification/node-types/check_action_pin_mutations.py /path/to/pinned/node

Bounds: pin syntax and within-workflow consistency, exact semantic projection versus reviewed baseline, and signed-upstream provider metadata corroboration. Future new refs require fresh release provenance; syntax alone is not authenticity. No claim of full scanner equivalence, gate change, production, or CI pass.
