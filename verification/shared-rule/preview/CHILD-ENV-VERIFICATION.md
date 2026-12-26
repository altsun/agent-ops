# Test-harness child environment isolation

Risk L3: isolation of the synthetic shared-rule preview harness, not the production preview or other subprocesses. Baseline `db1bcba1cf0794a03d5490b7b473c0b172ee2550`; verified source SHA-256 `fd0ce065d3443e4a4d4e5e7eb438729476cdc59dd0b6d71db8ff10c9906f6cb7`, candidate `6e73d493c562d4f24533d25b1e1eecc832ddc765dfbd02aaba1f670d680569cf`.

Property: all 11 existing subprocess launches route through two wrappers with an explicit immutable-copy environment. The pure environment projection retains only named runtime inputs, uses the fixture's data directory for storage locators, separates PowerShell/runtime home and cache from the journal, and supplies explicit no-network Git settings and PowerShell telemetry/update opt-outs. The original arguments/keywords remain unchanged. A missing environment or caller override is refused; optimized execution refuses before loading fixtures.

Reproduce from the repository root in a disposable checkout with the baseline object available locally. No dependency downloads or actual project access:

```sh
git show db1bcba1cf0794a03d5490b7b473c0b172ee2550:verification/shared-rule/preview/test_preview.py > baseline.py
python3 verification/shared-rule/preview/check_child_env.py --baseline baseline.py --candidate verification/shared-rule/preview/test_preview.py
python3 -O verification/shared-rule/preview/check_child_env.py --baseline baseline.py --candidate verification/shared-rule/preview/test_preview.py
```

Use a byte-preserving redirect (e.g. Git Bash; do not rewrite line endings). `child-env-receipt.json` is the pure mock receipt: 8,192 bounded mappings, ten reason-specific negatives, including two removed-allowlist mutants; independent declarative expected mapping, exact AST projection of every launch, normal/-O byte-identical. No actual subprocess was launched in this verifier; the separate native regression below supplies implementation evidence.

Native Windows 3.12.0, pre-existing PyYAML 6.0.5, platformdirs 4.16.0, portable PowerShell 7.7.1 from Microsoft [official release](https://github.com/PowerShell/PowerShell/releases/tag/v7.7.1), archive SHA-256 `8f4c3878c8da9a5a599c23294fd585ab3c4269a4ec140cf18b7904cdca132a48`, executable SHA-256 `1d95a10b09d3d2de2afbd95b2094a7de1c4c7196381b73c4a47cb3338109861d`, Authenticode Valid Microsoft Corporation. Tested both baseline and candidate with sanitized outer environments, using exact historical catalog refs and fixture setup specified in README:

```text
python -I -B test_preview.py --reference-catalog <old-catalog> --upgrade-reference-catalog <target-catalog> --powershell <verified-pwsh.exe>
```

Baseline 21.80 seconds and candidate 23.36 seconds, both exit 0 with 44 PASS lines including native PowerShell acceptance, same stdout SHA-256 `b9c8f41553dd496b0e593f671c0476c88679f269ba9ba2585f775be27ce0626c`, empty stderr. Candidate actual optimized entrypoint refused as intended. Earlier candidate's actual journal-inventory control failed when PowerShell startup cache landed in the journal; separating fixture runtime home fixes the observed failure (no suppressed assertion). No global installation, private projects, real credentials or paid services.

Limits: retained PATH/platform values remain trusted inputs; this is not a general process sandbox, full dataflow/security clearance, or provider scan. No actual production or deployment. See the original preview README for historical inputs and native wrapper limits.

## Delivered checksum follow-up

The prior exact PR head `950ae4667ff116cad605b179f556d0dcd5c26183`
listed the baseline harness hash in `SHA256SUMS.txt`. Independently
reconstructed all nine delivered artifacts from the exact Git blobs (their
raw bytes and Git blob IDs matched); GNU `sha256sum -c SHA256SUMS.txt`
returned exit 1 with only `test_preview.py` mismatching. The one manifest
row now records the already-reviewed candidate SHA-256. No harness or
historical receipt bytes changed.

On an LF-preserving checkout:

```sh
cd verification/shared-rule/preview
sha256sum -c SHA256SUMS.txt
python3 -B check_delivery_manifest.py
python3 -O -B check_delivery_manifest.py
```

Observed 9/9 GNU checksum matches, and the independent fixed-inventory
Python oracle accepted the candidate and rejected 24 controls (nine digest
and nine payload mutations, missing/duplicate/extra row, malformed spacing,
missing terminal LF, and the exact historical harness digest) in both modes.
The original child-environment verifier was rerun with its original exact
baseline and candidate bytes: 8,192 mappings and ten controls passed,
normal/-O identical. This follow-up verifies the historical nine named
delivery artifacts only, not package signatures or all files of the checkout;
the native preview harness was not rerun because its source is unchanged.
