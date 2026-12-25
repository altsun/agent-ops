"""Keep the bounded schema-format verification in ordinary pytest CI."""
import runpy
from pathlib import Path


def test_schema_format_verification():
    script = Path(__file__).resolve().parents[1] / "verification/schema-format/check.py"
    runpy.run_path(str(script), run_name="__main__")
