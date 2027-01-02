"""Independent Draft-07 structural verification; semantic binding is separate."""
import itertools
import json
from pathlib import Path
import runpy

from jsonschema import Draft7Validator

fixture = runpy.run_path(str(Path(__file__).with_name("check-contract.py")))
sut = fixture["sut"]
root = Path(__file__).resolve().parents[2]
schema = json.loads((root / "schemas/prototypes/security-evidence.v1.schema.json").read_text(encoding="utf-8"))
Draft7Validator.check_schema(schema)
validator = Draft7Validator(schema)
registry_schema = json.loads((root / "schemas/prototypes/security-scanner-registry.v1.schema.json").read_text(encoding="utf-8"))
binding_schema = json.loads((root / "schemas/prototypes/security-scanner-binding.v1.schema.json").read_text(encoding="utf-8"))
Draft7Validator.check_schema(registry_schema)
Draft7Validator.check_schema(binding_schema)
Draft7Validator(registry_schema).validate(fixture["REGISTRY_DOC"])
binding_validator = Draft7Validator(binding_schema)
accepted = 0
for a, b in itertools.product(fixture["TYPES"], repeat=2):
    slots, data = fixture["build"](a, b)
    report = sut.report("new", slots, data, registry=fixture["REGISTRY"])
    for _, raw in data:
        value = json.loads(raw)
        validator.validate(value)
        binding_validator.validate(value["header"]["binding"])
        accepted += 1
    validator.validate(report)
    validator.validate(sut.compare(slots, data, slots, data, registry=fixture["REGISTRY"]))
    accepted += 2

slots, data = fixture["build"]("shared", "shared")
good = sut.report("new", slots, data)
raw = json.loads(data[0][1])
bad = [
    {**good, "authority": True},
    {**good, "actual_verification": "PASS"},
    {**good, "coverage": "PASS"},
    {**good, "extra": "INVENTED_PRIVATE_SENTINEL"},
    {**raw, "schema": "bad"},
    {**raw, "header": {**raw["header"], "repository": "private/unknown"}},
    {**raw, "measurement": {**raw["measurement"], "start": True}},
]
for value in bad:
    if validator.is_valid(value):
        raise AssertionError("invalid schema witness")
print("Merged #301 registry/binding schema compatibility: PASS (synthetic fixture)")
print(f"Draft7 schema: {accepted} valid structural witnesses, {len(bad)} rejected controls")
