"""Bound path, preflight and synthetic receipt contracts without native Win32."""
from itertools import product
from pathlib import PureWindowsPath
from types import SimpleNamespace
from unittest.mock import patch

from agentops.windows_private_export import (
    WindowsPrivateExport,
    check_path,
    require_absent,
    stage_path,
)
from exercise import assert_receipts


def rejected(action, error):
    try:
        action()
    except error:
        return
    raise AssertionError("negative control was accepted")


cases = 0
for slash, count, suffix in product(("/", "\\"), (1, 36, 230, 255), ("", "sep", "dot")):
    out = f"C:{slash}private{slash}" + "a" * count
    value = out + {"": "", "sep": slash, "dot": slash + "."}[suffix]
    if suffix:
        rejected(lambda: check_path(value), ValueError)
        # The constructor must reject without entering any Win32 initialization.
        rejected(lambda: WindowsPrivateExport(value), ValueError)
    else:
        path = check_path(value)
        stage = stage_path(path)
        assert stage.parent == path.parent and stage != path and len(stage.name) <= 64
    cases += 1

with patch("agentops.windows_private_export.uuid4",
           return_value=SimpleNamespace(hex="a" * 32)):
    output = PureWindowsPath("C:/private/.AGENTOPS-" + "a" * 32 + ".tmp")
    assert stage_path(output) != output

for result, error in ((FileNotFoundError(), None), (None, FileExistsError),
                      (PermissionError(), PermissionError)):
    with patch("agentops.windows_private_export.os.lstat", side_effect=result) as stat:
        def action():
            return require_absent(PureWindowsPath("C:/private/out.jsonl"))
        if error:
            rejected(action, error)
        else:
            action()
        stat.assert_called_once()

ok = ["acl-start", "acl-ok"]
for scenario in ("success", "connect-failure", "failure", "race"):
    marks = ok if scenario == "success" else [*ok, scenario, *ok]
    assert_receipts(scenario, marks)
    rejected(lambda: assert_receipts(scenario, marks + ["acl-start"]), AssertionError)
    if scenario != "success":
        rejected(lambda: assert_receipts(scenario, ok), AssertionError)
        rejected(lambda: assert_receipts(scenario, [scenario, *ok]), AssertionError)
for scenario in ("existing", "unsafe"):
    assert_receipts(scenario, [])
    rejected(lambda: assert_receipts(scenario, ok), AssertionError)
print(f"{cases} path cases, staging collision and 3 preflight outcomes; receipt controls rejected")
