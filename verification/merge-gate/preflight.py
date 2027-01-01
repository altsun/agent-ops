#!/usr/bin/env python3
"""Agent-side merge preflight; refuses ELIGIBLE=false and writes a report."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run import main as run_main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--policy-revision", default="local")
    parser.add_argument("--expected-head-sha")
    parser.add_argument("--trusted-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--api-url", default="https://api.github.com")
    args = parser.parse_args(argv)
    argv_out = [
            "--repo", args.repo,
            "--pr", str(args.pr),
            "--output", str(args.output),
            "--policy-revision", args.policy_revision,
            "--trusted-root", str(args.trusted_root),
            "--api-url", args.api_url,
            "--preflight",
    ]
    if args.expected_head_sha:
        argv_out.extend(["--expected-head-sha", args.expected_head_sha])
    return run_main(argv_out)


if __name__ == "__main__":
    raise SystemExit(main())
