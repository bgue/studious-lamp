"""The register's line-level report for ``tl report`` (P2-REGISTER T03 writes the row)."""

from __future__ import annotations

from typing import Final

from tl_core.modules import Report

#: Filled by T03: one row per item, under ``techreg.export``.
REPORTS: Final[tuple[Report, ...]] = ()
