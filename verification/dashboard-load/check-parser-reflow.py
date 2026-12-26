"""Exact-source certificate for the decimal-literal parser compatibility edit."""
from hashlib import sha256
from pathlib import Path

OLD = b"outcome==='ok'?.5:0"
NEW = b"outcome === 'ok' ? 0.5 : 0"
BASE = "9929aa0c9ffa6ac774d83a20d410a7dd5802b0fb09fb69611d1bfae0f0e3d73e"

def require(condition, detail):
    if not condition:
        raise ValueError(detail)

def verify(candidate):
    require(candidate.count(NEW) == 1 and OLD not in candidate, "expression shape")
    baseline = candidate.replace(NEW, OLD, 1)
    require(sha256(baseline).hexdigest() == BASE, "inverse source digest")
    return baseline

def main():
    candidate = Path(__file__).with_name("check.mjs").read_bytes()
    baseline = verify(candidate)
    controls = [
        (baseline, "expression shape"),
        (candidate.replace(NEW, NEW + NEW), "expression shape"),
        (candidate.replace(NEW, b"outcome === 'ok' ? 0.6 : 0"), "expression shape"),
        (candidate + b"\n", "inverse source digest"),
    ]
    for mutant, expected in controls:
        try:
            verify(mutant)
        except ValueError as exc:
            require(str(exc) == expected, "wrong negative-control failure")
        else:
            raise RuntimeError("negative control passed")
    print("PASS: exact inverse source projection; 4 negative controls")

if __name__ == "__main__":
    main()
