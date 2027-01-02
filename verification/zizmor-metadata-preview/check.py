"""Finite fictional metadata contract only. No scanner, IO adapter or authority."""
from itertools import product
from pathlib import Path

REGISTRY = "c6bfc9adba9e3d454c9653dd48d4fe92cf2241d7"
RELEASE = 502865634
COMMIT = "f5ced1a65273421fd535a4d5ff03e963f16b0747"
ARTIFACTS = {
    "linux-x86_64": (966938639, 10230636, "00033f081cb32597a3b65c1eb127d463fa2ea3a568ff3f0c0a0b7eeb4c0fed50"),
    "windows-x86_64": (966938651, 9261953, "c80588cb3a9e2babd751f8eb0af2952b1e678b663ad35b0e75a67042514b76ba"),
}
# Fictional identity strings, not cryptographic proofs or actual source paths.
FIELDS = {
    "registry": REGISTRY, "scanner": "zizmor", "release": RELEASE,
    "version": "1.34.0", "commit": COMMIT, "license": "MIT",
    "immutable": True, "attestation_metadata_count": 2,
    "fixture_schema": "FICTIONAL_METADATA_ONLY",
    "artifact_bytes": "SYNTHETIC_MATCH",
    "signer_receipt": "SYNTHETIC_MATCH",
    "rules_receipt": "SYNTHETIC_MATCH",
    "scope_census": "SYNTHETIC_COMPLETE_CURRENT_REGULAR_FILES",
    "revision": "fixture-current",
    "network": False, "autofix": False, "token": False,
    "output": "JSON", "status": "SYNTHETIC_COMPLETE",
    "diagnostics": 0, "cost_class": "LOCAL_FIXTURE",
}
HOLD = ("HOLD", "NO_AUTHORITY")
CONSISTENT = ("FIXTURE_CONSISTENT", "NO_AUTHORITY")


def evaluate(record):
    """Pure comparison of fictional strings. Never grants real admission."""
    if type(record) is not dict or set(record) != set(FIELDS) | {"platform", "asset"}:
        return HOLD
    for key, expected in FIELDS.items():
        if type(record[key]) is not type(expected) or record[key] != expected:
            return HOLD
    platform = record["platform"]
    if type(platform) is not str or platform not in ARTIFACTS:
        return HOLD
    asset = record["asset"]
    if type(asset) is not tuple or len(asset) != 3:
        return HOLD
    if any(type(a) is not type(b) for a, b in zip(asset, ARTIFACTS[platform])):
        return HOLD
    if asset != ARTIFACTS[platform]:
        return HOLD
    return CONSISTENT


def fixture(platform):
    return dict(FIELDS, platform=platform, asset=ARTIFACTS[platform])


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


# Oracle: exactly the 0-mask is the independently declared known-valid
# case; every nonzero mask contains at least one independent contradiction.
# Tests are not generated from evaluate() results.
INTERVENTIONS = (
    ("registry", "wrong"), ("release", 0), ("commit", "wrong"),
    ("attestation_metadata_count", 0), ("artifact_bytes", "UNKNOWN"),
    ("signer_receipt", "UNKNOWN"), ("rules_receipt", "UNKNOWN"),
    ("scope_census", "PARTIAL"), ("revision", "fixture-stale"),
    ("network", True), ("token", True), ("status", "SKIPPED"),
)


def worlds(check):
    fp = fn = consistent = total = 0
    for platform in ("windows-x86_64", "linux-x86_64"):
        for bits in product((0, 1), repeat=len(INTERVENTIONS)):
            candidate = fixture(platform)
            for bit, (key, wrong) in zip(bits, INTERVENTIONS):
                if bit:
                    candidate[key] = wrong
            expected = not any(bits)
            observed = check(candidate)
            require(observed[1] == "NO_AUTHORITY", "authority")
            actual = observed == CONSISTENT
            fp += actual and not expected
            fn += expected and not actual
            consistent += actual
            total += 1
    return total, consistent, fp, fn


def main():
    require(worlds(evaluate) == (8192, 2, 0, 0), "finite oracle")
    valid = fixture("linux-x86_64")
    negatives = (
        dict(valid, release=True), dict(valid, immutable=1),
        dict(valid, platform="windows-x86_64"), dict(valid, platform=[]),
        dict(valid, asset=list(valid["asset"])), dict(valid, asset=(0, 1, "wrong")),
        dict(valid, output="TEXT"), dict(valid, diagnostics=False),
        dict(valid, diagnostics=1), dict(valid, cost_class="UNKNOWN"),
        dict(valid, autofix=True), dict(valid, extra="unexpected"),
        {key: value for key, value in valid.items() if key != "scope_census"},
        dict(valid, fixture_schema="REAL"),
    )
    for index, row in enumerate(negatives):
        require(evaluate(row) == HOLD, f"negative {index}")
    require(evaluate(valid) == CONSISTENT, "positive")
    # Source omission controls target actual predicates, executed only in a
    # fictional model namespace. No external code or content is executed.
    source = Path(__file__).read_text(encoding="utf-8")
    for key, wrong in INTERVENTIONS:
        target = 'if type(record[key]) is not type(expected) or record[key] != expected:'
        replacement = f'if key != {key!r} and (type(record[key]) is not type(expected) or record[key] != expected):'
        require(source.count(target) == 2, "mutation anchor")  # predicate and literal
        altered = source.replace(target, replacement, 1)
        env = {"__name__": "fictional_mutant"}
        exec(compile(altered, "<fictional-mutant>", "exec"), env)
        require(env["evaluate"](dict(valid, **{key: wrong})) == CONSISTENT, "omission witness")
    print("worlds=8192 fictional_consistent=2 FP=0 FN=0 negatives=14 omissions=12")
    print("Actual enrollment=HOLD; actual artifact/signer/rules/runtime NOT RUN; authority=NONE")


if __name__ == "__main__":
    main()
