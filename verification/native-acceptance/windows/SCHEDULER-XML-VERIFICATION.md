# Bounded synthetic scheduler-plan XML read

Risk L3: two scheduler plan parser call sites in the private Windows collector, not actual collector execution or other XML parsers. Baseline `db1bcba1cf0794a03d5490b7b473c0b172ee2550`, baseline source SHA-256 `0b49195088b7105b68e9f95db914fb2de92fa59827a1c91689bfc895819ab292`, candidate `a29777600d6f2efbaae8b15a338ba7fc5f2995d9f408b0a25e5c8eebd2ef6376`.

The isolated scheduler generator writes a UTF-8 task document without a DTD. Require a bounded post-open read (at most 65,537 bytes, accepting at most 65,536), strict UTF-8, no DTD, the expected scheduler namespace root, and preserve existing reparse checks. Both existing parser entrypoints use the helper. Do not run the collector or read any real evidence files to test this.

Reproduce from the repository root in a disposable checkout with the baseline object available locally:

```sh
git show db1bcba1cf0794a03d5490b7b473c0b172ee2550:verification/native-acceptance/windows/collect.py > baseline.py
python3 verification/native-acceptance/windows/check_scheduler_xml.py --baseline baseline.py --candidate verification/native-acceptance/windows/collect.py
python3 -O verification/native-acceptance/windows/check_scheduler_xml.py --baseline baseline.py --candidate verification/native-acceptance/windows/collect.py
```

Use byte-preserving redirection (e.g. Git Bash; no line-ending conversion). Exact source AST projection and pure helper execution on disposable synthetic files; eight real parser positives (including exact size bound), six reason-specific negatives: malformed, oversized, wrong root, invalid UTF-8, harmless DTD declaration, and missing file. Independent DOM parsing of ordinary valid inputs, 524,304 bounded admission states, 65,537 admitted, meaningful positive witness. WSL Python 3.10.12 and native Windows Python 3.12.0 normal/-O same results; the portable verifier re-executed in WSL byte-identical. See `scheduler-xml-receipt.json`.

Limits: bounded model is not proof of arbitrary XML processing complexity, race-proof filesystem open, actual native collector operation, or all scanner findings. Actual source/destination in the collector still require separate provenance assurance. No external entity, private data, scheduler execution, or production tests. No gate change or security-clean assertion.
