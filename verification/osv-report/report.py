"""Check OSV v2 JSON receipts without exposing project/package names."""
import datetime as dt
import email.utils
import json
from pathlib import Path
import re
import sys
import tomllib
from urllib.parse import unquote, urlsplit
import zipfile
import zlib

ECOSYSTEM = {"uv.lock": "PyPI", "package-lock.json": "npm"}
MAX_AGE = dt.timedelta(days=7)
MAX_RECEIPT = 16 * 1024 * 1024
MAX_DB_EXPANDED = 2 * 1024**3
MAX_DB_MEMBERS = 250_000
MAX_ADVISORY = 16 * 1024 * 1024
PYPI_REGISTRY = "https://pypi.org/simple"
NPM_NAME = re.compile(r"(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+")
SEMVER = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?")
PYPI_NAME = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9_.-]*[a-zA-Z0-9])?")
PYPI_VERSION = re.compile(r"[0-9][0-9a-zA-Z.!+_-]*")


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


def database_accepted(headers, now, archive, ecosystem, *, max_members=MAX_DB_MEMBERS, max_size=MAX_DB_EXPANDED):
    if ecosystem not in ECOSYSTEM.values() or not recent_database(headers, now):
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
            identities = set()
            active = False
            for info in members:
                if info.is_dir():
                    continue
                with db.open(info) as stream:
                    if not info.filename.endswith(".json"):
                        # Still check member CRC, but do not retain non-JSON bytes.
                        while stream.read(64 * 1024):
                            pass
                        continue
                    if not 0 < info.file_size <= MAX_ADVISORY:
                        return False
                    raw = stream.read(MAX_ADVISORY + 1)
                    if len(raw) != info.file_size:
                        return False
                    advisory = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                                          parse_constant=_reject_constant)
                    key, usable = _advisory_envelope(advisory, ecosystem)
                    if key in identities:
                        return False
                    identities.add(key)
                    active |= usable
            return active
    except (OSError, ValueError, RuntimeError, OverflowError, zipfile.BadZipFile,
            NotImplementedError, EOFError, zlib.error):
        return False


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("invalid JSON constant")


# PEP 440 version spellings; unlike the lock guard, this accepts legacy
# separators, leading v, epoch, pre/post/dev releases, and local labels.
PYPI_ADVISORY_VERSION = re.compile(
    r"v?(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*"
    r"(?:[-_.]?(?:alpha|beta|preview|pre|rc|a|b|c)[-_.]?[0-9]*)?"
    r"(?:-[0-9]+|[-_.]?(?:post|rev|r)[-_.]?[0-9]*)?"
    r"(?:[-_.]?dev[-_.]?[0-9]*)?"
    r"(?:\+[a-z0-9]+(?:[-_.][a-z0-9]+)*)?",
    re.IGNORECASE | re.ASCII,
)


def _pypi_advisory_version(value):
    # Long or nonstandard legacy tags stay in the ZIP, but cannot establish
    # usable version evidence by themselves.
    value = value.strip()
    return len(value) <= 256 and PYPI_ADVISORY_VERSION.fullmatch(value) is not None


def _osv_timestamp(value):
    return (
        isinstance(value, str)
        and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value)
        and dt.datetime.fromisoformat(value).tzinfo is not None
    )


def _advisory_envelope(record, ecosystem):
    """Validate consumed field shapes and identify an active target record."""
    if (not isinstance(record, dict) or not isinstance(record.get("id"), str)
            or not record["id"].strip() or not _osv_timestamp(record.get("modified"))
            or any(key in record and not _osv_timestamp(record[key]) for key in ("published", "withdrawn"))):
        raise ValueError("malformed advisory identity")
    affected = record.get("affected", [])
    if not isinstance(affected, list):
        raise ValueError("malformed affected inventory")
    active = False
    for entry in affected:
        if not isinstance(entry, dict):
            raise ValueError("malformed affected entry")
        package = entry.get("package", {})
        if not isinstance(package, dict) or ("package" in entry and any(
            not isinstance(package.get(field), str) or not package[field].strip()
            for field in ("ecosystem", "name")
        )):
            raise ValueError("malformed affected package identity")
        versions, ranges = entry.get("versions", []), entry.get("ranges", [])
        if (not isinstance(versions, list)
                or any(not isinstance(version, str) or not version.strip() for version in versions)
                or not isinstance(ranges, list)):
            raise ValueError("malformed affected versions or ranges")
        target = package.get("ecosystem") == ecosystem
        is_pypi = target and ecosystem == "PyPI"
        if is_pypi:
            usable = any(_pypi_advisory_version(version) for version in versions)
        elif target and ecosystem == "npm":
            # The pinned matcher compares raw strings except for one lower-case
            # v prefix. The same grammar as the exact lock guard establishes
            # possible compatibility, not an actual match to our locked pairs.
            usable = any(SEMVER.fullmatch(version.removeprefix("v")) for version in versions)
        else:
            usable = False
        for span in ranges:
            if not isinstance(span, dict) or span.get("type") not in ("SEMVER", "ECOSYSTEM", "GIT"):
                raise ValueError("malformed affected range")
            events = span.get("events")
            if not isinstance(events, list) or not events:
                raise ValueError("missing affected range events")
            introduced = False
            usable_boundaries = True
            for point in events:
                if not isinstance(point, dict) or len(point) != 1:
                    raise ValueError("malformed affected range event")
                kind, value = next(iter(point.items()))
                if (kind not in ("introduced", "fixed", "last_affected", "limit")
                        or not isinstance(value, str) or not value.strip()):
                    raise ValueError("malformed affected range boundary")
                introduced |= kind == "introduced"
                if is_pypi and span["type"] != "GIT" and (kind, value) not in (
                    ("introduced", "0"), ("limit", "*"),
                ):
                    usable_boundaries &= _pypi_advisory_version(value)
            if not introduced:
                raise ValueError("missing introduced event")
            usable |= span["type"] in ("SEMVER", "ECOSYSTEM") and usable_boundaries
        # Mixed ecosystem records and repository-only GIT ranges are valid,
        # but neither a foreign package nor a GIT-only span proves lock coverage.
        active |= package.get("ecosystem") == ecosystem and usable and "withdrawn" not in record
    return record["id"], active


def _npm_inventory(data):
    root = json.loads(data, object_pairs_hook=_unique_object)
    if not isinstance(root, dict) or type(root.get("lockfileVersion")) is not int or root["lockfileVersion"] != 3:
        raise ValueError("unsupported npm lock format")
    rows = root.get("packages")
    if not isinstance(rows, dict) or not isinstance(rows.get(""), dict):
        raise ValueError("missing npm packages")
    pairs = set()
    for path, row in rows.items():
        if path == "":
            continue
        if not isinstance(row, dict) or row.get("link") or not path.startswith("node_modules/"):
            raise ValueError("unsupported npm package location or source")
        path_parts = path.removeprefix("node_modules/").split("/node_modules/")
        if any(not NPM_NAME.fullmatch(part) for part in path_parts):
            raise ValueError("invalid npm package path")
        name, version, resolved = row.get("name", path_parts[-1]), row.get("version"), row.get("resolved")
        if not all(isinstance(value, str) for value in (name, version, resolved)):
            raise ValueError("missing npm package identity")
        if not NPM_NAME.fullmatch(name) or not SEMVER.fullmatch(version):
            raise ValueError("non-exact npm package identity")
        url = urlsplit(resolved)
        tarball = f"/{name}/-/{name.rsplit('/', 1)[-1]}-{version}.tgz"
        if (url.scheme != "https" or url.netloc != "registry.npmjs.org" or url.query
                or url.fragment or unquote(url.path) != tarball):
            raise ValueError("unrecognized npm registry artifact")
        pairs.add((name, version))
    return pairs


def _pypi_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _uv_inventory(data):
    root = tomllib.loads(data)
    if type(root.get("version")) is not int or root["version"] != 1:
        raise ValueError("unsupported uv lock format")
    rows = root.get("package")
    if not isinstance(rows, list):
        raise ValueError("missing uv packages")
    pairs = set()
    has_root = False
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid uv package")
        name, version, source = row.get("name"), row.get("version"), row.get("source")
        if not isinstance(name, str) or not PYPI_NAME.fullmatch(name):
            raise ValueError("invalid uv package name")
        if not isinstance(version, str) or not PYPI_VERSION.fullmatch(version):
            raise ValueError("invalid exact uv version")
        if source in ({"editable": "."}, {"virtual": "."}):
            if has_root:
                raise ValueError("ambiguous local root package")
            has_root = True
            continue  # Repository code is not an artifact from PyPI.
        if source != {"registry": PYPI_REGISTRY}:
            raise ValueError("unsupported uv source")
        pairs.add((_pypi_name(name), version))
    return pairs


def expected_inventory(manifest, raw):
    if not 0 < len(raw) <= MAX_RECEIPT:
        raise ValueError("empty or oversized lock")
    data = raw.decode("utf-8")
    if manifest == "uv.lock":
        pairs = _uv_inventory(data)
    elif manifest == "package-lock.json":
        pairs = _npm_inventory(data)
    else:
        raise ValueError("unknown lockfile")
    if not pairs:
        raise ValueError("no registry package pairs")
    return pairs


def scanner_manifest(manifest, raw):
    expected = expected_inventory(manifest, raw)
    if manifest == "package-lock.json":
        return raw
    # The pinned extractor treats an editable root as a PyPI package. Project
    # exactly the official-registry pins, retaining both versions of any
    # package resolved under different platform or Python markers.
    rows = ['version = 1\n']
    for name, version in sorted(expected):
        rows.append(f'\n[[package]]\nname = "{name}"\nversion = "{version}"\n'
                    f'source = {{ registry = "{PYPI_REGISTRY}" }}\n')
    return "".join(rows).encode("utf-8")


def bounded_read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_RECEIPT + 1)
    if not 0 < len(raw) <= MAX_RECEIPT:
        raise ValueError("empty or oversized input")
    return raw


def classify(manifest, code, payload, expected):
    ecosystem = ECOSYSTEM.get(manifest)
    if ecosystem is None or not expected or type(code) is not int or code not in (0, 1) or not isinstance(payload, dict):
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
    actual = set()
    vulnerable = False
    for entry in pkgs:
        if not isinstance(entry, dict) or not isinstance(entry.get("package"), dict):
            return "NOT SCANNED"
        metadata = entry["package"]
        if metadata.get("ecosystem") != ecosystem or not all(
            isinstance(metadata.get(key), str) and metadata[key].strip() for key in ("name", "version")
        ):
            return "NOT SCANNED"
        name, version = metadata["name"], metadata["version"]
        if ecosystem == "PyPI":
            if not PYPI_NAME.fullmatch(name):
                return "NOT SCANNED"
            name = _pypi_name(name)
        actual.add((name, version))
        advisories = entry.get("vulnerabilities", [])
        if not isinstance(advisories, list) or any(
            not isinstance(v, dict) or not isinstance(v.get("id"), str) or not v["id"].strip()
            for v in advisories
        ):
            return "NOT SCANNED"
        vulnerable |= bool(advisories)
    if actual != expected:
        return "NOT SCANNED"
    return {(0, False): "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)", (1, True): "FINDINGS"}.get(
        (code, vulnerable), "NOT SCANNED"
    )


def verdict_exit(result):
    # A complete inventory report alone cannot prove advisory matching coverage.
    return 0 if result == "FINDINGS" else 2


def main(args):
    if len(args) == 4 and args[0] == "db":
        try:
            accepted = database_accepted(
                Path(args[1]).read_text(), dt.datetime.now(dt.timezone.utc), Path(args[2]), args[3]
            )
        except (OSError, UnicodeError):
            accepted = False
        return 0 if accepted else 2
    if len(args) == 3 and args[0] == "prepare":
        try:
            source, target = map(Path, args[1:])
            if source.name != target.name:
                raise ValueError("manifest filename changed")
            target.write_bytes(scanner_manifest(source.name, bounded_read(source)))
        except (OSError, UnicodeError, ValueError, RecursionError):
            return 2
        return 0
    manifest, status, report, stderr, lock = args
    try:
        if Path(stderr).stat().st_size:
            raise ValueError("scanner diagnostics")
        expected = expected_inventory(manifest, bounded_read(lock))
        payload = json.loads(bounded_read(report), object_pairs_hook=_unique_object)
        result = classify(manifest, int(status), payload, expected)
    except (OSError, UnicodeError, ValueError, RecursionError):
        result = "NOT SCANNED"
    # Only consumer-tested, fixed state labels are emitted; never raw diagnostics.
    print(result)
    return verdict_exit(result)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
