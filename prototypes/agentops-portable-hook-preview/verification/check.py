"""Offline bounded model for the inert portable SessionStart preview."""
import hashlib
import itertools
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = b'{"additional_context":"Agent Ops portable hook preview (synthetic only; no telemetry or approval changes)."}'
DIGESTS = {
    "plugin.schema.json": "58edf739f599ba05c7faa4d62eca1895131d12bbf95b22ada92d76a0d70968e3",
    "hooks.schema.json": "604acda43b2d4e5c8e0ee66842b8413649bc69711741516599bc1a70e7a13371",
}
MISSING = object()


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def load_pinned(schema_dir, name):
    data = (schema_dir / name).read_bytes()
    check(hashlib.sha256(data).hexdigest() == DIGESTS[name], f"wrong {name} bytes")
    schema = json.loads(data)
    Draft202012Validator.check_schema(schema)
    return schema


def encode(envelope):
    return json.dumps(envelope, ensure_ascii=False).encode("utf-8")


def run(argv, data):
    process = subprocess.run(
        argv, input=data, capture_output=True, cwd=ROOT, timeout=5, check=False
    )
    check(process.returncode == 0 and process.stderr == b"", "unexpected diagnostics")
    return process.stdout


def main():
    schema_dir = Path(sys.argv[1])
    plugin_schema = load_pinned(schema_dir, "plugin.schema.json")
    hooks_schema = load_pinned(schema_dir, "hooks.schema.json")
    manifest = json.loads((ROOT / "plugin.json").read_bytes())
    hooks = json.loads((ROOT / "hooks.json").read_bytes())
    Draft202012Validator(plugin_schema).validate(manifest)
    Draft202012Validator(hooks_schema).validate(hooks)
    check("extensions" not in manifest, "no vendor extension in portable preview")
    check(
        hooks["hooks"] == {"SessionStart": [{
            "command": "node", "args": ["${PLUGIN_ROOT}/session-start.mjs"],
        }]},
        "unexpected command/handler",
    )
    check(not Draft202012Validator(hooks_schema).is_valid({
        **hooks, "hooks": {"PermissionRequest": hooks["hooks"]["SessionStart"]},
    }), "nonportable native event accepted")
    check(not Draft202012Validator(plugin_schema).is_valid({
        **manifest, "$schema": manifest["$schema"].replace("/1.1.0/", "/1.0.0/"),
    }), "wrong schema version accepted")
    handler = hooks["hooks"]["SessionStart"][0]
    argv = [handler["command"]] + [
        argument.replace("${PLUGIN_ROOT}", str(ROOT)) for argument in handler["args"]
    ]
    events = [(True, "SessionStart"), (False, "sessionstart"), (False, "PostModelRequest"),
              (False, 0), (False, MISSING)]
    ids = [(True, "session-canary"), (True, "シ"), (False, ""),
           (False, 0), (False, MISSING)]
    paths = [(True, "/tmp/example/subdirectory"), (True, "C:\\Workspace\\sample"),
             (True, "D:/Workspace/sample"), (True, "\\\\fixture-server\\fixture-share"),
             (False, "C:relative"), (False, "\\relative"), (False, "relative"),
             (False, "/contains\u0000null"), (False, MISSING)]
    extras = [{}, {"extra": "opaque-canary"}, {"tool_response": {"secret": "fixture"}}]
    cases = []
    in_validator = Draft202012Validator(hooks_schema["$defs"]["sessionStartInput"])
    out_validator = Draft202012Validator(hooks_schema["$defs"]["sessionStartOutput"])
    for shape in itertools.product(events, ids, paths, extras):
        (*fields, extra) = shape
        payload = {name: value for name, (_, value) in zip(
            ("hook_event_name", "session_id", "cwd"), fields
        ) if value is not MISSING}
        expected = all(valid for valid, _ in fields)
        if expected:
            check(in_validator.is_valid(payload), "spec envelope rejected")
            if extra:
                check(not in_validator.is_valid({**payload, **extra}),
                      "producer schema unexpectedly allowed extension")
        cases.append((encode({**payload, **extra}), expected))
    canonical = encode({
        "hook_event_name": "SessionStart", "session_id": "session-canary", "cwd": "/sample"
    })
    boundary = canonical + b" " * (16384 - len(canonical))
    adversarial = [
        (b"", False), (b"{", False), (b"[", False), (b"[]", False), (b"null", False),
        (b'"\xff"', False), (b"\xef\xbb\xbf" + canonical, False),
        (boundary, True), (boundary + b" ", False),
    ]

    def verify(case):
        data, accepted = case
        observed = run(argv, data)
        check(observed == (EXPECTED if accepted else b""), "oracle mismatch")
        if accepted:
            out_validator.validate(json.loads(observed))

    with ThreadPoolExecutor(max_workers=6) as executor:
        list(executor.map(verify, cases + adversarial))
    accepted = sum(ok for _, ok in cases)
    rejected = len(cases) - accepted
    check(accepted == 24 and rejected == 651, "non-vacuity or enumeration failed")

    source = (ROOT / "session-start.mjs").read_text()
    mutants = [
        ("force rejection", "if (accept(input))", "if (false)", canonical, EXPECTED),
        ("accept wrong event", "if (input.hook_event_name !== 'SessionStart') return false;",
         "", canonical.replace(b"SessionStart", b"PostModelRequest"), b""),
        ("leak input", "additional_context: CONTEXT", "additional_context: input.session_id",
         canonical, EXPECTED),
        ("remove input cap", "const MAX_BYTES = 16 * 1024;",
         "const MAX_BYTES = 32 * 1024;", boundary + b" ", b""),
        ("make invalid cwd valid", "return posix.isAbsolute(cwd)", "return true || posix.isAbsolute(cwd)",
         canonical.replace(b"/sample", b"relative"), b""),
    ]
    with tempfile.TemporaryDirectory(prefix="portable-hook-model-") as temp:
        mutant_path = Path(temp) / "mutant.mjs"
        for name, before, after, data, expected in mutants:
            check(source.count(before) == 1, f"unreachable mutation {name}")
            mutant_path.write_text(source.replace(before, after), encoding="utf-8")
            check(run([argv[0], str(mutant_path)], data) != expected, f"surviving mutation {name}")
    print(f"PASS: {len(cases)} bounded states ({accepted} accept / {rejected} reject), "
          f"{len(adversarial)} byte/shape controls, {len(mutants)}/{len(mutants)} mutants, "
          "two rejected schema controls.")
    print("Native client load/trust/dispatch: NOT RUN.")


if __name__ == "__main__":
    main()
