# Native role verifier source-path identity evidence

Risk L3: verification integrity. Prior PR head `170c95d8fa0616a1c60d3c56538a437590b0aaa7`. The previous verifier could import a byte-identical synthetic copy of the package from a different root and still report PASS while mutating the repository-local source file. This is a witness of source-path ambiguity, not evidence that production data or an actual external module was compromised.

The candidate binds the imported reconcile function's code filename to the canonical repository-local mutation target before running the oracle. The target must itself resolve to the expected repository path. The existing optimization guard remains first.

## Reproduce

```sh
python -I -B verification/codex-plugin-otel/check_role_source_identity.py
python -I -B -O verification/codex-plugin-otel/check_role_source_identity.py
```

The source-bound checker reconstructs the exact prior bytes by removing the new guard; both previous and candidate SHA-256 values are checked. It creates independent byte-identical synthetic package copies and enumerates 2 variants × 2 source residences × 2 child optimization states. The expected results come from the requirement: unoptimized exact-source admission only, with refusal for an optimized child irrespective of source. The prior source mutation accepts alternate-root import; the candidate refuses for the precise identity diagnostic. Existing 288-case verifier results are preserved on correct-root input. POSIX symlinked source is separately refused; Windows symlink not run.

| Environment | Actual cases | Alternate-root candidate | Guard-removal mutant | Normal/optimized outer receipt |
|---|---:|---|---|---|
| WSL Python 3.10.12 | 8 + 1 symlink | refused | detected | byte-identical |
| Native Windows Python 3.12.0 | 8 | refused | detected | byte-identical |

Checker SHA-256 `ce2cbdd589a21bb2295b244d8b9d4c0fbe84ec4ef415744395a7068a5a69a3bc`. Linux log SHA-256 `21c223cc6a961d57bfe8491244f6bec00bec85e3d94c4bb4a1eb92240d841e09`; native Windows redirected log SHA-256 `daa7294ce0cd2b34f153db0260cdc522ac41df1ad9fbc316cfc9366ef15f2bc2`.

Limits: path agreement, not immutable source bytes after import, code filename adversarial authenticity, pre-import execution sandbox, interpreter provenance, TOCTOU or whole security gate. No private data, production, network or external module execution; only exact synthetic copies of repository source. Full hosted CI and exact-head independent review remain separate gates.
