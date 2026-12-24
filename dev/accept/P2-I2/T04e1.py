"""Acceptance for P2-I2-T04e1: the `tl awp iwp` write verbs (create, scope, pins, split, sign-off,
issue, hold) on a SQLite ledger, through a throwaway Typer app with ``register``."""

from __future__ import annotations

import sys
import tempfile
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[3] / "dev/accept/P2-I2"))
import t04e1_checks as t  # noqa: E402
from tl_core.readiness import registry  # noqa: E402


def without_labour(**kw: Any) -> list[Any]:
    """The installed checks but ``labour_requested``, which would need a requisition."""
    return [e for e in entry_points(**kw) if e.name != "labour_requested"]


if __name__ == "__main__":
    work = Path(tempfile.mkdtemp())
    with patch.object(registry, "entry_points", without_labour):
        t.checks(t.s3.build(work / "t04e1.db"), work)
    print("T04e1 ok")
