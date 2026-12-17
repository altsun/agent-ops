"""Check OSV v2 JSON receipts without exposing project/package names."""
import datetime as dt
import email.utils
import json
from pathlib import Path
import sys
import zipfile
import zlib

ECOSYSTEM = {"uv.lock": "PyPI", "package-lock.json": "npm"}
MAX_AGE = dt.timedelta(days=7)
MAX_RECEIPT = 16 * 1024 * 1024
MAX_DB_EXPANDED = 2 * 1024**3
MAX_DB_MEMBERS = 250_000


def recent_database(headers, now):
    # The caller obtains headers via one successful HTTPS GET with no redirects.
    # Last-Modified measures publisher freshness; download time alone does not.
    values = [
        line.split(":", 1)[1].strip()
        for line in headers.splitlines()
        if line.lower().startswith("last-modified:")
    ]
    if len(values) != 1:
        return False
    try:
        updated = email.utils.parsedate_to_datetime(values[0])
        return updated.tzinfo is not None and dt.timedelta() <= now - updated <= MAX_AGE
    except (TypeError, ValueError, OverflowError):
        return False


def database_accepted(headers, now, archive, *, max_members=MAX_DB_MEMBERS, max_size=MAX_DB_EXPANDED):
    if not recent_database(headers, now):
        return False
    try:
        with zipfile.ZipFile(archive) as db:
            members = db.infolist()
            if not members or len(members) > max_members:
                return False
            if sum(info.file_size for info in members) > max_size:
                return False
            if len({info.filename for info in members}) != len(members):
                return False
            if not any(not info.is_dir() and info.file_size for info in members):
                return False
            # Reads each member through to EOF to verify its CRC, without extracting files.
            return db.testzip() is None
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError, EOFError, zlib.error):
        return False


def classify(manifest, code, payload):
    ecosystem = ECOSYSTEM.get(manifest)
    if ecosystem is None or code not in (0, 1) or not isinstance(payload, dict):
        return "NOT SCANNED"
    if payload.get("errors"):
        return "NOT SCANNED"
    rows = payload.get("results")
    if not isinstance(rows, list) or len(rows) != 1:
        return "NOT SCANNED"
    row = rows[0]
    if not isinstance(row, dict):
        return "NOT SCANNED"
    source = row.get("source")
    if (not isinstance(source, dict) or
            source.get("path") not in (manifest, "./" + manifest, "/locks/" + manifest)):
        return "NOT SCANNED"
    pkgs = row.get("packages")
    if not isinstance(pkgs, list) or not pkgs:
        return "NOT SCANNED"
    vulnerable = False
    for entry in pkgs:
        if not isinstance(entry, dict) or not isinstance(entry.get("package"), dict):
            return "NOT SCANNED"
        metadata = entry["package"]
        if metadata.get("ecosystem") != ecosystem or not all(
            isinstance(metadata.get(key), str) and metadata[key].strip() for key in ("name", "version")
        ):
            return "NOT SCANNED"
        advisories = entry.get("vulnerabilities", [])
        if not isinstance(advisories, list) or any(
            not isinstance(v, dict) or not isinstance(v.get("id"), str) or not v["id"].strip()
            for v in advisories
        ):
            return "NOT SCANNED"
        vulnerable |= bool(advisories)
    return {(0, False): "NO KNOWN FINDINGS", (1, True): "FINDINGS"}.get(
        (code, vulnerable), "NOT SCANNED"
    )


def main(args):
    if len(args) == 3 and args[0] == "db":
        try:
            accepted = database_accepted(
                Path(args[1]).read_text(), dt.datetime.now(dt.timezone.utc), Path(args[2])
            )
        except (OSError, UnicodeError):
            accepted = False
        return 0 if accepted else 2
    manifest, status, report, stderr = args
    try:
        receipt = Path(report)
        if not (0 < receipt.stat().st_size <= MAX_RECEIPT) or Path(stderr).stat().st_size:
            raise ValueError("absent/oversized report or scanner diagnostics")
        result = classify(manifest, int(status), json.loads(receipt.read_text()))
    except (OSError, UnicodeError, ValueError, RecursionError):
        result = "NOT SCANNED"
    # Only consumer-tested, fixed state labels are emitted; never raw diagnostics.
    print(result)
    return 2 if result == "NOT SCANNED" else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
