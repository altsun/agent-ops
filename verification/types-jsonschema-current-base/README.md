# types-jsonschema one-time current-base replacement verification

**Risk L2; exact native locked environment PASS; hosted gates pending.**
This replacement for stale Dependabot #187 (verified signed original head
867ec05769737857e7513cc08bb9662a72e95009) is based on signed exact main
85b3203ffbf9bc6225247e1ecbcdb8259645e8f8. Only the three original
development-stub version/sdist/wheel lines change. No runtime source or
constraint changes or deployment. Preserve the original bot PR and all
separate historical lock receipts, including Typer and types-pyyaml.
The previous one-time checker binds a different exact lock; this proof
reuses its validated method but independently pins this target identity
and a different literal typing contract, without rewriting old receipts.

## Invariant and independent oracle

Base LF lock SHA-256
54bd3817243eb26d2b4db3e7fc659187dead751eaab5f27d350d41f905bdbc70;
candidate LF lock SHA-256
e7abc9253edefbf9c4cb1304e41a42ebc0a4d5b19cc12730e23ab3349e39f861.
Original exact live three-line patch receipt SHA-256
8278745cb211a16e4639d8f5ef5ff486d9cca70974e279ff5210385b0c822c85.
Independently parsing both locks preserves all 64 non-target package rows
and root metadata, sorted JSON projection SHA-256
bfb4ff2bdad1db1ad00575128b8c0cb04ed301331d247a98da02ac6ea7c645cd.
Unique target registry and dependency identity exactly retained (one
referencing dependency), artifact records are independently literal from
the original proposal. All other raw lock bytes unchanged.

The bounded oracle allows only no corrupted dimension among 32
combinations (duplicate target, old version, unexpected dependency,
wrong artifact hash, other lock change). Five independently constructed
single-fault witnesses detect each intended reason; five actual guard
omission mutants are rejected by the oracle. Additional raw-lock and
newline controls reject mixed line endings and altered bytes, while
uniform CRLF normalizes to the exact signed candidate. Explicit runtime
requirements fail under optimized Python as under normal Python.
Native normal/optimized exact static model: 32 worlds, one admit,
FP/FN 0/0, seven reason negatives, 1 CRLF positive, 5 mutants detected.
This exhaustive finite corruption model is not a proof about arbitrary
invalid TOML, every typing operation or overall security.

Run (Python 3.12 or compatible):

    python -I -B verification/types-jsonschema-current-base/check.py
    python -I -B -O verification/types-jsonschema-current-base/check.py
    python -I -B verification/types-jsonschema-current-base/check.py --baseline
    python -I -B -O verification/types-jsonschema-current-base/check.py --baseline
    python -I -B verification/types-jsonschema-current-base/check.py --runtime --wheel PATH
    python -I -B -O verification/types-jsonschema-current-base/check.py --runtime --wheel PATH
    python -m mypy
    python -m pytest -m "not e2e"

Baseline requires the old exact stub. Runtime requires the new exact
stub and installed Windows projection; optional PATH points to the
verified approved wheel. No network in verification commands.

## Actual changed typing witness and regression controls

The actual prior installed stub declares Draft202012Validator.iter_errors
as Generator[Incomplete] (Any); the approved new wheel declares
Generator[ValidationError]. This is the intended changed typing witness,
not a runtime application behavior change. The first baseline snippet
asserted the new precise type on the old stub and failed at that exact
assertion (retained initial log SHA-256
13be3707afcf48e0f9df6d594e29032782000d64c290e349ebf238815ea2a46b).
The independent oracle now distinguishes the old expected assert-type
diagnostic ("Expression is of type Any, not ValidationError") from
new exact acceptance. Three common known-answer contracts (check_schema
None, is_valid bool, validate None) remain green for both versions and
invalid integer schema construction rejected with arg-type. Five actual
mypy controls in each version's normal/optimized modes, with explicit
empty config for the standalone snippets; full project mypy unchanged.
Old baseline both modes exit0, OLD_ANY witness, receipt SHA-256
0b0ecc0743ac503bfd8db1d03e5356aa821a78998db073b18b0db0cbc2537053.
New exact both modes exit0, NEW_VALIDATION_ERROR witness.

## Exact artifact, installed identity and regression

Official PyPI metadata and one approved direct download verified
types_jsonschema-4.26.0.20261224-py3-none-any.whl, 16,197 bytes,
non-yanked, SHA-256
faaa88682c9d07540199c5b20f1ebeab11e826e3aa4448c8963c3b386929947a,
exact lock URL. Metadata receipt SHA-256
3a87f8eafadfc5c7b574fa390ec46f149bf899c679498324fa34e24ab2eae943.
Separate approved single normal registry acquisition through uv0.14.0
(executable SHA-256 6f6a56ca3972fb9cee588969bb47ae8578c8a19e484eb3cb6bea3aeaca8f4646),
previous exact version-specific cache, separate Windows CPython3.12
environment and copy link mode. All 68 nonlocal registry/build names wheel-only,
seven pinned build constraints, official public PyPI index. Command:

    uv sync --locked --require-build-hashes --no-python-downloads --default-index https://pypi.org/simple

plus --no-build-package for each of those 68 names. Actual exit0,
resolved65, prepared2 (local editable project and target registry wheel),
installed60, exact lock unchanged; no other external artifact preparation
indicated. No sdist or new dependencies acquired, no retry/global changes.
Exact registry sync receipt SHA-256
6777ab50f198aa84ac242262580cdd4395e9473053f5aaecfb2089d7cae8dd85.
Offline pip check all60 compatible exit0 SHA-256
5a0b13331f05a6efdd6dbd8adc8748836daf4b3058437d7daf66f579f65a6797.

Native installed mapping exactly60 (five Linux-only entries absent),
canonical version mapping SHA-256
0901f45b89f2e684724ce01d22c8ad06114998d55262888c91dce27b22b094a5.
Registry-origin installed target, exact editable source, all 13 installed
jsonschema-stubs files byte equal to the approved wheel. Final actual
normal/optimized checker identical receipt SHA-256
a14f8c2700443f0cbb72137949a3eaa80ff2554beb077b7b053f41422eb7ac04:
32 worlds, one admit, FP/FN0/0, seven negatives, CRLF positive, five
omission mutants, five typing controls, NEW_VALIDATION_ERROR witness,
60 installed, 13 verified stub files, no provider calls within scope.

Native full non-e2e pytest (Windows CPython3.12.0): 862 passed, 21 skipped,
3 deselected, 1 existing deprecation warning, 388.34s, exit0 receipt SHA-256
6c4aaf5604720d743a633f83fa8bae6cfd3e13db150f53a18f2cc85420d37220.
Full normal project mypy 25 source files exit0 receipt SHA-256
14f7b3e492c65485e65612ef5dcf9681b8c12755889c4514a2474a4510f74a10.
Ruff src/tests exit0 receipt SHA-256
a4443afdcfb6d7363adb285762515ccf7cf50473b1a05c20c1a50f6bed4d26b0;
checker F/E9 lint exit0.

Hosted Linux/Windows/database and current ordinary advisory coverage
remain separate exact-head gates; native local 21 skips are not hosted
parity. Development stubs do not modify runtime application behavior.
No overall vulnerability/security clearance claim, new scanner, live
provider operation or deployment.
