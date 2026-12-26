"""Recompute the two baseline semantic digests from the pinned Git object."""
import hashlib
import json
import subprocess
from pathlib import Path

import yaml

BASE = "18268a05b489dc9f58d97c24ce047ea369fd4a9d"
EXPECTED = {
    "compose": "4a6a771be8f0ab206801264309d63cc1b11987ad083a9965a4a6f30e1c09d9ab",
    "ci": "9e75b8c55b76e5c8a740bb2ac7de66d2cd70d67581c6d51ee364d041e94fdaf9",
}


def main():
    repo = Path(__file__).resolve().parents[2]
    actual = {}
    for kind, name in (("compose", "deploy/compose.yaml"), ("ci", ".github/workflows/ci.yml")):
        raw = subprocess.check_output(["git", "-C", str(repo), "show", f"{BASE}:{name}"])
        data = yaml.load(raw, Loader=yaml.BaseLoader)
        service = (data["services"]["postgres"] if kind == "compose" else
                   data["jobs"]["api-database"]["services"]["postgres"])
        if service["image"] != "postgres:17.4":
            raise SystemExit("Unexpected historical image")
        service["image"] = "__IMAGE__"
        blob = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        actual[kind] = hashlib.sha256(blob).hexdigest()
    if actual != EXPECTED:
        raise SystemExit("Baseline semantic drift")
    print(json.dumps(actual, sort_keys=True))


if __name__ == "__main__":
    main()
