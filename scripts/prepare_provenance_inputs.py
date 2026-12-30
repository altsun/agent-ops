"""Materialize trusted provenance inputs supplied out-of-band by the owner.

Repository variables hold base64-encoded public allowed-signers and authenticated
provenance-record bytes. Missing, empty or malformed values fail closed before
the release gate runs. No secrets or private keys are read or written.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import os
import sys
from pathlib import Path

from release_package import ReleaseError, require


def decode(value: str, code: str) -> bytes:
    require(bool(value.strip()), code)
    try:
        data = base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error) as error:
        raise ReleaseError(code) from error
    require(bool(data), code)
    return data


def materialize(output_dir: Path, signers_b64: str, record_b64: str) -> tuple[Path, Path]:
    signers = decode(signers_b64, "missing_or_invalid_allowed_signers")
    record = decode(record_b64, "missing_or_invalid_provenance_record")
    output_dir.mkdir(parents=True, exist_ok=True)
    signers_path = output_dir / "allowed_signers"
    record_path = output_dir / "provenance.json"
    for path, data in ((signers_path, signers), (record_path, record)):
        temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            with temp.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()
    return signers_path, record_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        materialize(
            args.output_dir,
            os.environ.get("RELEASE_ALLOWED_SIGNERS_B64", ""),
            os.environ.get("RELEASE_PROVENANCE_RECORD_B64", ""),
        )
    except ReleaseError as error:
        print(f"Rejected: {error.code}", file=sys.stderr)
        return 1
    print("Trusted provenance inputs materialized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
