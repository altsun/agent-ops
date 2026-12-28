"""Offline v3 curator preview; all output is review-only, never a gate."""

import hashlib
import json
import re
import runpy
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
P0 = runpy.run_path(str(ROOT.parent / "lifecycle_guard.py"))
DAY = P0["day"]
BASE = "a46be76deccf537d16f04299409f5acd2d7287dd"
FIELDS = {
    "scope",
    "milestone",
    "precision",
    "date",
    "replacement",
    "lineage",
    "url",
    "excerpt",
    "observed",
    "published",
    "mode",
    "role",
    "sha256",
}
KINDS = {
    "eol",
    "support_end",
    "maintenance",
    "deprecation",
    "create_block",
    "update_block",
    "route",
    "picker_removal",
    "access_block",
    "shutdown",
}
HOSTS = {
    "lwn.net",
    "ubuntu.com",
    "www.debian.org",
    "github.com",
    "docs.aws.amazon.com",
    "aistudio.google.com",
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def digest(x):
    return hashlib.sha256(
        canonical({k: v for k, v in x.items() if k != "sha256"}).encode()
    ).hexdigest()


def bind(x):
    return dict(x, sha256=digest(x))


def scope(v):
    require(
        type(v) is list and len(v) == 5 and all(type(x) is str and 0 < len(x) <= 100 for x in v),
        "scope",
    )
    return tuple(v)


def verify(r, asof):
    require(
        type(r) is dict and set(r) == FIELDS and digest(r) == r["sha256"], "projection integrity"
    )
    scope(r["scope"])
    require(r["milestone"] in KINDS, "milestone")
    observed = DAY(r["observed"])
    require(observed <= asof and (asof - observed).days <= 7, "observation window")
    if r["published"] is not None:
        require(DAY(r["published"]) <= observed, "published")
    precision = r["precision"]
    val = r["date"]
    if precision in ("exact", "earliest"):
        DAY(val)
    elif precision == "month":
        require(type(val) is str and bool(re.fullmatch(r"\d{4}-\d{2}", val)), "month")
        DAY(val + "-01")
    else:
        require(precision == "unknown" and val is None, "unknown date")
    require(
        r["mode"] in ("documentary", "synthetic") and r["role"] in ("primary", "independent"),
        "mode",
    )
    require(
        type(r["lineage"]) is str
        and bool(r["lineage"])
        and type(r["excerpt"]) is str
        and 0 < len(r["excerpt"]) <= 1000,
        "lineage",
    )
    u = urlsplit(r["url"])
    require(
        u.scheme == "https"
        and u.netloc == u.hostname
        and not u.query
        and (
            u.hostname in HOSTS if r["mode"] == "documentary" else u.hostname.endswith(".example")
        ),
        "source",
    )
    require(
        r["replacement"] is None or type(r["replacement"]) is str and r["milestone"] == "route",
        "replacement",
    )


def classify(rows, target, kind, asof, mutant="none"):
    try:
        t = scope(target)
        d = DAY(asof)
        require(type(rows) is list and len(rows) <= 32 and kind in KINDS, "dossier")
        for r in rows:
            verify(r, d)
        selected = [
            r
            for r in rows
            if r["milestone"] == kind and (scope(r["scope"]) == t or mutant == "ignore_scope")
        ]
        if not selected:
            return ("unknown", "none")
        if mutant != "ignore_source_binding":
            for field in ("url", "excerpt"):
                bindings = {}
                for r in selected:
                    bindings.setdefault(r[field], set()).add(r["lineage"])
                if any(len(v) != 1 for v in bindings.values()):
                    return ("source_conflict", "none")
        vals = {(r["precision"], r["date"], r["replacement"]) for r in selected}
        if len(vals) != 1 and mutant != "ignore_conflict":
            return ("conflict", "none")
        precision, value, replacement = sorted(vals, key=repr)[0]
        if any(r["mode"] == "documentary" for r in selected):
            basis = "documentary_only"
        else:
            prim = [r for r in selected if r["role"] == "primary"]
            indep = [r for r in selected if r["role"] == "independent"]
            corroborated = any(
                (p["lineage"] != i["lineage"] or mutant == "count_mirror")
                and p["url"] != i["url"]
                and p["excerpt"] != i["excerpt"]
                for p in prim
                for i in indep
            )
            basis = "synthetic_corroborated" if corroborated else "synthetic_unconfirmed"
        if basis == "synthetic_unconfirmed":
            return ("unknown", basis)
        if precision == "unknown":
            state = "date_unknown"
        elif precision == "month":
            state = "month_only"
        elif precision == "earliest" and mutant != "earliest_exact":
            state = "lower_bound_only"
        elif DAY(value) > d and mutant != "future_effective":
            state = "scheduled"
        else:
            state = "effective"
        return (state, basis)
    except (ValueError, TypeError, AttributeError, KeyError):
        return ("invalid", "none")


def synthetic(target, precision, val, role, lineage, url, excerpt, mode="synthetic"):
    return bind(
        dict(
            scope=target,
            milestone="shutdown",
            precision=precision,
            date=val,
            replacement=None,
            lineage=lineage,
            url=url,
            excerpt=excerpt,
            observed="2026-12-28",
            published=None,
            mode=mode,
            role=role,
        )
    )


def documentary_key(row):
    return (
        *scope(row["scope"]),
        row["milestone"],
        row["precision"],
        row["date"],
        row["replacement"],
    )


def documentary_inventory(rows, expected, omit=None):
    def project(key):
        return tuple(value for index, value in enumerate(key) if index != omit)

    if type(rows) is not list or len(rows) != len(expected):
        return False
    keys = [project(documentary_key(row)) for row in rows]
    return sorted(keys, key=repr) == sorted((project(key) for key in expected), key=repr)


def main():
    if not __debug__:
        raise SystemExit("v3 verification requires assertions enabled")
    # Literal labels and expected timeline outcomes; does not consult classifier.
    target = ["kernel", "5.15", "upstream", "stable", "all"]
    foreign = ["canonical", "5.15", "downstream", "stable", "all"]
    cases = [
        ("unknown", None, "date_unknown"),
        ("month", "2026-12", "month_only"),
        ("earliest", "2026-12-01", "lower_bound_only"),
        ("earliest", "2026-12-28", "lower_bound_only"),
        ("earliest", "2027-01-01", "lower_bound_only"),
        ("exact", "2026-12-01", "effective"),
        ("exact", "2026-12-28", "effective"),
        ("exact", "2027-01-01", "scheduled"),
    ]
    mutants = {
        k: 0
        for k in (
            "ignore_scope",
            "ignore_conflict",
            "count_mirror",
            "earliest_exact",
            "future_effective",
            "ignore_source_binding",
        )
    }
    checked = fp = fn = 0
    outcomes = {}
    for precision, val, state in cases:
        p = synthetic(target, precision, val, "primary", "a", "https://a.example/note/a", "primary")
        i = synthetic(
            target, precision, val, "independent", "b", "https://b.example/note/b", "independent"
        )
        mirror = synthetic(
            target, precision, val, "independent", "a", "https://b.example/note/b", "mirror"
        )
        other = synthetic(
            foreign, precision, val, "independent", "b", "https://b.example/note/b", "independent"
        )
        conflict = synthetic(
            target, "exact", "2028-01-01", "independent", "b", "https://b.example/note/b", "other"
        )
        broken = dict(i, sha256="0" * 64)
        documentary = [
            bind(
                dict(
                    x,
                    mode="documentary",
                    lineage="same-publisher",
                    url="https://github.com/nodejs/Release",
                )
            )
            for x in (p, i)
        ]
        url_conflict = bind(dict(i, url=p["url"]))
        copy_conflict = bind(dict(i, excerpt=p["excerpt"]))
        stale = bind(dict(i, observed="2026-12-20"))
        false_host = bind(dict(i, url="https://foreign.invalid/note/a"))
        profiles = [
            ([], ("unknown", "none")),
            ([p], ("unknown", "synthetic_unconfirmed")),
            ([p, i], (state, "synthetic_corroborated")),
            ([p, mirror], ("unknown", "synthetic_unconfirmed")),
            ([p, other], ("unknown", "synthetic_unconfirmed")),
            ([p, conflict], ("conflict", "none")),
            ([p, broken], ("invalid", "none")),
            (documentary, (state, "documentary_only")),
            ([p, url_conflict], ("source_conflict", "none")),
            ([p, copy_conflict], ("source_conflict", "none")),
            ([p, stale], ("invalid", "none")),
            ([p, false_host], ("invalid", "none")),
        ]
        for rs, exp in profiles:
            for ordered in (rs, list(reversed(rs))):
                got = classify(ordered, target, "shutdown", "2026-12-28")
                checked += 1
                outcomes[exp[0]] = outcomes.get(exp[0], 0) + 1
                if got != exp:
                    if got[0] in (
                        "effective",
                        "scheduled",
                        "lower_bound_only",
                        "month_only",
                        "date_unknown",
                    ):
                        fp += 1
                    else:
                        fn += 1
                for m in mutants:
                    if classify(ordered, target, "shutdown", "2026-12-28", m) != exp:
                        mutants[m] += 1
    rows = json.loads((ROOT / "observations.json").read_text(encoding="utf-8"))
    # Independently transcribed literal documentary expectations; not derived
    # from observation fields, their hashes, or the classifier. The dates
    # and replacement labels are reviewed projections, not authenticated sources.
    expected = {
        (
            "kernel",
            "5.10.y",
            "upstream",
            "stable",
            "all",
            "eol",
            "exact",
            "2026-12-01",
            None,
        ): "effective",
        (
            "kernel",
            "5.15.y",
            "upstream",
            "stable",
            "all",
            "eol",
            "exact",
            "2026-12-01",
            None,
        ): "effective",
        (
            "canonical",
            "5.15",
            "downstream",
            "ubuntu-22.04-ga",
            "standard",
            "support_end",
            "month",
            "2027-05",
            None,
        ): "month_only",
        (
            "debian",
            "11-bullseye",
            "downstream",
            "debian-lts",
            "standard",
            "support_end",
            "exact",
            "2026-08-31",
            None,
        ): "effective",
        (
            "nodejs",
            "22.x",
            "upstream",
            "release",
            "all",
            "maintenance",
            "exact",
            "2025-10-21",
            None,
        ): "effective",
        (
            "nodejs",
            "22.x",
            "upstream",
            "release",
            "all",
            "eol",
            "exact",
            "2027-04-30",
            None,
        ): "scheduled",
        (
            "aws",
            "nodejs22.x",
            "managed",
            "lambda-al2023",
            "published-runtime-table",
            "deprecation",
            "exact",
            "2027-05-30",
            None,
        ): "scheduled",
        (
            "aws",
            "nodejs22.x",
            "managed",
            "lambda-al2023",
            "published-runtime-table",
            "create_block",
            "exact",
            "2027-07-29",
            None,
        ): "scheduled",
        (
            "aws",
            "nodejs22.x",
            "managed",
            "lambda-al2023",
            "published-runtime-table",
            "update_block",
            "exact",
            "2027-08-31",
            None,
        ): "scheduled",
        (
            "google",
            "gemini-2.5-pro",
            "api",
            "gemini-developer-api",
            "all",
            "route",
            "exact",
            "2026-12-01",
            "gemini-3.8-flash",
        ): "effective",
        (
            "google",
            "gemini-2.5-pro",
            "picker",
            "ai-studio",
            "all",
            "picker_removal",
            "unknown",
            None,
            None,
        ): "date_unknown",
        (
            "google",
            "gemini-4-argon",
            "api",
            "gemini-developer-api",
            "existing",
            "route",
            "exact",
            "2026-12-15",
            "gemini-4-carbon",
        ): "effective",
        (
            "google",
            "gemini-4-argon",
            "api",
            "gemini-developer-api",
            "new",
            "access_block",
            "unknown",
            None,
            None,
        ): "date_unknown",
        (
            "google",
            "gemini-3.1-flash-tts-preview",
            "api",
            "gemini-developer-api",
            "all",
            "shutdown",
            "earliest",
            "2027-01-30",
            None,
        ): "lower_bound_only",
    }
    require(documentary_inventory(rows, expected), "full documentary inventory")
    require(documentary_inventory(list(reversed(rows)), expected), "reverse inventory")
    # Each control changes exactly one literal field, recomputes the record
    # digest, and is structurally admissible. Neither integrity nor parse
    # failure can explain the expected inventory rejection. Distinct
    # dates deliberately stay in the same temporal phase.
    changes = [
        ("provider", 0, 0, "other-provider"),
        ("product", 0, 1, "5.10.z"),
        ("layer", 0, 2, "downstream"),
        ("channel", 9, 3, "vertex-ai"),
        ("cohort", 11, 4, "new"),
        ("milestone", 0, 5, "maintenance"),
        ("precision", 13, 6, "exact"),
        ("date", 9, 7, "2026-12-02"),
        ("replacement", 11, 8, "gemini-other"),
    ]
    identity_mutants = {}
    identity_negative = 0
    for label, index, field, alternate in changes:
        changed = dict(rows[index])
        if field < 5:
            changed["scope"] = list(changed["scope"])
            changed["scope"][field] = alternate
        else:
            changed[("milestone", "precision", "date", "replacement")[field - 5]] = alternate
        changed = bind(changed)
        verify(changed, DAY("2026-12-28"))
        require(
            sum(
                a != b
                for a, b in zip(documentary_key(rows[index]), documentary_key(changed), strict=True)
            )
            == 1,
            "one changed literal field",
        )
        altered = list(rows)
        altered[index] = changed
        identity_mutants[label] = 0
        for ordered in (altered, list(reversed(altered))):
            require(not documentary_inventory(ordered, expected), f"reject altered {label}")
            identity_negative += 1
            # Deliberately omit exactly the challenged column. The
            # weakened inventory must accept, demonstrating non-vacuity.
            require(documentary_inventory(ordered, expected, omit=field), f"detect omitted {label}")
            identity_mutants[label] += 1
    for altered in (rows[:-1], rows[:-1] + [rows[0]]):
        for ordered in (altered, list(reversed(altered))):
            require(not documentary_inventory(ordered, expected), "missing or duplicate identity")
            identity_negative += 1
    known = []
    for r in rows:
        key = documentary_key(r)
        result = classify(rows, r["scope"], r["milestone"], "2026-12-28")
        require(
            result == (expected[key], "documentary_only"),
            "actual projection matches recorded review-only expectation",
        )
        known.append(
            {
                "scope": r["scope"],
                "milestone": r["milestone"],
                "precision": r["precision"],
                "date": r["date"],
                "replacement": r["replacement"],
                "state": result[0],
                "basis": result[1],
            }
        )
    require(fp == fn == 0 and all(mutants.values()), "oracle/mutation failure")
    print(
        json.dumps(
            {
                "status": "PASS",
                "base": BASE,
                "attention": "review",
                "worlds": checked,
                "outcomes": outcomes,
                "fp": fp,
                "fn_or_other_mismatch": fn,
                "modeled_mutants": mutants,
                "documentary_observations": known,
                "documentary_identity_positive": 2,
                "documentary_identity_negative": identity_negative,
                "documentary_identity_modeled_mutants": identity_mutants,
                "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "projection_sha256": hashlib.sha256(
                    (ROOT / "observations.json").read_bytes()
                ).hexdigest(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
