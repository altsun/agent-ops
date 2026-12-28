"""Verify the exact revised #147 deliverable, separate from historical receipts."""
import hashlib
from pathlib import Path

NAMES = (
    "Preview-SharedVerification.ps1", "preview_shared_verification.py",
    "test_preview.py", "test_reviewer_revision.py", "README.md",
    "REVIEWER-REVISION-147.md", "check_reviewer_delivery.py",
)


def verify(payloads, manifest):
    expected = b"".join(hashlib.sha256(payloads[name]).hexdigest().encode()
                        + b"  " + name.encode() + b"\n" for name in NAMES)
    if tuple(payloads) != NAMES or manifest != expected:
        raise ValueError("delivery identity mismatch")


def main():
    root = Path(__file__).resolve().parent
    payloads = {name: (root / name).read_bytes() for name in NAMES}
    manifest = (root / "SHA256SUMS-147.txt").read_bytes()
    verify(payloads, manifest)
    negatives = 0
    for name in NAMES:
        changed = dict(payloads)
        changed[name] += b"\x00"
        try:
            verify(changed, manifest)
        except ValueError:
            negatives += 1
        else:
            raise RuntimeError("changed payload admitted")
    for altered in (manifest[:-1], manifest + manifest.splitlines()[0]+b"\n",
                    b"\n".join(reversed(manifest.splitlines()))+b"\n"):
        try:
            verify(payloads, altered)
        except ValueError:
            negatives += 1
        else:
            raise RuntimeError("changed manifest admitted")
    print(f"PASS {len(NAMES)} exact revised payloads, {negatives} negative controls")


if __name__ == "__main__":
    main()
