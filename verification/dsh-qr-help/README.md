# DeepSeek QR CLI help assertion

**Scope:** test-only (L1); no CLI, QR login, dependency, or workflow behavior
changes. The assertion must require both complete flags, whether Rich emits
plain text or decorates individual glyphs with ANSI SGR.

```sh
uv sync --locked
uv run --no-sync python -B verification/dsh-qr-help/check.py
env -u NO_COLOR -u _TYPER_FORCE_DISABLE_TERMINAL \
  GITHUB_ACTIONS=true TERM=xterm-256color \
  uv run --no-sync pytest -q tests/test_dsh_qr.py
```

The bounded model independently constructs help labels by inserting only SGR
at every subset of glyph positions in one flag at a time. The expected decision
is determined from which flags the fixture contains, not from stripping or
searching the rendered output. All 6,144 cases pass (3,072 valid, 3,072 invalid),
and four flag lookalikes are rejected. The old raw check misses a split prefix;
the missing-second-flag control rejects a checker accepting only the first flag.

On Linux CPython 3.12.16, locked Typer 0.29.4 and Rich 15.0.0, the old assertion
failed with GitHub Actions styling, while the corrected help and option-forwarding
tests passed. This establishes the specific SGR-insensitive flag check for the
finite domain and actual CLI fixture; it does not implement a generic terminal
parser or test any real DeepSeek service. Native Windows is left to ordinary CI.
