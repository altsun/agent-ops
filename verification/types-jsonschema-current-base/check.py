"""One-time current-base lock and type-stub compatibility receipt (L2)."""
import argparse
import copy
import hashlib
import inspect
import itertools
import json
import os
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[2]
NAME = "types-jsonschema"
OLD = "4.26.0.20261220"
VERSION = "4.26.0.20261224"
LOCK = "e7abc9253edefbf9c4cb1304e41a42ebc0a4d5b19cc12730e23ab3349e39f861"
OTHERS = "bfb4ff2bdad1db1ad00575128b8c0cb04ed301331d247a98da02ac6ea7c645cd"
# Literal independent identities from the original signed Dependabot diff.
SDIST = {
    "url": "https://files.pythonhosted.org/packages/45/fe/a0ab19f7235ffc9ccc2b80bfe10f100462e15ca4fbc66c823a78b5cf2015/types_jsonschema-4.26.0.20261224.tar.gz",
    "hash": "sha256:321740e318035b9321dd2eeff88e4314c1c8ccedcc7f339f6012394eefe5462f",
    "size": 17088, "upload-time": "2026-12-24T07:59:28.472Z",
}
WHEEL = {
    "url": "https://files.pythonhosted.org/packages/1e/c5/01fcbd00777c3c1dd215c246c029346d1e6857ac9832aee43349520a5002/types_jsonschema-4.26.0.20261224-py3-none-any.whl",
    "hash": "sha256:faaa88682c9d07540199c5b20f1ebeab11e826e3aa4448c8963c3b386929947a",
    "size": 16197, "upload-time": "2026-12-24T07:59:27.338Z",
}


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def non_target_digest(data):
    other = {k: v for k, v in data.items() if k != "package"}
    other["package"] = [p for p in data["package"] if p["name"] != NAME]
    return sha(json.dumps(other, sort_keys=True, ensure_ascii=True,
                          allow_nan=False, separators=(",", ":")).encode("ascii"))


def decision(data):
    rows = [row for row in data["package"] if row["name"] == NAME]
    if len(rows) != 1:
        return "count"
    target = rows[0]
    if target.get("version") != VERSION:
        return "version"
    identity = {k: v for k, v in target.items() if k not in {"version", "sdist", "wheels"}}
    if identity != {"name": NAME, "source": {"registry": "https://pypi.org/simple"}, "dependencies": [{"name": "referencing"}]}:
        return "identity"
    if target.get("sdist") != SDIST or target.get("wheels") != [WHEEL]:
        return "artifact"
    if non_target_digest(data) != OTHERS:
        return "non-target"
    return "PASS"


def parse(raw):
    if b"\r" in raw:
        require(raw.count(b"\r") == raw.count(b"\n") == raw.count(b"\r\n"),
                "mixed-newline")
        raw = raw.replace(b"\r\n", b"\n")
    require(sha(raw) == LOCK, "lock-bytes")
    return tomllib.loads(raw.decode("utf-8"))


def model(raw, data):
    reasons = ["count", "version", "identity", "artifact", "non-target"]
    anchors = [
        "if len(rows) != 1:",
        'if target.get("version") != VERSION:',
        'if identity != {"name": NAME, "source": {"registry": "https://pypi.org/simple"}, "dependencies": [{"name": "referencing"}]}:',
        'if target.get("sdist") != SDIST or target.get("wheels") != [WHEEL]:',
        "if non_target_digest(data) != OTHERS:",
    ]
    witnesses = {}
    fp = fn = admits = 0
    # Independent oracle: each bit denotes one intentionally corrupted dimension
    # of the otherwise exact signed proposal; only zero corruptions is allowed.
    for bits in itertools.product((False, True), repeat=5):
        sample = copy.deepcopy(data)
        target = next(row for row in sample["package"] if row["name"] == NAME)
        if bits[0]:
            sample["package"].append(copy.deepcopy(target))
        if bits[1]:
            target["version"] = OLD
        if bits[2]:
            target["dependencies"].append({"name": "synthetic-unapproved"})
        if bits[3]:
            target["wheels"][0]["hash"] = "sha256:" + "0" * 64
        if bits[4]:
            sample["revision"] = -999
        expected = not any(bits)
        actual = decision(sample)
        admits += actual == "PASS"
        fp += actual == "PASS" and not expected
        fn += actual != "PASS" and expected
        if sum(bits) == 1:
            i = bits.index(True)
            require(actual == reasons[i], "reason mismatch")
            witnesses[i] = sample
    require((admits, fp, fn) == (1, 0, 0), "oracle mismatch")
    source = inspect.getsource(decision)
    for i, anchor in enumerate(anchors):
        require(source.count(anchor) == 1, "mutant anchor")
        scope = dict(globals())
        exec(compile(source.replace(anchor, "if False:", 1), "<mutant>", "exec"), scope)
        require(scope["decision"](data) == "PASS" and
                scope["decision"](witnesses[i]) == "PASS", "mutation witness survived")
    normalized = raw.replace(b"\r\n", b"\n")
    require(parse(normalized.replace(b"\n", b"\r\n")) == data, "CRLF parity")
    for changed, reason in ((normalized + b"\n", "lock-bytes"),
                            (normalized.replace(b"\n", b"\r\n", 1), "mixed-newline")):
        try:
            parse(changed)
        except SystemExit as error:
            require(str(error) == reason, "raw negative reason")
        else:
            raise SystemExit("raw mutation accepted")
    return {"worlds": 32, "admits": admits, "FP": fp, "FN": fn,
            "reason_negatives": 7, "CRLF_positive": 1, "mutants_killed": 5}


def typing_controls(expected_version):
    from importlib.metadata import version
    from mypy import api
    require(version(NAME) == expected_version, "wrong installed stub version")
    # The standalone -c program must not inherit the repo configuration's files list.
    # Full project mypy is run separately with its normal configuration.
    common = ["--config-file=", "--strict", "--no-incremental", "--cache-dir",
              os.devnull, "--show-error-codes"]
    # Public jsonschema validator contract, common to both versions.
    positive = (
        "from jsonschema import Draft202012Validator\n"
        "from typing import assert_type\n"
        "schema = {'type': 'string'}\n"
        "assert_type(Draft202012Validator.check_schema(schema), None)\n"
        "validator = Draft202012Validator(schema)\n"
        "assert_type(validator.is_valid('x'), bool)\n"
        "assert_type(validator.validate('x'), None)\n"
    )
    stdout, stderr, status = api.run([*common, "-c", positive])
    require(status == 0 and not stderr, "positive typing contract failed")
    negative = "from jsonschema import Draft202012Validator\nDraft202012Validator(42)\n"
    stdout, stderr, status = api.run([*common, "-c", negative])
    require(status == 1 and not stderr and "[arg-type]" in stdout,
            "invalid schema typing control mismatch")
    # Independent known-answer change witness: the old exact stub declares
    # Generator[Incomplete] (Any), the new wheel Generator[ValidationError].
    changed = (
        "from jsonschema import Draft202012Validator\n"
        "from jsonschema.exceptions import ValidationError\n"
        "from typing import assert_type\n"
        "validator = Draft202012Validator({'type': 'string'})\n"
        "assert_type(next(validator.iter_errors(7)), ValidationError)\n"
    )
    stdout, stderr, status = api.run([*common, "-c", changed])
    if expected_version == OLD:
        require(status == 1 and not stderr and "[assert-type]" in stdout and
                'Expression is of type "Any", not "ValidationError"' in stdout,
                "old-stub witness mismatch")
    else:
        require(status == 0 and not stderr, "new typed-error witness mismatch")
    return {"typing_version": expected_version, "typing_controls": 5, "typed_error_witness": "OLD_ANY" if expected_version == OLD else "NEW_VALIDATION_ERROR", "provider_calls": 0}


def installed_identity(data, wheel_path):
    import sys
    import zipfile
    from importlib.metadata import distribution, distributions
    from packaging.utils import canonicalize_name
    from agentops import cli

    require(sys.platform == "win32", "installed-set receipt covers Windows only")
    expected = {p["name"]: p["version"] for p in data["package"]
                if p["name"] not in {"cffi", "cryptography", "jeepney", "pycparser", "secretstorage"}}
    actual = {canonicalize_name(d.metadata["Name"]): d.version for d in distributions()}
    require(len(actual) == 60 and actual == expected, "Windows installed-set mismatch")
    dist = distribution(NAME)
    require(dist.read_text("direct_url.json") is None, "stub is not registry-origin installed")
    require(Path(cli.__file__).resolve() == ROOT / "src/agentops/cli.py",
            "editable source mismatch")
    receipt = {"installed": len(actual), "mapping_sha256": sha(json.dumps(
        actual, sort_keys=True, separators=(",", ":")).encode()),
        "registry_origin": True, "source_exact": True}
    if wheel_path is not None:
        blob = wheel_path.read_bytes()
        require(len(blob) == WHEEL["size"] and "sha256:" + sha(blob) == WHEEL["hash"],
                "wheel bytes mismatch")
        import io
        count = 0
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for item in archive.infolist():
                if item.filename.startswith("jsonschema-stubs/") and not item.is_dir():
                    require(Path(dist.locate_file(item.filename)).read_bytes() == archive.read(item),
                            "installed stub bytes mismatch")
                    count += 1
        require(count == 13, "stub file count mismatch")
        receipt["wheel_stub_files_byte_equal"] = count
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--wheel", type=Path)
    args = parser.parse_args()
    require(not (args.runtime and args.baseline), "choose one runtime scope")
    require(args.wheel is None or args.runtime, "wheel comparison requires runtime")
    raw = (ROOT / "uv.lock").read_bytes()
    data = parse(raw)
    require(len(data["package"]) == 65 and decision(data) == "PASS", "lock projection")
    result = model(raw, data)
    if args.runtime:
        result.update(installed_identity(data, args.wheel))
    if args.runtime or args.baseline:
        result.update(typing_controls(VERSION if args.runtime else OLD))
        result["current_runtime"] = "PASS" if args.runtime else "NOT RUN (baseline only)"
    else:
        result["current_runtime"] = "NOT RUN"
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
