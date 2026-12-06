"""Build SQL for the disposable experiment; never connects to PostgreSQL."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = '-- INSERT_SHARED_PREVIEW_HERE'
TEMP_TABLE = 'CREATE TEMP TABLE IF NOT EXISTS deepseek_preview_session (unused boolean);'


def build_sql(root: Path = ROOT) -> str:
    prototype = (root / 'db/prototypes/deepseek_pricing.sql').read_text(encoding='utf-8')
    template = (root / 'db/prototypes/deepseek_evaluator.sql').read_text(encoding='utf-8')
    if prototype.count(TEMP_TABLE) != 1 or template.count(MARKER) != 1:
        raise ValueError('preview contract changed: review the offline installer')
    shared = prototype.replace(TEMP_TABLE, '').replace('pg_temp.', 'deepseek_offline.')
    # Only the namespace/lifetime changes; the arithmetic and validation are identical.
    return 'BEGIN;\n' + template.replace(MARKER, shared) + '\nCOMMIT;\n'


if __name__ == '__main__':
    print(build_sql(), end='')
