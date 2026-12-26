"""Replay the delivered-artifact checksum contract on byte-preserved files."""

import hashlib
import re
from pathlib import Path

NAMES = (
    "Preview-SharedVerification.ps1",
    "preview_shared_verification.py",
    "test_preview.py",
    "README.md",
    "VERIFICATION.md",
    "verification-results.txt",
    "test_review_followup.py",
    "REVIEW-FOLLOWUP-71.md",
    "review-followup-71-results.txt",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify(manifest: bytes, payloads: dict[str, bytes]) -> None:
    require(tuple(payloads) == NAMES, "payload inventory mismatch")
    require(manifest.endswith(b"\n"), "missing terminal LF")
    rows = manifest[:-1].split(b"\n")
    require(len(rows) == len(NAMES), "manifest inventory mismatch")
    for name, row in zip(NAMES, rows, strict=True):
        digest = hashlib.sha256(payloads[name]).hexdigest().encode("ascii")
        require(re.fullmatch(rb"[0-9a-f]{64}  [A-Za-z0-9_.-]+", row) is not None, "syntax")
        require(row == digest + b"  " + name.encode("ascii"), f"checksum or identity: {name}")


def denied(manifest: bytes, payloads: dict[str, bytes]) -> None:
    try:
        verify(manifest, payloads)
    except ValueError:
        return
    raise RuntimeError("negative control admitted")


def main() -> None:
    root = Path(__file__).resolve().parent
    payloads = {name: (root / name).read_bytes() for name in NAMES}
    manifest = (root / "SHA256SUMS.txt").read_bytes()
    verify(manifest, payloads)
    rows = manifest[:-1].split(b"\n")
    for i, name in enumerate(NAMES):
        bad_rows = rows.copy()
        bad_rows[i] = (b"1" if rows[i][:1] == b"0" else b"0") + rows[i][1:]
        denied(b"\n".join(bad_rows) + b"\n", payloads)
        bad_files = payloads.copy()
        bad_files[name] += b"\x00"
        denied(manifest, bad_files)

    denied(b"\n".join(rows[:-1]) + b"\n", payloads)
    denied(b"\n".join(rows[:-1] + [rows[0]]) + b"\n", payloads)
    denied(manifest + rows[0] + b"\n", payloads)
    denied(manifest[:-1], payloads)
    denied(manifest.replace(b"  ", b" ", 1), payloads)
    denied(
        manifest.replace(
            b"6e73d493c562d4f24533d25b1e1eecc832ddc765dfbd02aaba1f670d680569cf  test_preview.py",
            b"fd0ce065d3443e4a4d4e5e7eb438729476cdc59dd0b6d71db8ff10c9906f6cb7  test_preview.py",
            1,
        ),
        payloads,
    )
    print("9 delivered checksums; 24 negative controls rejected")


if __name__ == "__main__":
    main()
