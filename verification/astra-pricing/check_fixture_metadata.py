"""Static invariant for the three synthetic fixture producers in this PR."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCERS = (
    ("tests/test_preview_model_billing.py", "FIXTURE", "ROUTE", "USAGE"),
    ("verification/astra-pricing/check_formal.py", "fixture", "route", "usage"),
    ("verification/astra-pricing/mutation_controls.py", "fixture", "route", "usage"),
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify(source: str, wrapper: str, route: str, usage: str) -> None:
    tree = ast.parse(source)
    assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign)]
    declarations = [
        node.value
        for node in assignments
        if len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == wrapper
    ]
    require(len(declarations) == 1, "expected one fixture producer")
    fixture = declarations[0]
    require(isinstance(fixture, ast.Dict), "expected literal fixture wrapper")
    require(
        len(fixture.keys) == 3
        and all(isinstance(key, ast.Constant) for key in fixture.keys)
        and [key.value for key in fixture.keys] == ["synthetic", "route", "usage"],
        "expected outer synthetic/route/usage keys",
    )
    marker, *payloads = fixture.values
    require(isinstance(marker, ast.Constant) and marker.value is True, "missing synthetic marker")
    for payload in payloads:
        require(
            isinstance(payload, ast.Dict)
            and all(isinstance(key, ast.Constant) and key.value != "synthetic"
                    for key in payload.keys),
            "synthetic marker leaked into billing payload",
        )

    expected = ast.parse(f"{route}, {usage} = {wrapper}['route'], {wrapper}['usage']").body[0]
    require(sum(ast.dump(node) == ast.dump(expected) for node in assignments) == 1,
            "fixture must be unwrapped into separate route and usage")
    uses = [node for node in ast.walk(tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id == wrapper]
    require(len(uses) == 2, "fixture wrapper used outside the two payload projections")


def main() -> None:
    negatives = (
        ("'synthetic': True,", "'synthetic': False,"),
        ("'route': {", "'route': {'synthetic': True, "),
        ("{w}['route'], {w}['usage']", "{w}, {w}['usage']"),
    )
    checked = 0
    for path, wrapper, route, usage in PRODUCERS:
        source = (ROOT / path).read_text(encoding="utf-8")
        verify(source, wrapper, route, usage)
        for old, new in negatives:
            old, new = (part.replace("{w}", wrapper).replace("'", '"')
                        if wrapper == "FIXTURE" else part.replace("{w}", wrapper)
                        for part in (old, new))
            require(old in source, f"mutation target mismatch in {path}: {old}")
            try:
                verify(source.replace(old, new, 1), wrapper, route, usage)
            except ValueError:
                checked += 1
            else:
                raise AssertionError(f"mutation survived in {path}: {old}")
    print(f"FIXTURE_METADATA_PASS {len(PRODUCERS)} producers; {checked} negative controls")


if __name__ == "__main__":
    main()
