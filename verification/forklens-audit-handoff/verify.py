"""Independent bounded receipt, known answers and reason-specific source mutations."""
from __future__ import annotations

import copy
import hashlib
import itertools
import json
import subprocess
import sys
import tempfile
import types
from pathlib import Path

if not __debug__:
    raise SystemExit("Verification requires assertions (no -O).")

import adapter as subject

HERE = Path(__file__).resolve().parent
A, C = "a" * 40, "c" * 40
T = "2026-12-27T12:00:00.000Z"
BASE = {"repository": "acme/widgets", "id": 1, "sha": A}
HEAD = {"repository": "forker/widgets", "id": 2, "sha": C}
CANARIES = ("PRIVATE_SUBJECT_TÊN", "PRIVATE_AUTHOR_CANARY", "PRIVATE_FILE_CANARY", "PRIVATE_PATH_CANARY")
LIMITS = "Public observed comparison only; no full history or file census guarantee."

# Independent literal oracle, not adapter.canonical_bytes or reconstruct.
def byte_record(value):
    return (json.dumps(value, ensure_ascii=False, indent=2)
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029") + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixture(partial=False, files=None, ui=False):
    loaded, total = (20, 25) if partial else (1, 1)
    text = "SYNTHETIC_SUBJECT_\u2028" if ui else CANARIES[0] + "\u2028\u2029"
    author = "SYNTHETIC_AUTHOR" if ui else CANARIES[1]
    return {
        "observedAt": T, "lastPageAt": T,
        "base": {"repository": "acme/widgets", "id": 1, "kind": "branch", "ref": "release/v2", "sha": A},
        "head": {"repository": "forker/widgets", "id": 2, "kind": "sha", "ref": C, "sha": C},
        "status": "diverged" if partial else "ahead", "ahead": total, "behind": 2 if partial else 0,
        "totalCommits": total,
        "commitPreview": {"loaded": loaded, "limit": 100, "completeWithinReportedTotal": not partial,
                          "pinned": True, "pages": 1, "paginationBlocked": False,
                          "commits": [{"sha": f"{i+1:040x}" if partial else C,
                                       "subject": text, "author": author, "date": None}
                                      for i in range(loaded)]},
        "files": files, "limits": LIMITS,
    }


def handoff_for(source, base=BASE, head=HEAD):
    return {"schema": "forklens.audit-handoff.v1", "sourceDigest": sha(source), "base": base, "head": head}


# Hashes from independent actual ForkLens P3 CLI/Node oracle and UI handoff
# author. Python intentionally must reproduce all known artifact byte digests.
FIXTURES = [
    ("unknown", fixture(), ("c91167a65379153be1a5c29371d218ad05941588f6967ce29842783dbf1bff39",
                            "0e9f5c4f71f484cbfd030197851bf1d58abd8c74dd65ba3f07f44b180185725e",
                            "3c39e6267508fec1c67198c52f0fa8af96ddaf40baa965fb33c01f3f10ab9cfd"),
     (1, 0, 1, None, None, "all_reported_commits_returned", "unavailable")),
    ("zero", fixture(files={"returned": 0, "limit": 30, "exhaustive": False, "preview": []}),
     ("c64580c08653d76382404741413d437d06af692f1445631c05f8d6b1dfb2f8a5",
      "f71b6cffe015b1b3c1d2cc39d46406f2eeed03f7cecdafc945dbab8249c77191",
      "e271cd632839bb4a51d1cc11686fa43c6f56ffa42d785c89a23603af1809babf"),
     (1, 0, 1, 0, 0, "all_reported_commits_returned", "returned_first_page_preview")),
    ("partial", fixture(True, {"returned": 1, "limit": 30, "exhaustive": False,
                               "preview": [{"filename": CANARIES[2], "status": "added",
                                            "additions": 1, "deletions": 0}]}),
     ("fa5a5e443128bb289dac206ade4a230afeb67887b9b2d8e710f6859759a6ab5e",
      "ca0cc7fb7103d6f413d690781dfe77fd476f2965a8763c3c240b4c62f4a7301a",
      "e356198027e660c0da670947e6f8f7897fe07d3ffb8c115c340cd5b46b7d2bee"),
     (25, 2, 20, 1, 1, "partial_preview", "returned_first_page_preview")),
    ("ui", fixture(ui=True),
     ("2a3db5cce310b87d235127f6de7be77ffb3b43a4a488d61513294fe5ca43cefc",
      "337a7bcc97cdcf6bc4f3872d38356c63c1f6387c9f53e128ea0e6b491cc06c89",
      "a41bc9d254e6ef05e57ce3024d7e7d4643238293daa9179bc97fea7e8427aed1"),
     (1, 0, 1, None, None, "all_reported_commits_returned", "unavailable")),
]
UI_MANIFEST = "b7c119babe0fb7601a295db796147c7a6796eb9e11b95138e3e28477d77ab8cd"
FALSE_AUTHORITY = {key: False for key in ("checkout", "fetch", "integrate", "push", "merge", "deploy",
                                           "install", "telemetry", "remote_write")}
FALSE_AUTHORITY.update(scope="offline_review_only", readiness="HOLD")
EVIDENCE = {"provider": "not_reverified", "lineage": "reported_only", "public_access": "not_reverified",
            "ci": "not_assessed", "security": "not_assessed", "billing": "not_applicable",
            "mergeability": "not_assessed"}


def reason(module, code, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except module.Refusal as error:
        assert error.args == (code,), (code, error.args)
    else:
        raise AssertionError(f"Required refusal absent: {code}")


def expected_receipt(got, values, hashes, handoff_hash, expected, plan, audit):
    ahead, behind, loaded, returned, shown, commit_coverage, file_coverage = values
    want = {
        "schema": "agent-ops.forklens-handoff-review.v1", "readiness": "HOLD",
        "source_sha256": hashes[0], "handoff_sha256": handoff_hash,
        "plan_sha256": hashes[1], "audit_sha256": hashes[2],
        "binding": {"source": "manifest_source_exact",
                    "expected": "caller_expected_match" if expected else "manifest_claim_only",
                    "plan": "provided_exact_match" if plan else "reconstructed_only",
                    "audit": "provided_exact_match" if audit else "reconstructed_only"},
        "comparison": {"status": "diverged" if behind else "ahead", "ahead": ahead, "behind": behind,
                       "total_commits": ahead,
                       "commit_preview": {"loaded": loaded, "limit": 100, "pages": 1, "coverage": commit_coverage},
                       "file_preview": {"returned": returned, "shown": shown, "limit": 30,
                                        "exhaustive": False, "coverage": file_coverage}},
        "authority": FALSE_AUTHORITY, "evidence": EVIDENCE,
    }
    assert got == want
    out = byte_record(got)
    for canary in (*CANARIES, "acme/widgets", "forker/widgets", "release/v2", A, C, "SYNTHETIC_SUBJECT", "SYNTHETIC_AUTHOR"):
        assert canary.encode() not in out, canary


def worlds():
    total = admitted = 0
    for name, report, hashes, values in FIXTURES:
        source = byte_record(report)
        assert sha(source) == hashes[0], name
        h = handoff_for(source)
        original = byte_record(h)
        if name == "ui":
            assert sha(original) == UI_MANIFEST
        else:
            assert CANARIES[0].encode() in source and CANARIES[1].encode() in source
        if name == "partial":
            assert CANARIES[2].encode() in source
        # Optional supplied artifacts are the exact reconstructed bytes
        # independently pinned to actual Node SHA-256 known answers above.
        plan, audit, _ = subject.reconstruct(report, hashes[0])
        assert (sha(plan), sha(audit)) == hashes[1:], name
        expected = {k: h[k] for k in ("sourceDigest", "base", "head")}
        manifests = [
            (original, None),
            (byte_record({**h, "sourceDigest": "0" * 64}), "SOURCE_DIGEST_MISMATCH"),
            (byte_record({**h, "base": {**BASE, "id": 9}}), "SOURCE_IDENTITY_MISMATCH"),
            (byte_record({k: h[k] for k in reversed(h)}), "HANDOFF_ORDER"),
        ]
        expectations = [
            (None, None), (expected, None),
            ({**expected, "sourceDigest": "0" * 64}, "EXPECTED_MISMATCH"),
            ({**expected, "head": {**HEAD, "id": 9}}, "EXPECTED_MISMATCH"),
            ({"sourceDigest": hashes[0]}, "EXPECTED_SHAPE"),
        ]
        plans = [(None, None), (plan, None), (b"{}\n", "PLAN_BINDING")]
        audits = [(None, None), (audit, None), (b"{}\n", "AUDIT_BINDING")]
        for (mh, mr), (ex, er), (pp, pr), (aa, ar) in itertools.product(manifests, expectations, plans, audits):
            # Independent ordered diagnostic table, not implementation output.
            wanted = next((r for r in (mr, er, pr, ar) if r is not None), None)
            if wanted:
                reason(subject, wanted, subject.validate, source, mh, expected=ex, plan=pp, audit=aa)
            else:
                got = subject.validate(source, mh, expected=ex, plan=pp, audit=aa)
                expected_receipt(got, values, hashes, sha(mh), ex is not None, pp is not None, aa is not None)
                admitted += 1
            total += 1
    assert (total, admitted) == (720, 32)
    return total, admitted


def source_case(change, report=None):
    value = copy.deepcopy(FIXTURES[0][1] if report is None else report)
    change(value)
    source = byte_record(value)
    return source, byte_record(handoff_for(source))


def field(value, key, replacement):
    value[key] = replacement


def source_controls():
    cases = [
        ("SOURCE_SCHEMA", lambda r: field(r, "extra", CANARIES[0])),
        ("SOURCE_TIMESTAMP", lambda r: field(r, "observedAt", "+010000-01-01T00:00:00.000Z")),
        ("SOURCE_TIMESTAMP", lambda r: field(r, "lastPageAt", "2023-02-29T00:00:00.000Z")),
        ("SOURCE_TIMESTAMP", lambda r: field(r, "observedAt", "2026-12-28T00:00:00.000Z")),
        ("SOURCE_IDENTITY", lambda r: field(r["base"], "repository", "a--b/widgets")),
        ("SOURCE_IDENTITY", lambda r: field(r["base"], "ref", "release/.hidden")),
        ("SOURCE_IDENTITY", lambda r: field(r["head"], "ref", A)),
        ("SOURCE_IDENTITY", lambda r: field(r["head"], "id", 1)),
        ("SOURCE_COUNTS", lambda r: field(r, "ahead", True)),
        ("SOURCE_COUNTS", lambda r: field(r, "totalCommits", 2)),
        ("SOURCE_COUNTS", lambda r: field(r, "behind", -1)),
        ("SOURCE_COUNTS", lambda r: field(r, "status", "diverged")),
        ("SOURCE_COUNTS", lambda r: field(r, "ahead", 9007199254740992)),
        ("SOURCE_PREVIEW", lambda r: field(r["commitPreview"], "pinned", False)),
        ("SOURCE_PREVIEW", lambda r: field(r["commitPreview"], "paginationBlocked", True)),
        ("SOURCE_PAGINATION", lambda r: field(r["commitPreview"], "pages", 2)),
        ("SOURCE_PAGINATION", lambda r: field(r["commitPreview"], "completeWithinReportedTotal", False)),
        ("SOURCE_COMMIT", lambda r: field(r["commitPreview"]["commits"][0], "subject", "😀" * 151)),
        ("SOURCE_COMMIT", lambda r: field(r["commitPreview"]["commits"][0], "author", "x" * 81)),
        ("SOURCE_COMMIT", lambda r: field(r["commitPreview"]["commits"][0], "date", "2026-02-30T00:00:00Z")),
        ("SOURCE_ENDPOINT", lambda r: field(r["commitPreview"]["commits"][0], "sha", A)),
        ("SOURCE_ENDPOINT", lambda r: field(r["commitPreview"]["commits"][0], "sha", "d" * 40)),
        ("SOURCE_FILES", lambda r: field(r, "files", {"returned": 1, "limit": 30, "exhaustive": False, "preview": []})),
        ("SOURCE_FILES", lambda r: field(r, "files", {"returned": 0, "limit": 30, "exhaustive": True, "preview": []})),
        ("SOURCE_SCOPE", lambda r: field(r, "limits", "complete")),
    ]
    for code, change in cases:
        reason(subject, code, subject.validate, *source_case(change))
    source = byte_record(FIXTURES[0][1])
    malformed = [
        ("SOURCE_JSON", b"\xff"), ("SOURCE_DUPLICATE", b'{"x":1,"x":2}\n'),
        ("SOURCE_NUMBER", b'{"x":1.0}\n'), ("SOURCE_NUMBER", b'{"x":NaN}\n'),
        ("SOURCE_CANONICAL", source.replace(b"\n", b"\r\n")),
        ("SOURCE_JSON", b"\xef\xbb\xbf" + source), ("SOURCE_SIZE", b"x" * (subject.MAX_SOURCE + 1)),
    ]
    for code, invalid in malformed:
        reason(subject, code, subject.validate, invalid, byte_record(handoff_for(invalid)))
    # Distinct source endpoint, partial and subsequent full-page cases.
    partial = FIXTURES[2][1]
    for change in (
        lambda r: field(r["commitPreview"]["commits"][0], "sha", C),
        lambda r: field(r["commitPreview"]["commits"][0], "sha", A),
        lambda r: field(r["commitPreview"]["commits"][1], "sha", r["commitPreview"]["commits"][0]["sha"]),
    ):
        reason(subject, "SOURCE_ENDPOINT", subject.validate, *source_case(change, partial))
    second = copy.deepcopy(partial)
    second["commitPreview"].update(loaded=25, pages=2, completeWithinReportedTotal=True)
    second["commitPreview"]["commits"] += [
        {"sha": C if i == 25 else f"{i:040x}", "subject": None, "author": "", "date": None}
        for i in range(21, 26)]
    valid = subject.validate(byte_record(second), byte_record(handoff_for(byte_record(second))))
    assert valid["comparison"]["commit_preview"] == {"loaded": 25, "pages": 2, "limit": 100,
                                                      "coverage": "all_reported_commits_returned"}
    second["commitPreview"]["commits"].pop()
    second["commitPreview"].update(loaded=24, completeWithinReportedTotal=False)
    reason(subject, "SOURCE_PAGINATION", subject.validate,
           byte_record(second), byte_record(handoff_for(byte_record(second))))
    return len(cases) + len(malformed) + 4, 1


def timestamp_controls():
    # Literal four-digit year/calendar oracle incl leap and invalid leap day.
    cases = [
        ("0000-01-01T00:00:00.000Z", True), ("9999-12-31T23:59:59.999Z", True),
        ("2024-02-29T00:00:00.000Z", True), ("2023-02-29T00:00:00.000Z", False),
        ("2026-12-27T12:00:00Z", False), ("+010000-01-01T00:00:00.000Z", False),
        ("-000001-01-01T00:00:00.000Z", False),
    ]
    count = admitted = 0
    for stamp, wanted in cases:
        source, handoff = source_case(lambda r: r.update(observedAt=stamp, lastPageAt=stamp))
        if wanted:
            assert subject.validate(source, handoff)["readiness"] == "HOLD"
            admitted += 1
        else:
            reason(subject, "SOURCE_TIMESTAMP", subject.validate, source, handoff)
        count += 1
    # Independent field negatives with chronological order preserved.
    for key, stamp in (("observedAt", "-000001-01-01T00:00:00.000Z"),
                       ("lastPageAt", "+010000-01-01T00:00:00.000Z")):
        reason(subject, "SOURCE_TIMESTAMP", subject.validate, *source_case(lambda r: field(r, key, stamp)))
        count += 1
    assert subject.validate(*source_case(lambda r: field(r["base"], "ref", "release/đ")))["readiness"] == "HOLD"
    # JS well-formed JSON.stringify escapes one lone surrogate; source's
    # raw subject is permitted but never echoed. Hand-written JSON bytes.
    r = fixture()
    r["commitPreview"]["commits"][0]["subject"] = "single surrogate"
    source = byte_record(r).replace(b"single surrogate", b"\\ud800")
    assert subject.validate(source, byte_record(handoff_for(source)))["readiness"] == "HOLD"
    return count, admitted, 2


def malformed_manifest_controls():
    source = byte_record(FIXTURES[0][1])
    h = handoff_for(source)
    cases = [
        ("HANDOFF_SCHEMA", byte_record({**h, "extra": CANARIES[0]})),
        ("HANDOFF_SCHEMA", byte_record({**h, "schema": "unknown"})),
        ("HANDOFF_DIGEST", byte_record({**h, "sourceDigest": "bad"})),
        ("HANDOFF_IDENTITY", byte_record({**h, "base": {**BASE, "id": True}})),
        ("HANDOFF_IDENTITY", byte_record({**h, "head": {**HEAD, "sha": A}})),
        ("HANDOFF_ORDER", byte_record({**h, "base": {key: BASE[key] for key in reversed(BASE)}})),
        ("HANDOFF_DUPLICATE", b'{"schema":1,"schema":2}\n'),
        ("HANDOFF_JSON", b"\xff"), ("HANDOFF_SIZE", b"x" * (subject.MAX_HANDOFF + 1)),
        ("HANDOFF_CANONICAL", byte_record(h).replace(b"\n", b"\r\n")),
    ]
    for code, malformed in cases:
        reason(subject, code, subject.validate, source, malformed)
    good = byte_record(h)
    reason(subject, "PLAN_SIZE", subject.validate, source, good, plan=b"x" * (subject.MAX_PLAN + 1))
    reason(subject, "AUDIT_SIZE", subject.validate, source, good, audit=b"x" * (subject.MAX_AUDIT + 1))
    return len(cases) + 2


def cli_controls():
    source = byte_record(FIXTURES[3][1])
    h = handoff_for(source)
    handoff = byte_record(h)
    plan, audit, _ = subject.reconstruct(FIXTURES[3][1], sha(source))
    parent = Path(tempfile.gettempdir()).resolve()
    with tempfile.TemporaryDirectory(prefix="forklens-handoff-", dir=parent) as temporary:
        root = Path(temporary).resolve()
        assert root.parent == parent and root.name.startswith("forklens-handoff-")
        paths = [root / name for name in (CANARIES[3] + ".json", "handoff.json", "plan.json", "audit.json")]
        inputs = [source, handoff, plan, audit]
        for path, data in zip(paths, inputs, strict=True):
            with path.open("xb") as handle:
                handle.write(data)
        base = ["--source", str(paths[0]), "--handoff", str(paths[1])]
        options = ["--expected-digest", sha(source)]
        for side, ident in (("base", BASE), ("head", HEAD)):
            for key, value in ident.items():
                options.extend(["--expected-" + side + "-" + key, str(value)])
        run = lambda args, optimized=False: subprocess.run(
            [sys.executable, *(["-O"] if optimized else []), "-B", str(HERE / "adapter.py"), *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=False)
        success = run(base)
        assert success.returncode == 0 and success.stderr == b""
        expected_receipt(json.loads(success.stdout), FIXTURES[3][3], FIXTURES[3][2], UI_MANIFEST, False, False, False)
        assert success.stdout == byte_record(json.loads(success.stdout))
        full = base + options + ["--plan", str(paths[2]), "--audit", str(paths[3])]
        success = run(full)
        assert success.returncode == 0 and success.stderr == b""
        expected_receipt(json.loads(success.stdout), FIXTURES[3][3], FIXTURES[3][2], UI_MANIFEST, True, True, True)
        optimized = run(full, optimized=True)
        assert optimized.returncode == 0 and optimized.stdout == success.stdout and optimized.stderr == b""
        negatives = [
            (base + ["--unknown-" + CANARIES[3]], "ARGUMENTS"),
            (base + ["--expected-digest", sha(source)], "EXPECTED_ARGUMENTS"),
            (["--source", str(root / ("missing-" + CANARIES[3])), "--handoff", str(paths[1])], "LOCAL_INPUT_UNAVAILABLE"),
            (["--source", "relative.json", "--handoff", str(paths[1])], "LOCAL_PATH"),
            (base + ["--plan", str(paths[3])], "PLAN_BINDING"),
            (base + ["--audit", str(paths[2])], "AUDIT_BINDING"),
        ]
        for args, code in negatives:
            result = run(args)
            assert result.returncode == 1 and result.stdout == b""
            assert result.stderr.decode().strip() == f"HOLD: ForkLens handoff refused ({code})."
        result = run(negatives[-1][0], optimized=True)
        assert result.returncode == 1 and not result.stdout
        assert result.stderr.decode().strip() == "HOLD: ForkLens handoff refused (AUDIT_BINDING)."
        reason(subject, "LOCAL_PATH", subject.read_selected, str(root), subject.MAX_SOURCE)
        linked = False
        try:
            link = root / "linked.json"
            link.symlink_to(paths[0])
        except OSError:
            pass
        else:
            reason(subject, "LOCAL_PATH", subject.read_selected, str(link), subject.MAX_SOURCE)
            nested = root / "nested"
            nested.mkdir()
            nested_source = nested / "source.json"
            nested_source.write_bytes(source)
            alias = root / "linked-parent"
            alias.symlink_to(nested, target_is_directory=True)
            reason(subject, "LOCAL_PATH", subject.read_selected, str(alias / "source.json"), subject.MAX_SOURCE)
            linked = True
        for path, data in zip(paths, inputs, strict=True):
            assert path.read_bytes() == data
    assert not root.exists()
    assert subject.refusal_text(subject.Refusal("PLAN_BINDING")) == "HOLD: ForkLens handoff refused (PLAN_BINDING)."
    for failure in (subject.Refusal("SOURCE_" + CANARIES[3]), ValueError(CANARIES[3])):
        assert subject.refusal_text(failure) == "HOLD: ForkLens handoff refused (INTERNAL)."
    return 10, linked


def mutant(old, new):
    source = (HERE / "adapter.py").read_text(encoding="utf-8")
    assert source.count(old) == 1, old
    variant = source.replace(old, new)
    assert variant != source
    module = types.ModuleType("synthetic_adapter_mutant")
    exec(compile(variant, "<synthetic adapter mutant>", "exec"), module.__dict__)
    return module


def mutations():
    source = byte_record(FIXTURES[0][1])
    h = handoff_for(source)
    good = byte_record(h)
    candidates = [
        ("declared digest", 'declared["sourceDigest"] == source_digest', "True",
         (source, byte_record({**h, "sourceDigest": "0"*64})), {}, "SOURCE_DIGEST_MISMATCH"),
        ("declared identity", 'all(declared[side] == ordered_identity(report[side]) for side in ("base", "head"))', "True",
         (source, byte_record({**h, "base": {**BASE, "id": 9}})), {}, "SOURCE_IDENTITY_MISMATCH"),
        ("caller expectation", 'expected["sourceDigest"] == source_digest\n                and all(expected[side] == declared[side] for side in ("base", "head"))', "True",
         (source, good), {"expected": {"sourceDigest": "0"*64, "base": BASE, "head": HEAD}}, "EXPECTED_MISMATCH"),
        ("plan binding", "plan == plan_bytes", "True", (source, good), {"plan": b"{}\n"}, "PLAN_BINDING"),
        ("audit binding", "audit == audit_bytes", "True", (source, good), {"audit": b"{}\n"}, "AUDIT_BINDING"),
        ("manifest order", "canonical_bytes(value) == canonical_bytes(ordered)", "True",
         (source, byte_record({k: h[k] for k in reversed(h)})), {}, "HANDOFF_ORDER"),
        ("blocked pagination", 'commits["paginationBlocked"] is False', "True",
         source_case(lambda r: field(r["commitPreview"], "paginationBlocked", True)), {}, "SOURCE_PREVIEW"),
    ]
    for name, old, new, args, kwargs, code in candidates:
        reason(subject, code, subject.validate, *args, **kwargs)
        mod = mutant(old, new)
        assert mod.validate(source, good)["readiness"] == "HOLD", name
        # A killed guard mutant must actually wrongly admit; a crash is not a kill.
        assert mod.validate(*args, **kwargs)["readiness"] == "HOLD", name
    evidence = mutant('expectation = "manifest_claim_only"', 'expectation = "caller_expected_match"')
    assert evidence.validate(source, good)["binding"]["expected"] == "caller_expected_match"
    assert subject.validate(source, good)["binding"]["expected"] == "manifest_claim_only"
    coverage = mutant('"unavailable" if f is None else "returned_first_page_preview"', '"returned_first_page_preview"')
    assert coverage.validate(source, good)["comparison"]["file_preview"]["coverage"] == "returned_first_page_preview"
    assert subject.validate(source, good)["comparison"]["file_preview"]["coverage"] == "unavailable"
    privacy = mutant('("status", "ahead", "behind", "total_commits",\n                                              "commit_preview", "file_preview")',
                     '("base", "status", "ahead", "behind", "total_commits", "commit_preview", "file_preview")')
    assert privacy.validate(source, good)["comparison"]["base"] == BASE
    assert "base" not in subject.validate(source, good)["comparison"]
    leakage = mutant("code not in PUBLIC_REASONS", 'code not in PUBLIC_REASONS and not code.startswith("SOURCE_")')
    assert leakage.refusal_text(leakage.Refusal("SOURCE_" + CANARIES[3])) == (
        "HOLD: ForkLens handoff refused (SOURCE_" + CANARIES[3] + ").")
    assert subject.refusal_text(subject.Refusal("SOURCE_" + CANARIES[3])) == "HOLD: ForkLens handoff refused (INTERNAL)."
    authority = mutant('"telemetry": False, "remote_write": False}', '"telemetry": False, "remote_write": True}')
    assert authority.validate(source, good)["authority"]["remote_write"] is True
    assert subject.validate(source, good)["authority"]["remote_write"] is False
    return len(candidates) + 5


if __name__ == "__main__":
    n, accepted = worlds()
    source_negatives, source_positives = source_controls()
    times, time_accepts, unicode_positives = timestamp_controls()
    manifest_negatives = malformed_manifest_controls()
    cli, linked = cli_controls()
    killed = mutations()
    print(f"PASS {n} independent joint binding worlds ({accepted} HOLD, {n-accepted} exact refusals); "
          f"4 Node known-answer source/plan/audit triples + UI manifest digest.")
    print(f"PASS {source_negatives} source refusals/{source_positives} later-page positive; "
          f"{times} timestamp cases ({time_accepts} HOLD), {unicode_positives} Unicode positives; "
          f"{manifest_negatives} manifest/optional-size refusals; {cli} actual CLI executions; "
          f"{killed} actual intended source mutants. Linked-path refusal: {'PASS' if linked else 'NOT RUN (platform/permission)'}.")
