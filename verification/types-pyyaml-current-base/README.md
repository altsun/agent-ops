# types-pyyaml one-time current-base replacement verification

**Risk L2; native exact locked environment PASS; hosted gates pending.** This replacement of the
stale Dependabot proposal #190 (verified 3c1052763acae34cb19940263722ceb50efd17df)
is prepared against signed main 409b28761d83754db65cd365bc005144d156e121.
Only the original three dependency version/sdist/wheel lines change; development
stubs only, no source/runtime constraints, production or provider operations.
The historical Typer proof is intentionally not repurposed as a current-lock
claim: its one-time lock SHA is exact. This narrow checker independently pins
this replacement instead of rewriting historical evidence.

## Invariant and oracle

The complete current-base lock SHA-256 is
111086ac2b2ddb8361d0900a71b5922fbf8ee808a9257e645e2c63ed4d05299d.
The candidate canonical LF lock SHA-256 is
54bd3817243eb26d2b4db3e7fc659187dead751eaab5f27d350d41f905bdbc70.
Applying the exact original three-line diff (local receipt SHA-256
14650c596e059d5b3cc27402fcfffe029942c668f50d900d3bbe484a056b0981)
preserves all other bytes. Parsing both locks independently gives 64 identical
non-target package entries and identical root metadata, canonical projection
SHA-256 2d51706306b6e6650b8d8c2615e34af25b57e69641ab28d8c929ef01e64877c2.
The target is unique, has no dependency rows, and retains the same registry
source. Exact signed proposal artifact records are literal in the checker.

Run with Python 3.12 or compatible:

    python -I -B verification/types-pyyaml-current-base/check.py
    python -I -B -O verification/types-pyyaml-current-base/check.py
    python -I -B verification/types-pyyaml-current-base/check.py --baseline
    python -I -B -O verification/types-pyyaml-current-base/check.py --baseline
    python -I -B verification/types-pyyaml-current-base/check.py --runtime
    python -I -B -O verification/types-pyyaml-current-base/check.py --runtime
    python -m mypy
    python -m pytest -m "not e2e"

The baseline option requires old stub version; runtime option requires new.
These options do not substitute for exact locked installation verification.
The independent oracle admits only the uncorrupted bit vector among 32 bounded
combinations of five corruption dimensions (duplicate target, wrong version,
unapproved dependency identity, wrong artifact, other lock change). Literal
single-fault reason witnesses and actual source guard omissions challenge all
five; uniform CRLF is allowed only when the canonical LF bytes match, mixed
newline and additional bytes rejected. Native Python 3.12 normal and optimized:
32 worlds, one admitted, FP/FN 0/0, seven reason negatives, one CRLF positive,
five mutants detected. Both actual old-stub baseline invocations passed four
literal mypy controls (safe_dump without stream gives str, encoded bytes,
stream gives None, integer stream rejected with call-overload). Old environment
is not evidence of new runtime acceptance. Existing Ruff F/E9 syntax scope PASS.

## Exact artifact and historical offline failure

Official PyPI metadata and single approved download verified non-yanked
types_pyyaml-6.0.12.20261226-py3-none-any.whl, 21,583 bytes, SHA-256
2d7464f60c2ebd63502e8498f3d5dd04c5eb36b22bf2610855ca9a73ed5809c3,
exact URL pinned in lock. No sdist or new dependencies acquired. Local metadata
receipt SHA-256 24c624fabc3eb7a5fe9222fa7e8fcfa7dd25b55da5e698ca07c9b7a4b95c1585.
Native uv 0.14.0 created a separate CPython3.12 environment; hash-required
offline local wheel install succeeded, log SHA-256
152e0d69e43991f553f6d8f93e86466f36f65bf40a1f96dcee2f3680489e8e18.
However ONE ordinary uv sync --locked --offline --require-build-hashes
--no-python-downloads resolved65 then failed exit1 because the registry URL
was not present in the cache (a local-file-origin install is not the pinned
registry origin). Actual failure log SHA-256
4431480205f75bdc6b037d70404a559ec44f5c8c7db3d6a66f408b1ea3c15020.
No repeated sync, no cache-internals emulation, no network workaround.
At this historical checkpoint exact installed lock and new-stub controls,
full mypy/pytest, hosted Linux/Windows and advisory coverage were NOT RUN.
The conservative source-only HOLD receipt is retained; the later native
verification below supersedes it for current scope. Formal bounds are finite corruption classes, not
a proof about unconstrained TOML, all typing overloads or overall security.

## Final exact native receipt after explicit single registry acquisition

Owner separately approved one normal registry locked sync for the same
verified wheel. No other package acquisition was approved. Reused the same
exact uv 0.14.0 executable (SHA-256
6f6a56ca3972fb9cee588969bb47ae8578c8a19e484eb3cb6bea3aeaca8f4646)
and prior version-specific approved cache. All 68 nonlocal registry/build names
were wheel-only, seven build constraints pinned, public PyPI default index,
separate environment and copy link mode. The normal command:

    uv sync --locked --require-build-hashes --no-python-downloads --default-index https://pypi.org/simple

also specified one --no-build-package argument per nonlocal registry/build
name. Actual result: exit 0, resolved65, prepared2 (local editable build and
target registry wheel), replaced the prior verified local-file-origin stub,
installed60, exact lock unchanged. Registry sync receipt SHA-256
f650afac4b6bc027c11f6fe26bffafd10ee605fc127e4f8bb0bd97d6113afe67.
No other external artifact preparation indicated; no sdist or global changes.

Installed mapping exact 60 native Windows packages, five Linux-only packages
not expected. Canonical version mapping SHA-256
4fba0431ed44d0afa9b75919fcc6f801b2b704733e6830570be278b57cfc5341;
registry-origin target (no direct_url.json), exact editable project source,
all 20 installed yaml-stubs files byte-identical to the approved wheel.
Installed identity log SHA-256
1eec6a9ce071217e58676020dec5e4c36230f03dae73724dd0bee5d16a800f58.
Offline uv pip check all60 compatible exit0 (log SHA-256
f0c12fd282c3f8dcf8085a9032b0400119c5b485f57a371b76850572856e45a2).

First current-run synthetic typing control failed: mypy CLI usage exit2
(May only specify one of: module/package, files, or command) due to project
config's files combined with standalone -c, before checking any types.
Retained log SHA-256
13be3707afcf48e0f9df6d594e29032782000d64c290e349ebf238815ea2a46b.
Narrow standalone checker isolation: explicit --config-file= for synthetic
program only; actual unmodified project mypy still loads normal configuration.
Old baseline and exact new stub rerun from identical repo working directory
in normal and optimized modes, all passed. Baseline paired logs identical
SHA-256 2a56ecdbc6be7fd6a7f6a433f78a1a0b1804f6775da6bba6f9ae91e73c137bf9.

Optional exact approved wheel comparison, using its local verified path:

    python -I -B verification/types-pyyaml-current-base/check.py --runtime --wheel PATH
    python -I -B -O verification/types-pyyaml-current-base/check.py --runtime --wheel PATH

Final native exact checker normal/optimized both exit0 and identical receipts
SHA-256 193fe031e5791be0506f8612793161d479ab5ea92dbbbeaa9a48b6237fd3d7e7:
32 worlds, one admit, FP/FN0/0, 7 reason negatives, CRLF positive, 5 real guard
omission mutants, four mypy controls, exact installed60, verified wheel20
files, zero provider calls within this scope.

Full actual Windows CPython3.12.0 locked non-e2e regression:
862 passed, 21 skipped, 3 deselected, 1 preexisting deprecation warning,
374.71s, exit0 (log SHA-256
4e9917d80e5cd87c61491d41bec2cc903855bdcb6435b0d50135d2efe4257f5c).
Unmodified full project mypy 25 source files exit0 (log SHA-256
14f7b3e492c65485e65612ef5dcf9681b8c12755889c4514a2474a4510f74a10);
Ruff src/tests exit0 (log SHA-256
a4443afdcfb6d7363adb285762515ccf7cf50473b1a05c20c1a50f6bed4d26b0);
checker F/E9 lint exit0. Full app test run covered unchanged final lock and
application source; later proof-only checker extension rerun separately as above.

Hosted Linux/Windows/database checks and current automatic advisory coverage
remain separate acceptance gates; native local 21 skips not hosted parity.
No overall vulnerability or security clearance. No new source/runtime
behavior, live provider operation, manual scan or deployment.
