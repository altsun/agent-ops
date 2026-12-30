"""Standalone bounded policy preview, deliberately no GitHub/network or repo I/O."""
import json
import sys
from itertools import product

FIELDS = (
    "owner_verified", "record_matching", "writer_exclusive", "protections_fresh",
    "scope_fresh", "census_complete", "tag_matches", "local_digests",
    "previous_write_unambiguous", "attempt_unused", "clock_trusted", "downloaded_exact",
)

def require(condition, reason):
    if not condition:
        raise SystemExit(reason)

def admit(facts, phase, now, omit=None):
    # Omissions supply actual targeted source-policy mutations.
    def enabled(key):
        return key == omit or facts[key] is True
    return (
        enabled("owner_verified") and enabled("record_matching")
        and enabled("writer_exclusive") and enabled("protections_fresh")
        and enabled("scope_fresh") and enabled("census_complete")
        and enabled("tag_matches") and enabled("local_digests")
        and enabled("previous_write_unambiguous") and enabled("attempt_unused")
        and enabled("clock_trusted")
        and 100 <= now < 160
        and (phase != "publish" or enabled("downloaded_exact"))
    )

def literal_oracle(mask, phase, now):
    # Explicit literal table, no production predicate or generated conditions.
    table = {
        "create": {2047, 4095},
        "upload": {2047, 4095},
        "publish": {4095},
    }
    return now in (100, 159) and mask in table[phase]

def facts_for(mask):
    return {k: bool(mask & (1 << i)) for i, k in enumerate(FIELDS)}

def main():
    worlds = accepted = fp = fn = 0
    for mask, now, phase in product(range(4096), (99, 100, 159, 160), ("create", "upload", "publish")):
        actual = admit(facts_for(mask), phase, now)
        expected = literal_oracle(mask, phase, now)
        worlds += 1
        accepted += int(actual)
        fp += int(actual and not expected)
        fn += int(not actual and expected)
    require((worlds, accepted, fp, fn) == (49152, 10, 0, 0), "literal_oracle_mismatch")
    omission = []
    for i, k in enumerate(FIELDS):
        facts = facts_for(4095 ^ (1 << i))
        require(not admit(facts, "publish", 100), "negative_false_accept_" + k)
        require(admit(facts, "publish", 100, omit=k), "mutant_survived_" + k)
        omission.append(k)
    boundaries = {str(t): admit(facts_for(4095), "publish", t) for t in (99,100,159,160)}
    require(boundaries == {"99": False, "100": True, "159": True, "160": False}, "boundary_mismatch")
    output = {
        "schema":"abstract-one-time-release-policy-v1",
        "scope":"design_only_no_runtime_or_github",
        "worlds":worlds, "admitted":accepted,"false_positives":fp,"false_negatives":fn,
        "omission_witnesses":omission, "boundary_controls":boundaries,
        "counterexample": {
            "last_observation":"same draft id 17; exact tag and asset hashes",
            "exclusive_history":"sole writer publishes; final exact",
            "concurrent_history":"other writer changes an asset between GET and PATCH; wrong bytes published before final read detects mismatch",
            "hard_cas_proven":False
        },
        "activation_authorized": False, "remote_mutation_performed": False,
    }
    print(json.dumps(output,sort_keys=True,indent=2))

if __name__ == "__main__":
    main()
