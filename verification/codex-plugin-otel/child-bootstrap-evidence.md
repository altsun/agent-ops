# Child-process environment admission evidence

Prior PR head: `25c010887b1b9e7db14c284ec55686cf45f6c89b`. Two source files retain the original absolute Python command and verifier assertions. A local projection of the relevant prior-head paths (15 matching Git blob IDs) was checked against the GitHub tree; this is not an entire repository checkout or a full CI claim.

## Property and method

The verifier and its pytest entrypoint must not forward arbitrary ambient variables to their immediate Python child. On Windows only SYSTEMROOT/WINDIR bootstrap values may be inherited; POSIX inherits none. Explicit fixture PYTHONPATH/bytecode and the intended PYTHONOPTIMIZE mode are preserved only where needed.

```sh
python -I -B verification/codex-plugin-otel/check_child_bootstrap.py
python -I -B -O verification/codex-plugin-otel/check_child_bootstrap.py
```

The check binds both exact source SHA-256 values (normalizing CRLF checkout endings), evaluates an independent filtering oracle for two platforms and eight presence bits across both functions (1,024 worlds), rejects two removed-allowlist mutants, and captures actual subprocess arguments and environment at both direct call sites. The synthetic marker must be absent in each of 13 candidate launches and present in each of 13 intentional mutation launches; both paths must complete existing verifier checks. The unmodified prior sources forwarded the synthetic marker in 13/13 direct launches per platform.

## Observed local result

| Runtime | Candidate marker | Mutant marker | Oracle / mutants |
|---|---:|---:|---|
| WSL Ubuntu, Python 3.10.12 | 0/13 | 13/13 | 1,024 / 2 of 2 |
| Native Windows, Python 3.12.0 | 0/13 | 13/13 | 1,024 / 2 of 2 |

Normal and optimized local output files matched byte-for-byte within each platform. Linux log SHA-256: `5692ffdb8fbc9028d5f3c10d107fa1207355ae40b92b88c9bc6820a1501cfd1b`; native Windows redirected log SHA-256: `afdc53352593441b02a7230071055746a6b8e0adc4a682629f35aa0d755507c3`. The source-bound verifier above is the rerunnable evidence.

Limits: synthetic test scope, immediate subprocess environment only. Interpreter provenance, Python default user-site/home behavior, OS bootstrap trust, downstream subprocesses not captured here, and repository-wide security admission remain outside this proof. No real credentials, network, deployment, Git push fixtures or production access. Full hosted CI and independent review of the eventual PR head remain required.
