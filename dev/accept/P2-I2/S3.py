"""Acceptance for P2-I2-S3: IWP sign-off, issue and hold. Readiness rows are written by hand."""

from __future__ import annotations

import tempfile
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any
from unittest.mock import patch

from tl_core.readiness import registry
from tl_testkit.awp import s3_checks as s3  # noqa: E402


def without_labour(**kw: Any) -> list[Any]:
    """The installed checks but ``labour_requested``, which would need a requisition."""
    return [e for e in entry_points(**kw) if e.name != "labour_requested"]


if __name__ == "__main__":
    with patch.object(registry, "entry_points", without_labour):
        s3.checks(s3.build(Path(tempfile.mkdtemp()) / "s3.db"))
    print("S3 ok")
