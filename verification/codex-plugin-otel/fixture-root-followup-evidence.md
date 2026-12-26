# Fixture-root follow-up after hosted CI

Risk L3, verification integrity. The preceding signed PR head `2be4374add6fed80a1ef285268537ad6f5aeaab2` failed [Ubuntu client CI](https://github.com/altsun/agent-ops/actions/runs/51800581263/job/160142609324) with `RuntimeError: guard mutant did not false-PASS`. The source-identity guard correctly refused a fixture invocation whose PYTHONPATH still pointed to the primary checkout. Reproduced the exact failing diagnostic in an isolated source projection before applying this correction.

Change: resolve each actual verifier path, derive its own fixture root, set the explicitly scoped PYTHONPATH to that root's src directory and cwd to that root. Retain the identity guard and the minimal bootstrap/optimization environment. Rebind the previous child-bootstrap checker to the changed source, assert actual cwd and PYTHONPATH against each child script path, and require exactly ten primary-root calls plus two distinct-root fixture calls. The earlier receipts remain historical rather than current source evidence.

## Reproduce

```sh
python -I -B verification/codex-plugin-otel/check_child_bootstrap.py
python -I -B -O verification/codex-plugin-otel/check_child_bootstrap.py
python -I -B verification/codex-plugin-otel/check_role_source_identity.py
python -I -B -O verification/codex-plugin-otel/check_role_source_identity.py
```

Both scoped verifiers passed on WSL Python 3.10.12 and native Windows 3.12.0, with normal/optimized outer output byte-identical on each platform. Child-env: 1,024 worlds, two guard-removal mutants, actual 0/13 marker forwards vs 13/13 mutant, ten primary/two fixture-root calls checked with exact cwd and PYTHONPATH. Source identity: eight source residence/mode/variant worlds, alternate-root candidate refused, prior mutation detected, POSIX symlink refused (Windows symlink not run). Existing full role execution oracle invoked through its actual test entrypoint, including both optimized guard-removal controls.

SHA-256 runner `b9073b390cb438de0f37162c0e64926c167d3ad79456477a135ef74e83815fee`; updated checker `d8a5ee3e1de570178c652a374bf7cf9667ef32b550a932854f0ff9ac6bbe0757`. Linux env/source receipts `5692ffdb8fbc9028d5f3c10d107fa1207355ae40b92b88c9bc6820a1501cfd1b` / `21c223cc6a961d57bfe8491244f6bec00bec85e3d94c4bb4a1eb92240d841e09`; native Windows redirected receipts `afdc53352593441b02a7230071055746a6b8e0adc4a682629f35aa0d755507c3` / `daa7294ce0cd2b34f153db0260cdc522ac41df1ad9fbc316cfc9366ef15f2bc2`.

Limits: targeted actual verifier execution, not a full hosted suite, no guarantee of interpreter provenance, immutable filesystem at import, OS bootstrap trust or all descendants. No secrets, actual online model use or production. Re-run hosted CI and independent review on final HEAD.
