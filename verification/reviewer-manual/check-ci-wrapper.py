"""Independent bounded receipt and timeout check of the actual CI test method."""
import ast
import itertools
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
TEST = ROOT / "tests/test_run_deepseek_review_manual.py"
EXPECTED = "PASS: 648 source combinations, 40 claim transitions, 5 mutants"


def require(value, message):
    if not value:
        raise AssertionError(message)


def evaluate(source):
    parsed = ast.parse(source)
    classes = [n for n in parsed.body if isinstance(n, ast.ClassDef) and n.name == "ManualTests"]
    require(len(classes) == 1, "manual test class missing or duplicated")
    methods = [n for n in classes[0].body if isinstance(n, ast.FunctionDef) and n.name == "test_formal_checker"]
    require(len(methods) == 1, "formal test missing or duplicated")
    namespace = {"ROOT": ROOT, "sys": sys}
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(TEST), "exec"), namespace)
    outputs = (EXPECTED + "\n", "", "PASS: 647 source combinations, 40 claim transitions, 5 mutants\n",
               EXPECTED + "\nextra\n", "FAIL\n")
    count = accepted = 0
    for exit_code, output_index, timed_out in itertools.product((0, 1, 2), range(len(outputs)), (False, True)):
        calls = []
        def fake_run(args, **kwargs):
            calls.append((args, kwargs))
            if timed_out:
                raise subprocess.TimeoutExpired(args, 60)
            return subprocess.CompletedProcess(args, exit_code, outputs[output_index], "")
        namespace["subprocess"] = type("Run", (), {"run": staticmethod(fake_run)})
        result = True
        try:
            namespace["test_formal_checker"](unittest.TestCase())
        except (AssertionError, subprocess.TimeoutExpired):
            result = False
        require(calls == [([sys.executable, str(ROOT / "verification/reviewer-manual/check.py")],
                           {"check": False, "capture_output": True, "text": True, "timeout": 60})],
                "checker invocation or bounded budget changed")
        # Truth table independent of wrapper implementation: only successful complete receipt.
        expect = (exit_code, output_index, timed_out) == (0, 0, False)
        require(result == expect, "receipt/timeout boundary differs from oracle")
        count += 1
        accepted += result
    require((count, accepted) == (30, 1), "vacuous coverage")
    return count, accepted


def main():
    source = TEST.read_text(encoding="utf-8")
    require(evaluate(source) == (30, 1), "baseline receipt")
    marker = "timeout=60,"
    result_check = "        self.assertEqual(result.returncode, 0, result.stderr)\n"
    receipt_check = '        self.assertEqual(result.stdout.splitlines(), [\n            "' + EXPECTED + '",\n        ])'
    mutants = ((marker, "timeout=15,"), (marker, "timeout=None,"),
               (result_check, ""), (receipt_check, "        pass"))
    detected = 0
    # Apply exit-code mutant to extracted method only (other test methods may use the same assertion).
    prefix, method = source.rsplit("    def test_formal_checker(self):", 1)
    for old, new in mutants:
        require(method.count(old) == 1, "mutation target missing or duplicated")
        candidate = prefix + "    def test_formal_checker(self):" + method.replace(old, new)
        try:
            evaluate(candidate)
        except AssertionError:
            detected += 1
        else:
            raise AssertionError("mutation survived")
    print(f"PASS: 30 bounded wrapper worlds, 1 accept, 29 reject, {detected}/4 mutants")


if __name__ == "__main__":
    main()
