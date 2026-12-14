"""Build SQL for the disposable experiment; never connects to PostgreSQL."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = '-- INSERT_SHARED_PREVIEW_HERE'
TEMP_TABLE = 'CREATE TEMP TABLE IF NOT EXISTS deepseek_preview_session (unused boolean);'


def build_sql(root: Path = ROOT, *, stage4b: bool = False) -> str:
    prototype = (root / 'db/prototypes/deepseek_pricing.sql').read_text(encoding='utf-8')
    template = (root / 'db/prototypes/deepseek_evaluator.sql').read_text(encoding='utf-8')
    if prototype.count(TEMP_TABLE) != 1 or template.count(MARKER) != 1:
        raise ValueError('preview contract changed: review the offline installer')
    shared = prototype.replace(TEMP_TABLE, '').replace('pg_temp.', 'deepseek_offline.')
    # Only the namespace/lifetime changes; the arithmetic and validation are identical.
    body = template.replace(MARKER, shared)
    if stage4b:
        body += '\n' + (root / 'db/prototypes/deepseek_stage4b.sql').read_text(encoding='utf-8')
    return 'BEGIN;\n' + body + '\nCOMMIT;\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage4b', action='store_true',
                        help='include the offline queue experiment')
    print(build_sql(stage4b=parser.parse_args().stage4b), end='')
