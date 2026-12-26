"""Run against an isolated wheel install lacking the named format dependency."""
import importlib.util
import sys

from agentops.contract import validator

mode = sys.argv[1]
want = {"missing-uri": "uri", "missing-date-time": "date-time"}[mode]
mods = {
    "missing-uri": ("rfc3987", "rfc3986_validator", "rfc3987_syntax"),
    "missing-date-time": ("rfc3339_validator",),
}[mode]
if any(importlib.util.find_spec(n) is not None for n in mods):
    raise ValueError("fixture dependency exists")
try:
    validator("deepseek-pricing-storage-import")
except RuntimeError as exc:
    if str(exc) != "missing_format_checkers: " + want:
        raise
    print(mode, "EXPECTED_CONFIGURATION_REJECTION")
else:
    raise RuntimeError("missing checker accepted")
