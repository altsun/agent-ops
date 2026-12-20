"""Offline supplemental review controls; never inspect or modify real projects."""
import argparse
import hashlib
import importlib.util
import itertools
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent


def load_helper(path):
    spec = importlib.util.spec_from_file_location("preview_under_test", path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def tokenize(raw):
    """Independent reference: scan logical newline tokens, consuming CRLF once."""
    tokens = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\r":
            tokens.append("\n")
            i += 2 if i + 1 < len(raw) and raw[i + 1] == "\n" else 1
        else:
            tokens.append(ch)
            i += 1
    return tokens


def contains_tokens(tokens, pattern):
    expected = list(pattern)
    return bool(expected) and any(
        all(tokens[start + offset] == char for offset, char in enumerate(expected))
        for start in range(len(tokens) - len(expected) + 1)
    )


def line_model(helper):
    # Finite language: every raw word of length <=7 over a,b,CR,LF.
    # A/b patterns model exact content and near misses; the longer pattern
    # exercises mixed separators and CRLF as a single separator.
    alphabet = ("a", "b", "\r", "\n")
    pairs = (("a\nb", "b\na"), ("a\nb\na", "b\na\nb"))
    checks = accepted = rejected = mismatch = 0
    first = None
    for size in range(8):
        for chars in itertools.product(alphabet, repeat=size):
            raw = "".join(chars)
            tokens = tokenize(raw)
            for target, prior in pairs:
                for trust in (False, True):
                    expected = contains_tokens(tokens, target) or (
                        trust and contains_tokens(tokens, prior)
                    )
                    actual = helper.contains_manual_rule(raw, target, prior if trust else None)
                    checks += 1
                    accepted += not expected
                    rejected += expected
                    if actual != expected:
                        mismatch += 1
                        if first is None:
                            first = (raw, target, trust, expected, actual)
    assert accepted > 0 and rejected > 0
    assert checks == 4 * sum(4**n for n in range(8))
    print(f"line model: {checks} cases, {accepted} no-duplicate witnesses, "
          f"{rejected} duplicate witnesses, {mismatch} mismatches")
    if first:
        print(f"first line counterexample: {first!r}")
    return mismatch


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, timeout=20).stdout.decode().strip()


def commit(repo):
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.invalid",
        "commit", "-m", "Isolated fixture")
    return git(repo, "rev-parse", "HEAD")


def remove_object(repo, object_id):
    # Fault injection is restricted to loose objects in our own temp repo.
    path = repo / ".git" / "objects" / object_id[:2] / object_id[2:]
    assert path.is_file() and path.is_relative_to(repo)
    path.chmod(0o600)  # Git loose objects are read-only on Windows.
    path.unlink()


def history_cases(helper, prior_bytes, target_bytes):
    def git_blob_id(raw):
        return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()

    assert git_blob_id(prior_bytes) == "d12ba2d3c6ab2b36455bc1b624b79ceec27e046b"
    assert git_blob_id(target_bytes) == "602d23439274c945c731b8397d90ca74af8e62cf"
    # Known answers come from building the fixtures, not from Git lookup
    # under test. Every fault gets a separate repo to isolate missing objects.
    cases = (
        ("readable_without_rule", None),
        ("exact_prior", prior_bytes.decode().rstrip()),
        ("exact_target", None),
        ("missing_commit", "locked_catalog_history_unavailable"),
        ("missing_root_tree", "locked_catalog_history_unavailable"),
        ("missing_nested_tree", "locked_catalog_history_unavailable"),
        ("missing_rule_blob", "locked_catalog_history_unavailable"),
    )
    fails = 0
    with tempfile.TemporaryDirectory(prefix="review71-git-") as temp:
        for name, expected in cases:
            repo = Path(temp) / name
            repo.mkdir()
            git(repo, "init")
            git(repo, "config", "core.autocrlf", "false")
            (repo / ".gitattributes").write_bytes(b"* text eol=lf\n")
            rel = repo / helper.RULE_PATH
            rel.parent.mkdir(parents=True)
            (rel.parent / "other.md").write_bytes(b"# Other synthetic rule\n")
            if name != "readable_without_rule":
                rel.write_bytes(target_bytes if name == "exact_target" else prior_bytes)
            revision = commit(repo)
            if name == "missing_commit":
                remove_object(repo, revision)
            elif name == "missing_root_tree":
                remove_object(repo, git(repo, "rev-parse", revision + "^{tree}"))
            elif name == "missing_nested_tree":
                remove_object(repo, git(repo, "rev-parse", revision + ":catalog/rules/core"))
            elif name == "missing_rule_blob":
                remove_object(repo, git(repo, "rev-parse", revision + ":" + helper.RULE_PATH))
            try:
                actual = helper.trusted_prior_rule(
                    repo, {"catalog_commit": revision}, "verified", helper.TARGET_RULE_BLOB
                )
            except helper.Blocked as error:
                actual = str(error)
            # Do not accept a crash or unrelated exception as a successful control.
            ok = actual == expected
            fails += not ok
            display = "exact prior text" if actual == prior_bytes.decode().rstrip() else repr(actual)
            print(f"{'PASS' if ok else 'FAIL'} history {name}: {display}")
    return fails


def manifest_cases(helper):
    class Validator:
        def is_valid(self, parsed):
            return isinstance(parsed, dict)

    class Catalog:
        def validator(self, name):
            assert name == "project-manifest"
            return Validator()

    fails = 0
    with tempfile.TemporaryDirectory(prefix="review71-yaml-") as temp:
        base = Path(temp)

        def load(name, text):
            path = base / name
            path.write_text(text, encoding="utf-8")
            return helper.load_manifest(Catalog(), path)

        def check(name, condition):
            nonlocal fails
            fails += not condition
            print(f"{'PASS' if condition else 'FAIL'} manifest {name}")

        merged = load(
            "merge.yaml",
            "schema_version: 1\nproject:\n"
            "  <<: {id: '00000000-0000-4000-8000-000000000000', slug: synthetic}\n"
            "  slug: override\n",
        )
        check("merge key with explicit override",
              merged["project"] == {"id": "00000000-0000-4000-8000-000000000000", "slug": "override"})
        sequenced = load(
            "sequence.yaml",
            "defaults: &d1 {a: one, b: one}\nother: &d2 {b: two, c: two}\n"
            "project:\n  <<: [*d1, *d2]\n  c: override\n",
        )
        check("merge sequence precedence",
              sequenced["project"] == {"a": "one", "b": "one", "c": "override"})
        rejected = {
            "duplicate explicit key": "rules: {}\nrules: {}\n",
            "duplicate explicit key inside merge anchor": "base: &b {a: one, a: two}\nproject: {<<: *b}\n",
            "non-string key": "1: value\n",
        }
        for name, text in rejected.items():
            try:
                load(name.replace(" ", "-") + ".yaml", text)
                actual = "accepted"
            except helper.Blocked as error:
                actual = str(error)
            check(name + " rejected", actual == "duplicate_or_invalid_yaml_key")
        try:
            path = base / "oversized.yaml"
            path.write_bytes(b"#" + b"x" * 70000 + b"\n")
            helper.load_manifest(Catalog(), path)
            oversized = "accepted"
        except helper.Blocked as error:
            oversized = str(error)
        check("oversized manifest rejected before parsing", oversized == "configuration_too_large")
    return fails


def digest_cases(helper):
    checks = []
    with tempfile.TemporaryDirectory(prefix="review71-digest-") as temp:
        base = Path(temp)
        path = base / "bounded.bin"
        path.write_bytes(b"x" * 101)
        checks.extend((
            ("bounded digest rejects one byte over limit", helper.digest(path, 100) is None),
            ("bounded digest accepts exactly at limit",
             helper.digest(path, 101) == hashlib.sha256(b"x" * 101).hexdigest()),
            ("unbounded digest unchanged", helper.digest(path) == hashlib.sha256(b"x" * 101).hexdigest()),
            ("missing digest remains None", helper.digest(base / "missing.bin", 100) is None),
        ))
        large = base / "large.bin"
        with large.open("wb") as stream:
            stream.truncate(16 * 1024 * 1024 + 1)
        checks.append(("lock size bound rejected before hashing", helper.digest(large, 16 * 1024 * 1024) is None))
    fails = 0
    for name, condition in checks:
        fails += not condition
        print(f"{'PASS' if condition else 'FAIL'} digest {name}")
    return fails


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--helper", type=Path, default=HERE / "preview_shared_verification.py")
    parser.add_argument("--reference-catalog", type=Path, required=True)
    parser.add_argument("--upgrade-reference-catalog", type=Path, required=True)
    parser.add_argument("--line-history-only", action="store_true",
                        help="Run the original line/history oracle for older helpers")
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    helper = load_helper(args.helper)
    helper.no_git_network()
    prior = (args.reference_catalog / helper.RULE_PATH).read_bytes()
    target = (args.upgrade_reference_catalog / helper.RULE_PATH).read_bytes()
    line_fail = line_model(helper)
    history_fail = history_cases(helper, prior, target)
    if args.line_history_only:
        print(f"RESULT line mismatches={line_fail}; history mismatches={history_fail}; "
              "manifest/digest=NOT RUN (line/history only)")
        return int(bool(line_fail or history_fail))
    manifest_fail = manifest_cases(helper)
    digest_fail = digest_cases(helper)
    print(f"RESULT line mismatches={line_fail}; history mismatches={history_fail}; "
          f"manifest failures={manifest_fail}; digest failures={digest_fail}")
    return int(bool(line_fail or history_fail or manifest_fail or digest_fail))


if __name__ == "__main__":
    sys.exit(main())
