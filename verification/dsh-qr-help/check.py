"""Bounded independent oracle for the test's ANSI-insensitive help assertion."""
from pathlib import Path
from runpy import run_path

check = run_path(
    str(Path(__file__).resolve().parents[2] / "tests" / "test_dsh_qr.py")
)["_help_has_qr_options"]

# Synthetic fixture metadata is outside the text passed to the assertion.
metadata = {"synthetic": True, "fixture": "dsh-qr-help-sgr"}
assert metadata["synthetic"] is True

names = ("--qr-style", "--show-link")
colors = ("\x1b[1;36m", "\x1b[0m", "\x1b[38;5;12m")


def decorate(label: str, mask: int) -> str:
    # Construction oracle: this inserts formatting only and never edits a glyph.
    return "".join(
        (colors[index % len(colors)] if mask & (1 << index) else "") + glyph
        for index, glyph in enumerate(label)
    )


counts = [0, 0]
for index, name in enumerate(names):
    other = names[1 - index]
    for mask in range(1 << len(name)):
        styled = decorate(name, mask)
        for present in (False, True):
            # Exactly one complete flag versus both: independent of regex behavior.
            text = f"Options: │ {styled} │" + (f" {other} " if present else "")
            assert check(text) is present, (index, mask, present)
            counts[present] += 1

for bad in ("--qr-styles --show-link", "x--qr-style --show-link",
            "---qr-style --show-link", "--qr-style --show-link-extra"):
    assert not check(bad), bad

split = "-\x1b[1m-\x1b[0mqr-style --show-link"
assert check(split)
assert not all(name in split for name in names), "old raw check must miss split prefix"
assert not check("--qr-style"), "would detect a mutant that drops the second flag"
print(f"PASS {sum(counts)} bounded cases ({counts[1]} valid, {counts[0]} invalid); "
      "4 lookalikes; 2 negative controls")
