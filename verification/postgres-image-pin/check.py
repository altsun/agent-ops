"""Change-specific PostgreSQL image pin and non-image semantic equivalence."""
import hashlib
import inspect
import itertools
import json
import subprocess
from pathlib import Path

import yaml

IMAGE = ("postgres:17.12-bookworm@sha256:"
         "b05ed042e6779f57c6a9b67eb475035c254a7ac8b6dfb1280491aa5bd83da3b8")
INDEX = "b05ed042e6779f57c6a9b67eb475035c254a7ac8b6dfb1280491aa5bd83da3b8"
BASELINE = {
    "compose": "4a6a771be8f0ab206801264309d63cc1b11987ad083a9965a4a6f30e1c09d9ab",
    "ci": "9e75b8c55b76e5c8a740bb2ac7de66d2cd70d67581c6d51ee364d041e94fdaf9",
}
AMD64 = "sha256:c971265bf9c7e0a53d124a8d1d08ec8ced4d51476eba8ae119301a925f8b83f5"
ARM64 = "sha256:b8c48310284a3933076303c9dec9aaab124e08ffd58d974a6241487a8860f23f"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


class UniqueLoader(yaml.BaseLoader):
    """Keep strings as strings and reject ambiguous mapping keys."""

    def construct_mapping(self, node, deep=False):
        result = {}
        for key, value in self.construct_pairs(node, deep=deep):
            require(isinstance(key, str) and key not in result, "duplicate or invalid YAML key")
            result[key] = value
        return result


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def evaluate(compose, ci, raw):
    c = yaml.load(compose, Loader=UniqueLoader)
    w = yaml.load(ci, Loader=UniqueLoader)
    cs = c["services"]["postgres"]
    ws = w["jobs"]["api-database"]["services"]["postgres"]
    require(cs["image"] == IMAGE, "compose pin")
    require(ws["image"] == IMAGE, "CI pin")
    cs["image"] = "__IMAGE__"
    ws["image"] = "__IMAGE__"
    for kind, value in (("compose", c), ("ci", w)):
        blob = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        require(hashlib.sha256(blob).hexdigest() == BASELINE[kind], "non-image drift")
    require(hashlib.sha256(raw).hexdigest() == INDEX, "OCI index digest")
    index = json.loads(raw, object_pairs_hook=unique_pairs)
    require(index["mediaType"] == "application/vnd.oci.image.index.v1+json", "OCI index type")
    platforms = {}
    for descriptor in index["manifests"]:
        p = descriptor["platform"]
        if p["os"] == "unknown":
            continue
        key = (p["os"], p["architecture"], p.get("variant"))
        require(key not in platforms, "duplicate platform")
        platforms[key] = descriptor["digest"]
    require(platforms.get(("linux", "amd64", None)) == AMD64, "amd64 descriptor")
    require(platforms.get(("linux", "arm64", "v8")) == ARM64, "arm64 descriptor")
    return True


def accepted(candidate, compose, ci, raw):
    try:
        return candidate(compose, ci, raw) is True
    except (ValueError, KeyError, TypeError, RecursionError, yaml.YAMLError):
        return False


def worlds(candidate, compose, ci, raw):
    total = good = bad = mismatches = 0
    for flags in itertools.product((False, True), repeat=5):
        c_pin, w_pin, c_shape, w_shape, provenance = flags
        c = compose if c_pin else compose.replace(IMAGE.encode(), b"postgres:17.4", 1)
        w = ci if w_pin else ci.replace(IMAGE.encode(), b"postgres:17.12-bookworm", 1)
        if not c_shape:
            c = c.replace(b"127.0.0.1:55432:5432", b"127.0.0.1:55433:5432", 1)
        if not w_shape:
            w = w.replace(b"127.0.0.1:55432", b"127.0.0.1:55433", 1)
        observed = accepted(candidate, c, w, raw if provenance else raw + b" ")
        # Independent Cartesian-product oracle: all five independently required
        # facts are true in exactly one world.
        expected = all(flags)
        good += int(expected)
        bad += int(not expected)
        mismatches += int(observed != expected)
        total += 1
    return dict(cases=total, expected_accept=good, expected_refuse=bad, mismatches=mismatches)


def main():
    root = Path(__file__).resolve().parents[2]
    compose = (root / "deploy/compose.yaml").read_bytes()
    # Historical pin admission proof; current CI mapping has its own
    # successor verifier in verification/postgres-ci-port/.
    ci = subprocess.check_output(["git", "-C", str(root), "show",
                                  "3a26a29ac3bde09f2fa537417e0499c691eb30a1:.github/workflows/ci.yml"])
    raw = (Path(__file__).resolve().parent / "index.json").read_bytes()
    require(compose.count(b"127.0.0.1:55432:5432") == 1, "missing compose control anchor")
    require(ci.count(b"127.0.0.1:55432") == 1, "missing CI control anchor")
    result = worlds(evaluate, compose, ci, raw)
    require(result == dict(cases=32, expected_accept=1, expected_refuse=31, mismatches=0),
            "candidate or oracle mismatch")
    old_version = compose.replace(IMAGE.encode(), ("postgres:17.4@sha256:" + INDEX).encode())
    require(not accepted(evaluate, old_version, ci, raw), "version control")
    child = compose.replace(IMAGE.encode(), ("postgres:17.12-bookworm@" + AMD64).encode())
    require(not accepted(evaluate, child, ci, raw), "single-platform descriptor control")
    # Duplicate an actual key; even identical-valued duplicates are ambiguous.
    duplicate = compose.replace(b"    image: ",
                                b"    image: " + IMAGE.encode() + b"\n    image: ", 1)
    require(not accepted(evaluate, duplicate, ci, raw), "duplicate mapping control")
    source = inspect.getsource(evaluate)
    mutants = {}
    for name, anchor in (
        ("compose_pin", 'require(cs["image"] == IMAGE, "compose pin")'),
        ("ci_pin", 'require(ws["image"] == IMAGE, "CI pin")'),
        ("non_image_shape",
         'require(hashlib.sha256(blob).hexdigest() == BASELINE[kind], "non-image drift")'),
        ("index_digest", 'require(hashlib.sha256(raw).hexdigest() == INDEX, "OCI index digest")'),
    ):
        require(source.count(anchor) == 1, "mutation anchor")
        ns = dict(globals())
        exec(compile(source.replace(anchor, "require(True, 'synthetic mutant')"), name, "exec"), ns)
        mutants[name] = worlds(ns["evaluate"], compose, ci, raw)["mismatches"]
    require(all(mutants.values()), "mutation survived")
    print(json.dumps({"worlds": result, "mutants": mutants, "extra_negative_controls": 3,
                      "index_sha256": INDEX, "base_semantic_hashes": BASELINE}, sort_keys=True))


if __name__ == "__main__":
    main()
