#!/usr/bin/env python3
"""Bounded applicability, receipt, and actual workflow checks for PyPI main OSV."""
from collections import Counter
from datetime import datetime, timezone
import email.utils
import itertools
from pathlib import Path
import hashlib
import importlib.util
import io
import os
import shutil
import sys
import json
import re
import subprocess
import tempfile
import unittest
import zipfile

from packaging.version import Version

import report

ROOT = Path(__file__).resolve().parents[2]
FILE = Path(__file__).with_name("pypi-coverage.py")
spec = importlib.util.spec_from_file_location("pypi_coverage", FILE)
coverage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coverage)
NOW = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
STAMP = "Last-Modified: " + email.utils.format_datetime(NOW)
MODIFIED = "2026-12-20T12:00:00Z"
SCOPE = frozenset((
    "uv.lock", ".github/workflows/osv-pypi-main.yml", "scripts/report-osv.sh",
    "verification/osv-report/report.py", "verification/osv-report/pypi-coverage.py",
    "verification/osv-report/check-pypi-coverage.py",
))
LOCK = b'''version = 1
[[package]]
name = "app"
version = "0.1"
source = { editable = "." }
[[package]]
name = "Example_Pkg"
version = "1.2.0"
source = { registry = "https://pypi.org/simple" }
[[package]]
name = "Example_Pkg"
version = "1.5"
source = { registry = "https://pypi.org/simple" }
[[package]]
name = "other"
version = "0.9"
source = { registry = "https://pypi.org/simple" }
'''
EXPECTED = {("example-pkg", "1.2.0"), ("example-pkg", "1.5"), ("other", "0.9")}


def span(*events):
    return {"type": "ECOSYSTEM", "events": list(events)}


def advice(ident, name, *, events=(), exact=(), withdrawn=False, purl=None, environment="PyPI"):
    pkg = {"name": name, "ecosystem": environment}
    if purl is not None:
        pkg["purl"] = purl
    result = dict(id=ident, modified=MODIFIED, affected=[dict(
        package=pkg, ranges=[span(*events)] if events else [], versions=list(exact),
    )])
    if withdrawn:
        result["withdrawn"] = MODIFIED
    return result


def zip_bytes(rows):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for i, row in enumerate(rows):
            z.writestr(f"{i}.json", json.dumps(row, separators=(",", ":")))
    return out.getvalue()


def scanner(positive):
    return json.dumps({"results": [{"source": {"path": "/locks/uv.lock"}, "packages": [
        {"package": {"ecosystem": "PyPI", "name": why, "version": v},
         "vulnerabilities": [{"id": key} for key in positive.get((why, v), [])]}
        for why, v in sorted(EXPECTED)
    ]}]}).encode()


def workflow_policy(source):
    src = "\n".join(row for row in source.splitlines() if row.strip() and not row.lstrip().startswith("#"))
    marker = "$" "{{ github.sha }}"
    concurrency = re.escape("osv-pypi-main-" + marker)
    guard = r"""          \[ "\$\{GITHUB_REPOSITORY-\}:\$\{GITHUB_REF-\}:\$\{GITHUB_EVENT_NAME-\}" = '[A-Za-z_:/-]+' \]"""
    matcher = re.fullmatch(
        r"name: OSV PyPI main report \(advisory\)\non:\n  push:\n    branches: \[([A-Za-z-/]+)\]\n"
        r"    paths:\n((?:      - '[A-Za-z0-9._/-]+'\n)+)"
        r"permissions:\n  contents: read\nconcurrency:\n  group: "
        + concurrency +
        r"\n  cancel-in-progress: false\njobs:\n  pypi:\n"
        r"    if: github\.repository == '([A-Za-z0-9/_-]+)' && github\.ref == '([A-Za-z0-9/_-]+)' && "
        r"github\.event_name == '([A-Za-z_-]+)'\n"
        r"    runs-on: ubuntu-latest\n    timeout-minutes: 12\n    steps:\n"
        r"      - name: Require exact main push before checkout\n        shell: bash\n        run: \|\n"
        r"          set -euo pipefail\n(" + guard + r")\n"
        r"      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7\n"
        r"        with:\n          persist-credentials: false\n          ref: " + re.escape(marker) + r"\n"
        r"      - name: Report advisories for the pinned PyPI inventory\n"
        r"        shell: bash\n        run: bash scripts/report-osv\.sh --pypi-only", src,
    )
    if not matcher:
        raise ValueError("unexpected workflow or checkout order")
    branch, raw_paths, repo, ref, event, shell_cmd = matcher.groups()
    paths = re.findall(r"'([^']+)'", raw_paths)
    if len(paths) != len(set(paths)) or (branch, set(paths)) != ("main", SCOPE):
        raise ValueError("path scope drift")
    return (repo, ref, event), shell_cmd.strip()


def check_shell(command, environment):
    trial = subprocess.run(("/usr/bin/bash", "--noprofile", "--norc", "-c", "set -euo pipefail\n" + command),
                           env=environment, stdin=subprocess.DEVNULL, capture_output=True, timeout=2, check=False)
    if trial.returncode not in (0, 1) or trial.stdout or trial.stderr:
        raise ValueError("invalid Bash guard")
    return trial.returncode == 0


class Policy(unittest.TestCase):
    def test_bounded_routes_and_actual_guard(self):
        source = (ROOT / ".github/workflows/osv-pypi-main.yml").read_text()
        known = ("altsun/agent-ops", "refs/heads/main", "push")
        attribute = ("GITHUB_REPOSITORY", "GITHUB_REF", "GITHUB_EVENT_NAME")
        events = ("push", "Push", "pull_request", "pull_request_target", "workflow_dispatch")
        refs = ("refs/heads/main", "refs/heads/Main", "refs/heads/branch", "refs/tags/main")
        repos = ("altsun/agent-ops", "Altsun/agent-ops", "other/agent-ops")
        domains = list(SCOPE) + ["README.md", "package-lock.json", "uv.lock.bak"]
        paths = [(), *(tuple([p]) for p in domains), *itertools.combinations(domains, 2)]

        def validate(workflow):
            gate, cmd = workflow_policy(workflow)
            if gate != known:
                raise ValueError("owner, branch, or event changed")
            for x in itertools.product(repos, refs, events):
                guarded = check_shell(cmd, dict(zip(attribute, x)))
                if guarded != (x == known):
                    raise ValueError("case-sensitive guard changed")
                for changed in paths:
                    admitted = (tuple(str.casefold(z) for z in x) == tuple(str.casefold(z) for z in gate)
                                and guarded and bool(set(changed).intersection(SCOPE)))
                    expected = x == known and any(item in SCOPE for item in changed)
                    if admitted != expected:
                        raise ValueError("bounded routing drift")
            for missing in attribute:
                env = {k: v for k, v in zip(attribute, known) if k != missing}
                if check_shell(cmd, env):
                    raise ValueError("missing identity failed open")
        validate(source)
        for before, after in (
            ("branches: [main]", "branches: [Main]"), ("'uv.lock'", "'package-lock.json'"),
            ("contents: read", "contents: write"), ("persist-credentials: false", "persist-credentials: true"),
            ("bash scripts/report-osv.sh --pypi-only", "bash scripts/report-osv.sh || true"),
            ("= 'altsun/agent-ops:refs/heads/main:push'", "= 'altsun/agent-ops:refs/heads/Main:push'"),
            ("= 'altsun/agent-ops:refs/heads/main:push'", "= 'Altsun/agent-ops:refs/heads/main:push'"),
            ("ref: $" "{{ github.sha }}", "ref: refs/heads/main"),
        ):
            self.assertIn(before, source)
            with self.assertRaises(ValueError):
                validate(source.replace(before, after, 1))
        print(f"{len(events)*len(refs)*len(repos)*len(paths)} bounded routes; "
              f"{len(events)*len(refs)*len(repos)+3} actual Bash contexts; 8 rejected policy mutations")

    def test_bounded_order_against_literal_rank_oracle(self):
        values = ("1.0.dev1", "1.0a1", "1.0rc1", "1.0", "1.0.0+abc", "1.0-1", "1.1", "1!0.1")
        versions = {value: Version(value) for value in values}
        checks = 0
        for left in range(len(values)):
            for right in range(left, len(values)):
                for terminal in ("fixed", "last_affected"):
                    if left == right and terminal == "fixed":
                        continue
                    lower, upper = values[left], values[right]
                    for enumerated in (None, values[0], values[-1]):
                        entry = {"ranges": [span({"introduced": lower}, {terminal: upper})],
                                 "versions": [] if enumerated is None else [enumerated]}
                        actual, unknown = coverage.applicability(entry, versions, Version)
                        # Oracle uses known ascending literals, no use of the implementation's Version ordering.
                        stop = right + int(terminal == "last_affected")
                        expect = set(values[left:stop]) | ({enumerated} if enumerated is not None else set())
                        self.assertEqual((actual, unknown), (expect, False))
                        checks += len(values)
        for equivalent, wanted in (("v1.0.0", "1.0"), ("1.0.post1", "1.0-1"), ("1.0-RC1", "1.0rc1")):
            self.assertEqual(coverage.applicability({"versions": [equivalent]}, versions, Version), ({wanted}, False))
        actual, unknown = coverage.applicability({"ranges": [span({"introduced": "0"}, {"last_affected": "1.0"})]},
                                                versions, Version)
        self.assertEqual(actual, set(values[:4]))
        self.assertFalse(unknown)
        print(f"{checks} bounded PEP 440 membership states plus three equivalent spellings")

    def test_advisory_and_same_run_evidence_controls(self):
        self.assertEqual(report.expected_inventory("uv.lock", LOCK), EXPECTED)
        stage = report.scanner_manifest("uv.lock", LOCK)
        known = advice("TEST-A", "example-pkg", events=({"introduced": "1.1"}, {"fixed": "1.5"}))
        done = advice("TEST-W", "example-pkg", exact=("1.5",), withdrawn=True)
        outside = advice("TEST-B", "unrelated", exact=("1.2",))
        malformed = advice("TEST-M", "example-pkg", exact=("opaque release",))
        wildcard = advice("TEST-GLOBAL", "*", exact=("1.5",))
        conflicted = advice("TEST-PURL", "example-pkg", exact=("1.5",), purl="pkg:pypi/not-the-package")
        uncertain = [malformed, wildcard, conflicted,
                     advice("TEST-LIMIT", "example-pkg", events=({"introduced": "0"}, {"limit": "2"})),
                     advice("TEST-REVERSED", "example-pkg", events=({"introduced": "1.5"}, {"fixed": "1.2"}))]
        git_only = advice("TEST-GIT", "example-pkg", events=({"introduced": "0"},))
        git_only["affected"][0]["ranges"][0]["type"] = "GIT"
        uncertain.append(git_only)

        digest = lambda b: hashlib.sha256(b).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "all.zip"
            def verify(rows, pins, *, raw=LOCK, projected=stage, code=None, hash_ctl=None, diagnostic=0, header=STAMP):
                data = zip_bytes(rows)
                db.write_bytes(data)
                identities = digest(raw), digest(projected), hash_ctl or digest(data)
                return coverage.verify(raw, projected, db, scanner(pins), diagnostic, header,
                                       int(bool(pins)) if code is None else code, identities, NOW, Version)
            confirmed = {("example-pkg", "1.2.0"): ["TEST-A"]}
            value, counts = verify([outside, done, known], confirmed)
            self.assertEqual((value, counts["expected_tuples"], counts["scanner_tuples"]),
                             ("TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT", 1, 1))
            self.assertEqual(verify([outside, done], {})[0], "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT")
            self.assertEqual(verify([outside, known], {})[1]["missing"], 1)
            self.assertEqual(verify([outside, known], {("example-pkg", "1.2.0"): ["wrong"]})[1]["extra"], 1)
            for bad in uncertain:
                self.assertEqual(verify([outside, bad], {})[0], "MISMATCH OR UNSUPPORTED")
            for args in ({"hash_ctl": "0" * 64}, {"diagnostic": 1}, {"header": ""}, {"code": 1},
                         {"projected": stage.replace(b'1.5', b'1.6')},
                         {"raw": LOCK.replace(b'https://pypi.org/simple', b'https://private.invalid/simple')}):
                with self.assertRaises(ValueError):
                    verify([outside], {}, **args)

    def test_purl_relevance_in_both_directions_and_early_filter_mutation(self):
        stage = report.scanner_manifest("uv.lock", LOCK)
        outside = advice("TEST-OTHER", "off-inventory", exact=("3",))
        # Fixed contract cases, not lengths read from the implementation.
        hidden_pypi = " \t\r\n" * 150 + "pkg:pypi/example-pkg"
        hidden_npm = " \t\r\n" * 150 + "pkg:npm/example-pkg"
        cases = (
            # Expected values come from fixture identities, not the parser.
            ("outside name, locked purl", "outside", "pkg:pypi/example-pkg", 1),
            ("locked name, outside purl", "Example.Pkg", "pkg:pypi/outside", 1),
            ("outside name, escaped locked purl", "outside", "pkg:pypi/%45xample%2E_Pkg", 1),
            ("outside name, locked versioned purl", "outside", "pkg:pypi/Example_Pkg@1.2.0", 1),
            ("outside name, locked qualified purl", "outside", "pkg:pypi/example-pkg?file_name=x.whl", 1),
            ("outside name, locked purl subpath", "outside", "pkg:pypi/example-pkg#src", 1),
            ("outside name, noncanonical typed locator", "outside", "PKG:/PyPI/example-pkg", 1),
            ("invalid escape is opaque PyPI", "outside", "pkg:pypi/%4", 1),
            ("escaped slash is opaque PyPI", "outside", "pkg:pypi/example-pkg%2Fjunk", 1),
            ("non-ASCII name is opaque PyPI", "outside", "pkg:pypi/example%C3%A9", 1),
            ("oversized explicit PyPI locator", "outside", "pkg:pypi/example-pkg?" + "x" * 512, 1),
            ("oversized PyPI type behind ASCII whitespace", "outside", hidden_pypi, 1),
            ("oversized PyPI type behind Unicode whitespace", "outside", "\u2003" * 600 + "pkg:pypi/example-pkg", 1),
            ("oversized non-PyPI type behind whitespace", "outside", hidden_npm, 0),
            ("locked name, wrong type", "example-pkg", "pkg:npm/outside", 1),
            ("locked name, nonstring purl", "example-pkg", 17, 1),
            ("locked name, null purl", "example-pkg", None, 1),
            ("both outside the lock", "outside", "pkg:pypi/also-outside", 0),
            ("both outside with a bounded hint", "outside", "pkg:pypi/also-outside@1", 0),
            ("non-PyPI locator cannot match PyPI lock", "outside", "pkg:npm/example-pkg", 0),
            ("equivalent name and purl", "Example.Pkg", "pkg:pypi/%45xample%2D_Pkg", 0),
        )
        digest = lambda b: hashlib.sha256(b).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "all.zip"

            def evaluate(implementation, row, hits=None):
                data = zip_bytes([outside, row])
                db.write_bytes(data)
                return implementation.verify(
                    LOCK, stage, db, scanner(hits or {}), 0, STAMP,
                    int(bool(hits)), (digest(LOCK), digest(stage), digest(data)), NOW, Version,
                )

            for label, name, purl, unresolved in cases:
                with self.subTest(case=label):
                    candidate = advice("TEST-IDENTITY", name, exact=("2.0",))
                    candidate["affected"][0]["package"]["purl"] = purl
                    verdict, counts = evaluate(coverage, candidate)
                    self.assertEqual(counts["unresolved"], unresolved)
                    self.assertEqual(counts["expected_tuples"], 0)
                    self.assertEqual(verdict, "MISMATCH OR UNSUPPORTED" if unresolved
                                     else "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT")

            foreign = (
                ("other ecosystem, locked PyPI purl", "outside", "pkg:pypi/Example.Pkg", 1),
                ("other ecosystem, opaque PyPI purl", "outside", "pkg:pypi/%4", 1),
                ("other ecosystem, oversized hidden PyPI type", "outside", hidden_pypi, 1),
                ("other ecosystem, oversized hidden npm type", "outside", hidden_npm, 0),
                ("both foreign identities", "example-pkg", "pkg:npm/example-pkg", 0),
                ("other ecosystem, clear out-of-lock PyPI hint", "outside", "pkg:pypi/also-outside", 0),
            )
            for label, name, purl, unresolved in foreign:
                with self.subTest(case=label):
                    row = advice("TEST-FOREIGN", name, exact=("1.2",), purl=purl, environment="npm")
                    verdict, counts = evaluate(coverage, row)
                    self.assertEqual(counts["unresolved"], unresolved)
                    self.assertEqual(verdict, "MISMATCH OR UNSUPPORTED" if unresolved
                                     else "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT")

            matching = advice("TEST-MATCH", "Example.Pkg", exact=("1.2",), purl="pkg:pypi/example%2Dpkg")
            known = {("example-pkg", "1.2.0"): ["TEST-MATCH"]}
            verdict, counts = evaluate(coverage, matching, known)
            self.assertEqual((verdict, counts["expected_tuples"], counts["scanner_tuples"]),
                             ("TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT", 1, 1))

            # Reinsert the former premature name-only filter; the independently
            # labelled example must expose the wrong agreement even with a
            # complete empty scanner receipt.
            source = FILE.read_text()
            anchor = "                if name not in by_name and purl_name not in by_name:\n"
            self.assertEqual(source.count(anchor), 1)
            mutant_source = source.replace(
                anchor, "                if name not in by_name:\n                    continue\n" + anchor,
            )
            module = importlib.util.module_from_spec(spec)
            exec(compile(mutant_source, str(FILE), "exec"), vars(module))
            regression = advice("TEST-REVERSE", "outside", exact=("1.2",), purl="pkg:pypi/example-pkg")
            self.assertEqual(evaluate(coverage, regression)[0], "MISMATCH OR UNSUPPORTED")
            self.assertEqual(evaluate(module, regression)[0], "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT")

            gate = '                if pkg.get("ecosystem") != "PyPI":\n'
            self.assertEqual(source.count(gate), 1)
            early_ecosystem = source.replace(gate, gate + "                    continue\n")
            module = importlib.util.module_from_spec(spec)
            exec(compile(early_ecosystem, str(FILE), "exec"), vars(module))
            other = advice("TEST-FOREIGN", "outside", exact=("1.2",), purl="pkg:pypi/example-pkg", environment="npm")
            self.assertEqual(evaluate(coverage, other)[0], "MISMATCH OR UNSUPPORTED")
            self.assertEqual(evaluate(module, other)[0], "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT")
            raw_line = "    raw = value.strip()"
            self.assertEqual(source.count(raw_line), 1)
            early_slice = source.replace(
                raw_line, '    raw = value[:MAX_PURL + 1].strip(" \\t\\r\\n")',
            )
            module = importlib.util.module_from_spec(spec)
            exec(compile(early_slice, str(FILE), "exec"), vars(module))
            for ecosystem in ("PyPI", "npm"):
                with self.subTest(mutant="early size slice", ecosystem=ecosystem):
                    row = advice("TEST-HIDDEN", "outside", exact=("1.2",),
                                 purl=hidden_pypi, environment=ecosystem)
                    self.assertEqual(evaluate(coverage, row)[0], "MISMATCH OR UNSUPPORTED")
                    self.assertEqual(evaluate(module, row)[0], "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT")
        print(f"{len(cases) + len(foreign)} independently labelled PyPI identity controls; three mutants rejected")


    def test_sanitized_categories_preserve_verdict_and_counts(self):
        # Literal independently specified output/order; input markers must
        # never be interpolated, even on matching or overlapping records.
        labels = ("identity_wildcard", "identity_opaque", "identity_conflict",
                  "range_git", "range_semver", "range_limit", "range_timeline",
                  "range_version_format", "explicit_version_format", "format_no_selectors")
        keep = advice("INPUT-ID-KEEP", "example-pkg", exact=("1.2",))
        other = advice("INPUT-ID-OTHER", "ignored-marker", exact=("1.2",))
        cases = [
            advice("INPUT-ID-WILD", "*", exact=("1.2",)),
            advice("INPUT-ID-OPAQUE", "outside", purl="pkg:pypi/%4"),
            advice("INPUT-ID-CONFLICT", "outside", purl="pkg:pypi/example-pkg"),
            advice("INPUT-ID-GIT", "example-pkg", events=({"introduced": "0"},)),
            advice("INPUT-ID-SEMVER", "example-pkg", events=({"introduced": "0"},)),
            advice("INPUT-ID-LIMIT", "example-pkg", events=({"introduced": "0"}, {"limit": "*"})),
            advice("INPUT-ID-TIMELINE", "example-pkg", events=({"introduced": "3"}, {"fixed": "2"})),
            advice("INPUT-ID-RANGE", "example-pkg", events=({"introduced": "not pep marker"},)),
            advice("INPUT-ID-VERSION", "example-pkg", exact=("not pep marker", "second bad value")),
            advice("INPUT-ID-NONE", "example-pkg"),
        ]
        for i, style in ((3, "GIT"), (4, "SEMVER")):
            cases[i]["affected"][0]["ranges"][0]["type"] = style
        overlap = advice("INPUT-ID-OVERLAP", "example-pkg", exact=("1.2", "not pep marker"),
                         events=({"introduced": "0"}, {"limit": "*"}))
        stage = report.scanner_manifest("uv.lock", LOCK)
        digest = lambda value: hashlib.sha256(value).hexdigest()

        def render(values):
            return "PyPI incomplete categories (advisories; may overlap): " + "; ".join(
                f"{label}={value}" for label, value in zip(labels, values)
            )

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "fixtures.zip"
            def evaluate(rows, hits):
                data = zip_bytes(rows)
                db.write_bytes(data)
                args = (LOCK, stage, db, scanner(hits), 0, STAMP, int(bool(hits)),
                        (digest(LOCK), digest(stage), digest(data)), NOW, Version)
                diagnostics = Counter()
                result = coverage.verify(*args, gap_counts=diagnostics)
                self.assertEqual(result, coverage.verify(*args))
                return result, coverage.diagnostic_line(diagnostics)
            for index, fixture in enumerate(cases):
                with self.subTest(category=labels[index]):
                    (label, stats), diagnostic = evaluate([other, fixture], {})
                    self.assertEqual((label, stats["unresolved"], stats["missing"], stats["extra"]),
                                     ("MISMATCH OR UNSUPPORTED", 1, 0, 0))
                    self.assertEqual(diagnostic, render([int(i == index) for i in range(10)]))
            hits = {("example-pkg", "1.2.0"): ["INPUT-ID-KEEP", "INPUT-ID-OVERLAP"]}
            (label, stats), diagnostic = evaluate([keep, other, *cases, overlap], hits)
            self.assertEqual((label, stats["unresolved"], stats["expected_tuples"], stats["scanner_tuples"],
                              stats["missing"], stats["extra"]), ("MISMATCH OR UNSUPPORTED", 11, 2, 2, 0, 0))
            self.assertEqual(diagnostic, render([1, 1, 1, 1, 1, 2, 1, 1, 2, 1]))

            # A single JSON advisory can repeat the same affected entry or
            # use more than one form for the same diagnostic category.
            repeat = dict(overlap, id="INPUT-ID-REPEAT", affected=(
                overlap["affected"] * 2 + cases[0]["affected"] * 2 + cases[2]["affected"] * 2
                + cases[1]["affected"] * 2
            ))
            repeat_hits = {("example-pkg", "1.2.0"): ["INPUT-ID-REPEAT"]}
            (label, stats), diagnostic = evaluate([other, repeat], repeat_hits)
            self.assertEqual((label, stats["unresolved"], stats["expected_tuples"],
                              stats["scanner_tuples"], stats["missing"], stats["extra"]),
                             ("MISMATCH OR UNSUPPORTED", 8, 1, 1, 0, 0))
            self.assertEqual(diagnostic, render([1, 1, 1, 0, 0, 1, 0, 0, 1, 0]))
            (label, stats), diagnostic = evaluate([other, repeat, cases[0]], repeat_hits)
            self.assertEqual((label, stats["unresolved"]), ("MISMATCH OR UNSUPPORTED", 9))
            self.assertEqual(diagnostic, render([2, 1, 1, 0, 0, 1, 0, 0, 1, 0]))

            for selector in ("?file_name=marker.whl", "#marker", "@1.2"):
                with self.subTest(same_name_selector=selector):
                    identity = advice("INPUT-ID-SAME", "Example.Pkg", exact=("1.2",),
                                      purl="pkg:pypi/Example_Pkg" + selector)
                    (label, stats), diagnostic = evaluate([other, identity], {})
                    self.assertEqual((label, stats["unresolved"], stats["expected_tuples"]),
                                     ("MISMATCH OR UNSUPPORTED", 1, 0))
                    self.assertEqual(diagnostic, render([0, 1] + [0] * 8))
            # Different bounded names or irreconcilable ecosystem still
            # conflict, even if the candidate selector is unsupported.
            for ecosystem, name in (("PyPI", "outside"), ("npm", "Example.Pkg")):
                identity = advice("INPUT-ID-DIFFERENT", name, exact=("1.2",),
                                  purl="pkg:pypi/Example_Pkg?file_name=marker.whl", environment=ecosystem)
                (label, stats), diagnostic = evaluate([other, identity], {})
                self.assertEqual((label, stats["unresolved"], stats["expected_tuples"]),
                                 ("MISMATCH OR UNSUPPORTED", 1, 0))
                self.assertEqual(diagnostic, render([0, 0, 1] + [0] * 7))
            (label, stats), diagnostic = evaluate([other], {})
            self.assertEqual((label, stats["unresolved"]), ("TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT", 0))
            self.assertEqual(diagnostic, render([0] * 10))
        print("all ten diagnostic categories independently labelled; record-level dedup, opaque selectors and verdict invariance verified")


    def test_identity_diagnostic_matrix_against_literal_archive_oracle(self):
        # Each expectation is a literal outcome of the policy, independently
        # enumerated for locked name, outside name, and foreign ecosystem.
        # (unresolved, known tuples, wildcard, opaque, conflict)
        none, hit, opaque, conflict = ((0, 0, 0, 0, 0), (0, 1, 0, 0, 0),
                                       (1, 0, 0, 1, 0), (1, 0, 0, 0, 1))
        absent = object()
        outside = advice("TEST-ACTIVE", "unrelated", exact=("9",))
        cases = (
            ("absent", absent, hit, none, none),
            ("null", None, opaque, none, none),
            ("number", 42, opaque, none, none),
            ("bool", False, opaque, none, none),
            ("array", ["pkg:npm/some-module"], opaque, none, none),
            ("object", {"name": "pkg:pypi/example-pkg"}, opaque, none, none),
            ("empty", "", opaque, none, none),
            ("blank", " \t\u2003", opaque, none, none),
            ("unknown format", "unknown:some-package", opaque, none, none),
            ("foreign blank name", "pkg:npm/", opaque, none, none),
            ("foreign malformed name", "pkg:npm/not valid", opaque, none, none),
            ("foreign malformed escape", "pkg:npm/%Q1", opaque, none, none),
            ("generic", "pkg:generic/example-pkg", opaque, none, none),
            ("too large to establish a foreign identity", "pkg:npm/" + "x" * 520, opaque, none, none),
            ("concrete foreign", "pkg:npm/some-module", conflict, none, none),
            ("foreign namespace and selector", "pkg:npm/%40org/some-module@2.2", conflict, none, none),
            ("typed PyPI no decodable name", "pkg:pypi/%Q1", opaque, opaque, opaque),
            ("typed PyPI exact", "pkg:pypi/example-pkg", hit, conflict, conflict),
            ("typed PyPI encoded", "pkg:pypi/EXAMPLE%2Dpkg", hit, conflict, conflict),
            ("typed PyPI same name, noncanonical", " PKG:/pypi/example-pkg ", opaque, conflict, conflict),
            ("typed PyPI same name, unsupported selector", "pkg:pypi/example-pkg#unknown", opaque, conflict, conflict),
            ("typed PyPI other name", "pkg:pypi/offscope", conflict, none, none),
            ("typed PyPI other name with unsupported selector", "pkg:pypi/offscope@2.1", conflict, none, none),
            ("typed PyPI hidden", " " * 550 + "pkg:pypi/example-pkg", opaque, opaque, opaque),
        )
        stage = report.scanner_manifest("uv.lock", LOCK)
        digest = lambda value: hashlib.sha256(value).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "archive.zip"
            for label, purl, locked, external, foreign in cases:
                for ecosystem, name, expected in (("PyPI", "EXAMPLE.Pkg", locked),
                                                 ("PyPI", "not-locked", external),
                                                 ("npm", "EXAMPLE.Pkg", foreign)):
                    with self.subTest(locator=label, ecosystem=ecosystem, name=name):
                        row = advice("TEST-KEY", name, exact=("1.2",), environment=ecosystem)
                        if purl is not absent:
                            row["affected"][0]["package"]["purl"] = purl
                        data = zip_bytes([outside, row])
                        db.write_bytes(data)
                        hits = {("example-pkg", "1.2.0"): ["TEST-KEY"]} if expected[1] else {}
                        args = (LOCK, stage, db, scanner(hits), 0, STAMP, int(bool(hits)),
                                (digest(LOCK), digest(stage), digest(data)), NOW, Version)
                        counters = Counter()
                        verdict, stats = coverage.verify(*args, gap_counts=counters)
                        self.assertEqual((verdict, stats), coverage.verify(*args))
                        self.assertEqual((stats["unresolved"], stats["expected_tuples"],
                                          counters["identity_wildcard"], counters["identity_opaque"],
                                          counters["identity_conflict"]), expected)
                        self.assertEqual((stats["missing"], stats["extra"]), (0, 0))
                        self.assertEqual(verdict, "MISMATCH OR UNSUPPORTED" if expected[0]
                                         else "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT")
        print(f"{3 * len(cases)} literal archive controls for locator shape and ecosystem")


# Real shell/isolated Python entrypoint test, with injectable network/container
# operations confined to a synthetic local fixture. Optional in ordinary CI:
# with a locally available exact wheel it needs no live network.
ADAPTER = r'''
import email.utils, json, os, shutil, sys
from pathlib import Path
root=Path(os.environ["FIXTURE"])
scenario=os.environ["SCENARIO"]
tool=Path(sys.argv[0]).name
args=sys.argv[1:]
with (root / "trace").open("a") as log:
    print(json.dumps([tool, *args]), file=log)
if tool=="git":
    if args==["rev-parse","HEAD"]:
        print("a"*40)
    elif args==["ls-tree","HEAD","--","uv.lock"]:
        print("100644 blob synthetic\tuv.lock")
    elif args==["show","HEAD:uv.lock"]:
        sys.stdout.buffer.write((root/"actual.lock").read_bytes())
    else:
        raise ValueError("unexpected inventory access")
elif tool=="curl":
    url=args[-1]
    if url=="https://osv-vulnerabilities.storage.googleapis.com/PyPI/all.zip":
        if scenario=="missing":
            raise SystemExit(22)
        shutil.copyfile(root/"db.zip",args[args.index("--output")+1])
        Path(args[args.index("--dump-header")+1]).write_text(
            "Last-Modified: "+email.utils.formatdate(usegmt=True)+"\n")
    elif url.endswith("/packaging-26.3-py3-none-any.whl") and url.startswith("https://files.pythonhosted.org/"):
        if scenario=="wrong-wheel":
            Path(args[args.index("--output")+1]).write_bytes(b"wrong")
        else:
            shutil.copyfile(root/"wheel",args[args.index("--output")+1])
    else:
        raise ValueError("unexpected network lane")
    sys.stdout.write("200")
elif tool=="timeout":
    if args[:2] not in (["120s","python3"],["180s","docker"]):
        raise ValueError("unexpected timeout command")
    os.execvp(args[1],args[1:])
elif tool=="docker":
    if args[0]=="pull":
        raise SystemExit(0)
    if args[0]!="run" or args[-1]!="/locks/uv.lock":
        raise ValueError("unexpected scanner lane")
    if scenario=="tamper":
        db=[a.split(",src=",1)[1].split(",dst=",1)[0] for a in args if ",dst=/db,readonly" in a][0]
        staged=Path(db)/"osv-scalibr/PyPI/all.zip"
        staged.chmod(0o600)
        with staged.open("ab") as archive:
            archive.write(b"changed after fingerprint")
    if scenario=="diagnostic":
        print("must-not-leak-fixture",file=sys.stderr)
    if scenario=="scanner-failure":
        raise SystemExit(42)
    print((root/"receipt.json").read_text())
    raise SystemExit(1 if scenario in ("findings", "findings-with-gap") else 0)
else:
    raise ValueError("unexpected adapter")
'''



class StatusModel(unittest.TestCase):
    def test_finite_status_partition_and_controls(self):
        # A table of accepted terminal witnesses, derived from the public
        # receipt contract. Every other tuple is an error. No implementation
        # branching or current stdout contributes to the oracle.
        columns = ("usable missing failed invalid".split(), "yes no invalid".split(),
                   "yes no unknown invalid".split())
        cases = list(itertools.product(*columns))
        witness = {
            ("usable", "yes", "yes"): ("MATCH", "yes"),
            ("usable", "yes", "no"): ("VERIFIED_NO_MATCH", "no"),
            ("usable", "no", "yes"): ("UNVERIFIED", "yes"),
            ("usable", "no", "no"): ("UNVERIFIED", "no"),
            ("missing", "no", "unknown"): ("UNVERIFIED", "unknown"),
        }
        document = (ROOT / "scripts/report-osv.sh").read_text()
        marker = "emit_pypi_status() {\n"
        function = marker + document.split(marker, 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        def check(shell):
            commands = shell + 'while (( $# )); do emit_pypi_status "$1" "$2" "$3"; shift 3; done'
            argv = [item for case in cases for item in case]
            result = subprocess.run(("/usr/bin/bash", "-ec", commands, "statuses", *argv),
                                    capture_output=True, text=True, check=True, timeout=10)
            self.assertEqual(result.stderr, "")
            expected = ["uv.lock status: %s; observed_findings=%s" %
                        witness.get(case, ("SCANNER_ERROR", "unknown")) for case in cases]
            self.assertEqual(result.stdout.splitlines(), expected)
        self.assertEqual(set(value[0] for value in witness.values()) | {"SCANNER_ERROR"},
                         {"MATCH", "VERIFIED_NO_MATCH", "UNVERIFIED", "SCANNER_ERROR"})
        check(function)
        for before, after in (
            ("usable:yes:yes) state=MATCH", "usable:yes:yes) state=UNVERIFIED"),
            ("usable:yes:no) state=VERIFIED_NO_MATCH", "usable:yes:no) state=MATCH"),
            ("state=UNVERIFIED ;;", "state=VERIFIED_NO_MATCH ;;"),
            ("state=SCANNER_ERROR; observed=unknown", "state=UNVERIFIED; observed=unknown"),
            ("state=UNVERIFIED ;;", "state=UNVERIFIED; observed=no ;;"),
        ):
            self.assertIn(before, function)
            with self.assertRaises(AssertionError):
                check(function.replace(before, after, 1))
        print(f"{len(cases)} status cases and five classified control mutants rejected")


class Runner(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("OSV_PINNED_TEST_WHEEL"), "exact packaging wheel is optional for runner integration")
    def test_actual_runner_binds_same_run_evidence(self):
        wheel = Path(os.environ["OSV_PINNED_TEST_WHEEL"]).resolve()
        self.assertEqual(hashlib.sha256(wheel.read_bytes()).hexdigest(), coverage.WHEEL_SHA)
        clean = advice("TEST-OTHER", "outside", exact=("1.2",))
        found = advice("TEST-FINDING", "example-pkg", exact=("1.2",))
        opaque = advice("INPUT-ID-RUNNER-NO-LEAK", "example-pkg", exact=("invalid version marker",))
        scenarios = {
            "opaque": (2, "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)", [clean, opaque], {}),
            "clean": (0, "NO KNOWN FINDINGS", [clean], {}),
            "findings": (0, "FINDINGS", [found], {("example-pkg", "1.2.0"): ["TEST-FINDING"]}),
            "mismatch": (2, "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)", [found], {}),
            "missing": (2, "NOT SCANNED", [clean], {}),
            "wrong-wheel": (2, "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)", [clean], {}),
            "tamper": (2, "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)", [clean], {}),
            "diagnostic": (2, "NOT SCANNED", [clean], {}),
            "scanner-failure": (2, "NOT SCANNED", [clean], {}),
            "findings-with-gap": (2, "FINDINGS (advisory match coverage unverified)",
                                  [found, opaque], {("example-pkg", "1.2.0"): ["TEST-FINDING"]}),
        }
        status_lines = {
            "opaque": "UNVERIFIED; observed_findings=no",
            "clean": "VERIFIED_NO_MATCH; observed_findings=no",
            "findings": "MATCH; observed_findings=yes",
            "mismatch": "UNVERIFIED; observed_findings=no",
            "missing": "UNVERIFIED; observed_findings=unknown",
            "wrong-wheel": "UNVERIFIED; observed_findings=no",
            "tamper": "UNVERIFIED; observed_findings=no",
            "diagnostic": "SCANNER_ERROR; observed_findings=unknown",
            "scanner-failure": "SCANNER_ERROR; observed_findings=unknown",
            "findings-with-gap": "UNVERIFIED; observed_findings=yes",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scratch").mkdir()
            scripts = root / "scripts"
            scripts.mkdir()
            original = (ROOT / "scripts/report-osv.sh").read_text()
            shell = scripts / "report-osv.sh"
            helpers = root / "verification/osv-report"
            helpers.mkdir(parents=True)
            for name in ("report.py", "pypi-coverage.py"):
                shutil.copyfile(FILE.with_name(name), helpers / name)
            shutil.copyfile(wheel, root / "wheel")
            (root / "actual.lock").write_bytes(LOCK)
            bin_path = root / "bin"
            bin_path.mkdir()
            for command in ("git", "curl", "timeout", "docker"):
                target = bin_path / command
                target.write_text("#!" + sys.executable + "\n" + ADAPTER)
                target.chmod(0o700)
            for command in ("mktemp", "mkdir", "rm", "cut", "chmod", "cmp", "sha256sum"):
                (bin_path / command).symlink_to("/usr/bin/" + command)
            (bin_path / "python3").symlink_to(sys.executable)
            def invoke(scenario, source=original):
                want_status, label, rows, hits = scenarios[scenario]
                (root / "trace").unlink(missing_ok=True)
                shell.write_text(source)
                (root / "db.zip").write_bytes(zip_bytes(rows))
                (root / "receipt.json").write_bytes(scanner(hits))
                proc = subprocess.run(("/usr/bin/bash", str(shell), "--pypi-only"), cwd=root,
                                      env=dict(PATH=str(bin_path), TMPDIR=str(root / "scratch"),
                                               FIXTURE=str(root), SCENARIO=scenario),
                                      capture_output=True, stdin=subprocess.DEVNULL, timeout=15, check=False, text=True)
                trace = [json.loads(row) for row in (root / "trace").read_text().splitlines()]
                self.assertEqual([row[-1] for row in trace if row[0]=="curl"],
                                 ["https://osv-vulnerabilities.storage.googleapis.com/PyPI/all.zip"] +
                                 ([] if scenario=="missing" else [next(row[-1] for row in trace
                                                                     if row[0]=="curl" and row[-1].endswith(".whl"))]))
                scans = [row for row in trace if row[:2] == ["docker", "run"]]
                self.assertEqual(len(scans), int(scenario != "missing"))
                if scans:
                    self.assertIn("--network=none", scans[0])
                    self.assertIn("--read-only", scans[0])
                self.assertNotIn("must-not-leak-fixture", proc.stdout + proc.stderr)
                self.assertNotIn("INPUT-ID-RUNNER-NO-LEAK", proc.stdout + proc.stderr)
                self.assertNotIn("invalid version marker", proc.stdout + proc.stderr)
                if scenario in ("clean", "opaque"):
                    self.assertIn("PyPI incomplete categories (advisories; may overlap): ", proc.stdout)
                    self.assertIn(f"explicit_version_format={int(scenario == 'opaque')}", proc.stdout)
                self.assertEqual(proc.stderr, "")
                self.assertIn("package-lock.json: NOT SCANNED", proc.stdout)
                self.assertEqual(proc.returncode, want_status, proc.stdout)
                self.assertIn("uv.lock: " + label, proc.stdout)
                self.assertEqual([line for line in proc.stdout.splitlines() if line.startswith("uv.lock status: ")],
                                 ["uv.lock status: " + status_lines[scenario]])
            for scenario in scenarios:
                invoke(scenario)
            with self.assertRaises(AssertionError):
                invoke("mismatch", original.replace('exit "$((incomplete * 2))"', "exit 0"))
            print("actual Bash/isolated-Python entrypoint: 10 synthetic runs; false-clean mutation rejected")


if __name__ == "__main__":
    unittest.main(verbosity=2)
