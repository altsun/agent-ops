"""Synthetic v2 dossier adapter for the existing offline P0 classifier."""
import json
import re
import runpy
import sys
from collections import defaultdict
from pathlib import Path

P0 = runpy.run_path(str(Path(__file__).resolve().parents[1] / "lifecycle_guard.py"))
REQUIRE, DAY = P0["require"], P0["day"]
FORMAT = "agent-ops/lifecycle-model-fixture-v2"
FIELDS = {"format", "synthetic", "as_of", "subject", "receipts"}
SUBJECT = ("provider", "model_id", "channel", "surface", "region")
CHANNELS = ("api", "copilot", "local")
SLUG = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}\Z", re.ASCII)
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,95}\Z", re.ASCII)
RECEIPT = {"subject", "status", "precision", "effective_date", "notice_date",
           "shutdown_date", "replacement", "provenance"}
PROVENANCE = {"published", "observed", "source_url", "source_sha256",
              "snapshot_b64", "lineage", "role"}
TARGET = ["synthetic", "candidate", "dossier-v2", "global"]
FOREIGN = ["synthetic", "foreign", "dossier-v2", "global"]


def identity(value):
    REQUIRE(type(value) is dict and value.keys() == set(SUBJECT))
    REQUIRE(all(type(value[k]) is str for k in SUBJECT))
    REQUIRE(value["channel"] in CHANNELS and MODEL.fullmatch(value["model_id"]))
    REQUIRE(all(SLUG.fullmatch(value[k]) for k in ("provider", "surface", "region")))
    return tuple(value[k] for k in SUBJECT)


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def adapt(receipt, key):
    REQUIRE(type(receipt) is dict and receipt.keys() == RECEIPT)
    subject_key = identity(receipt["subject"])
    status = receipt["status"]
    REQUIRE(type(status) is str and status in P0["KINDS"])
    precision = receipt["precision"]
    REQUIRE(type(precision) is str and precision in ("ambiguous", "earliest", "exact"))
    field, absent = ("shutdown_date", "effective_date") if status == "shutdown" else (
        "effective_date", "shutdown_date")
    REQUIRE(receipt[absent] is None)
    when = receipt[field]
    if precision == "ambiguous":
        REQUIRE(when is None)
    else:
        DAY(when)
    notice = receipt["notice_date"]
    replacement = receipt["replacement"]
    if replacement is not None:
        REQUIRE(identity(replacement) != subject_key)
    provenance = receipt["provenance"]
    REQUIRE(type(provenance) is dict and provenance.keys() == PROVENANCE)
    if notice is not None:
        REQUIRE(DAY(notice) <= DAY(provenance["published"]))
    # P0 considers only equality with its target. Collapse non-target subjects
    # into a separate class, after validation, without hashing/normalizing IDs.
    projected = dict(provenance, scope=TARGET if subject_key == key else FOREIGN,
                     kind=status, precision=precision, effective=when)
    cite = {k: v for k, v in provenance.items() if k != "snapshot_b64"}
    evidence = dict(receipt, provenance=cite)
    metadata = {k: receipt[k] for k in
                ("status", "precision", "notice_date", "effective_date",
                 "shutdown_date", "replacement")}
    return projected, evidence, metadata


def report(reason, *, classification=("unknown",), attention="review",
           subject=None, as_of=None, provenance=(), milestones=(), scheduled=(), bounds=()):
    return {"schema": "agent-ops/lifecycle-model-report-v2", "subject": subject,
            "as_of": as_of, "attention": attention, "classification": list(classification),
            "reason": reason, "milestones": list(milestones), "provenance": list(provenance),
            "scheduled": list(scheduled), "earliest_bounds": list(bounds)}


def evaluate(dossier):
    try:
        REQUIRE(type(dossier) is dict and dossier.keys() == FIELDS
                and dossier["format"] == FORMAT and dossier["synthetic"] is True)
        as_of = DAY(dossier["as_of"])
        key = identity(dossier["subject"])
        receipts = dossier["receipts"]
        REQUIRE(type(receipts) is list and len(receipts) <= P0["MAX_RECEIPTS"])
        rows = [adapt(r, key) for r in receipts]
    except (ValueError, TypeError):
        return report("malformed-or-stale-evidence")

    p0 = P0["classify"]({"format": "agent-ops/lifecycle-fixture-v1", "synthetic": True,
                         "scope": TARGET, "as_of": as_of.isoformat(),
                         "receipts": [p for p, _, _ in rows]})
    if not p0["provenance"]:
        return report(p0["reason"])
    citations = {}
    details = defaultdict(dict)
    for p, e, m in rows:
        if p["scope"] == TARGET:
            citations[encode(e)] = e
            details[m["status"]][encode(m)] = m
    common = {"subject": dossier["subject"], "as_of": as_of.isoformat(),
                  "provenance": [citations[k] for k in sorted(citations)]}
    if any(len(variants) != 1 for variants in details.values()):
        return report("conflicting-milestone-metadata", **common)

    # Never expose an unverified replacement as advice. Metadata only appears
    # for claims the existing P0 evidence gate actually classified/scheduled.
    valid_kinds = set(p0["classification"]) - {"unknown"}
    for kind, _ in p0["earliest_bounds"] + p0["scheduled"]:
        valid_kinds.add(kind)
    milestones = [next(iter(details[k].values())) for k in sorted(valid_kinds)]
    return report(p0["reason"], classification=p0["classification"],
                  attention=p0["attention"], milestones=milestones,
                  scheduled=p0["scheduled"], bounds=p0["earliest_bounds"], **common)


def main():
    try:
        raw = sys.stdin.buffer.read(P0["MAX_INPUT"] + 1)
        REQUIRE(len(raw) <= P0["MAX_INPUT"])
        value = json.loads(raw.decode("utf-8"),
                           object_pairs_hook=P0["no_duplicates"],
                           parse_constant=P0["no_constants"])
        result = evaluate(value)
    except (ValueError, TypeError, RecursionError):
        result = report("malformed-or-stale-evidence")
    print(encode(result))
    return 0 if result["attention"] == "observe" else 2


if __name__ == "__main__":
    sys.exit(main())
