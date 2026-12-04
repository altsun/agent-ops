"""Prepare, collect and compare offline synthetic evidence from two devices."""

import argparse
import json
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

SCRIPTS = Path(__file__).resolve().parent
SLOTS = ("a", "b")


def read_json(path):
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("expected_json_object")
    return value


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(value, indent=2, sort_keys=True) + "\n")


def verify_commit(distribution, catalog, commit):
    if not catalog.is_dir() or not distribution["COMMIT"].fullmatch(commit):
        raise ValueError("local_catalog_and_full_commit_required")
    resolved = distribution["git_local"](catalog, "rev-parse", "--verify", f"{commit}^{{commit}}")
    if resolved != commit:
        raise ValueError("catalog_commit_mismatch")


def validate_plan(plan, distribution):
    ids = [plan["run_id"], *(plan["devices"][slot] for slot in SLOTS)]
    if (plan["schema_version"] != 1
            or not distribution["COMMIT"].fullmatch(plan["catalog_commit"])
            or any(str(UUID(value, version=4)) != value for value in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("invalid_plan")


def collect_native(codex, device_id):
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "probe-codex-instructions.py"), "--codex", str(codex),
         "--device-id", device_id, "--offline-confirmed"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        encoding="utf-8", timeout=270,
    )
    try:
        report = json.loads(result.stdout)
    except ValueError:
        report = None
    if not isinstance(report, dict) or (result.returncode == 0) != (report.get("observed") is True):
        return {"observed": False, "error": "native_probe_failed"}
    return report


def native_status(report, device_id, system, cases):
    if report is None:
        return "skipped"
    if (
        report.get("schema_version") != 1
        or report.get("evidence") != "native_cli_with_synthetic_provider"
        or report.get("probe_device_id") != device_id
        or report.get("os") != system
        or report.get("external_egress_isolation") != "operator_confirmed_not_verified_by_script"
        or report.get("observed") is not True
        or not re.fullmatch(
            r"codex-cli [0-9]+(?:\.[0-9]+)+(?:[-+][a-zA-Z0-9.+-]+)?",
            str(report.get("version")),
        )
        or set(report.get("cases", {})) != set(cases)
    ):
        return "failed"
    for name, case in cases.items():
        expected = case[-1]
        observed = report["cases"][name]
        if (
            observed.get("observed") is not True
            or observed.get("expected") != expected
            or observed.get("observed_orders") != [expected]
            or observed.get("exit_code") != 0
            or observed.get("unexpected_http_count") != 0
        ):
            return "failed"
    return "passed"


def compare(plan, bundles, distribution, cases):
    by_slot = {bundle["slot"]: bundle for bundle in bundles}
    if set(by_slot) != set(SLOTS):
        raise ValueError("expected_both_device_slots")
    reports = []
    native = {}
    for slot in SLOTS:
        bundle = by_slot[slot]
        report = bundle["distribution"]
        device_id = plan["devices"][slot]
        if (
            bundle["schema_version"] != 1
            or bundle["run_id"] != plan["run_id"]
            or report["probe_device_id"] != device_id
            or report["catalog_commit"] != plan["catalog_commit"]
        ):
            raise ValueError("bundle_does_not_match_plan")
        reports.append(report)
        native[slot] = native_status(bundle["instructions"], device_id, report["os"], cases)
    rendered = distribution["compare"](*reports)
    return {
        "run_id": plan["run_id"],
        "catalog_commit": plan["catalog_commit"],
        "distribution": rendered,
        "native": native,
        "observed": rendered["observed"] and "failed" not in native.values(),
        "native_complete": all(status == "passed" for status in native.values()),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--catalog", type=Path, default=Path("."))
    prepare.add_argument("--commit", required=True)
    prepare.add_argument("--plan", type=Path, required=True)
    collect = commands.add_parser("collect")
    collect.add_argument("--catalog", type=Path, default=Path("."))
    collect.add_argument("--plan", type=Path, required=True)
    collect.add_argument("--slot", choices=SLOTS, required=True)
    collect.add_argument("--output", type=Path, required=True)
    collect.add_argument("--codex", type=Path, help="Trusted native Codex executable path")
    collect.add_argument("--offline-confirmed", action="store_true",
                         help="Confirm OS-level external network isolation with loopback enabled")
    check = commands.add_parser("compare")
    check.add_argument("--plan", type=Path, required=True)
    check.add_argument("first", type=Path)
    check.add_argument("second", type=Path)
    args = parser.parse_args(argv)

    if args.command == "collect" and bool(args.codex) != args.offline_confirmed:
        parser.error("Native collection requires both --codex and --offline-confirmed")
    if args.command == "collect" and args.codex is not None:
        if not args.codex.is_file() or (os.name == "nt" and args.codex.suffix.lower() != ".exe"):
            parser.error("--codex must point to the trusted native executable")

    try:
        distribution = runpy.run_path(str(SCRIPTS / "probe-config-distribution.py"))
        if args.command == "prepare":
            verify_commit(distribution, args.catalog, args.commit)
            write_json(args.plan, {"schema_version": 1, "run_id": str(uuid4()),
                                   "catalog_commit": args.commit,
                                   "devices": {slot: str(uuid4()) for slot in SLOTS}})
            return 0

        plan = read_json(args.plan)
        validate_plan(plan, distribution)
        cases = runpy.run_path(str(SCRIPTS / "probe-codex-instructions.py"))["CASES"]
        if args.command == "compare":
            result = compare(plan, [read_json(args.first), read_json(args.second)],
                             distribution, cases)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["observed"] else 1

        if args.output.exists():
            raise ValueError("output_exists")
        verify_commit(distribution, args.catalog, plan["catalog_commit"])
        device_id = plan["devices"][args.slot]
        eol = "crlf" if os.name == "nt" else "lf"
        report = distribution["make_report"](args.catalog, plan["catalog_commit"], device_id, eol)
        instructions = None
        if args.codex is not None and report["observed"]:
            instructions = collect_native(args.codex.resolve(), device_id)
        write_json(args.output, {"schema_version": 1, "run_id": plan["run_id"],
                                 "slot": args.slot, "distribution": report,
                                 "instructions": instructions})
        status = native_status(instructions, device_id, report["os"], cases)
        print(json.dumps({"distribution_observed": report["observed"], "native": status}))
        return 0 if report["observed"] and status != "failed" else 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        print("Probe workflow failed. Check local commit, JSON inputs and unused output paths.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
