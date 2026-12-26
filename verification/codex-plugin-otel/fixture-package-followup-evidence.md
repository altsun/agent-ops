# Installed-package collision follow-up

Risk L3, verification integrity. Hosted run [51801310115](https://github.com/altsun/agent-ops/actions/runs/51801310115/job/160144943215) of prior head `adb52dfc7340f4279a1b298fd88effbff5501871` still failed `guard mutant did not false-PASS`, despite coherent fixture root. The earlier local Python did not have an installed regular Agent Ops package. A Python namespace-package portion without __init__.py loses to a regular installed package even if the namespace is on PYTHONPATH first.

The candidate copies the exact repository package __init__.py into the isolated mutation fixture as well as otlp_preview.py. The source-path guard, optimization guard, isolated fixture cwd and PYTHONPATH, and existing oracle remain unchanged. The previous source-bound child checker is rebound to the new runner.

## Reproduce

```sh
python -I -B verification/codex-plugin-otel/check_fixture_package_identity.py
python -I -B -O verification/codex-plugin-otel/check_fixture_package_identity.py
python -I -B verification/codex-plugin-otel/check_child_bootstrap.py
python -I -B -O verification/codex-plugin-otel/check_child_bootstrap.py
python -I -B verification/codex-plugin-otel/check_role_source_identity.py
python -I -B -O verification/codex-plugin-otel/check_role_source_identity.py
```

New proof binds runner SHA and reconstructs exact prior runner by removing only the initializer copy. It creates a disposable venv without pip and a local .pth entry simulating an installed regular package. Both actual import controls prove the namespace-only copy resolves to the installed package and the complete package resolves to the fixture. The exact prior runner then fails with the hosted diagnostic, while candidate completes all 7 role modes, 3 mapping modes and 2 optimized guard-removal modes. No dependency downloads. This addresses the actual false failure, not the guard itself.

| Environment | Package controls | Env oracle | Source oracle |
|---|---|---|---|
| Linux Python 3.12.16, pinned image `sha256:f4a31709c79ea38eafccf1234211e87d36625b5f9752d3df28319b43b48c0f23`, network-none, read-only, non-root | 2 import resolutions, prior failure / candidate pass | 1,024 worlds, 2 mutants, 0/13 vs 13/13 marker | 8 worlds, POSIX symlink refusal |
| Native Windows Python 3.12.0 | same | same | 8 worlds, symlink not run |

Normal/-O outer receipts byte-identical within each platform for all three checkers. Runner SHA-256 `f1d785712aa019d1d22d234b158ae76a729f10ecc3496104bddaa40726658fc0`; env checker `52aadc8ee5a45c18fb7c513afd1c5cc3b852dd140dee9dcf1d6b4a393934745d`; package checker `0d8709dd7389bd4ebfbf6046093bca08b14d386a046a2ae65778f6e9a2942316`.

Linux receipt SHA-256 (env / source / package): `446e08b76538e8db90b5f0370019d0076b8473c58562b14518f28eeb5dbf2eca` / `33e06a481426d3cb21e28a1d977fe9579406d665bdabc6afaf90fae22548014a` / `55c026dc79adfacf94238e0c9ab37576cba6e3a3b7394ea17b97e8f12ea499e2`. Windows redirected receipts: `afdc53352593441b02a7230071055746a6b8e0adc4a682629f35aa0d755507c3` / `daa7294ce0cd2b34f153db0260cdc522ac41df1ad9fbc316cfc9366ef15f2bc2` / `92cf072524417021cf23d80a2016987ec1285dbe1da2109df2671de6fead7365`.

Limits: synthetic local .pth demonstrates regular-package import precedence, not complete uv lock install, whole CI suite or arbitrary import sandbox. Windows symlink not run; source path, interpreter trust and TOCTOU limits remain. No real secrets, network, production or deployment. Final hosted CI and independent exact-HEAD review required.
