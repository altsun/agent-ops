"""Shared data path resolution without importing configuration/reporting stacks."""

import os
from pathlib import Path

from platformdirs import user_data_path


def data_root() -> Path:
    override = os.environ.get("AGENTOPS_DATA_DIR")
    return Path(override) if override else user_data_path("agentops", appauthor=False)
