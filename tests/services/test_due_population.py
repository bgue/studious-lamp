"""Which travelers can be due is written twice: ``reconfigure_reads`` of the route module, and the
impact report of schemareg, which does not depend on that module. This holds the two together."""

from __future__ import annotations

import re

from tl_mod_route import names
from tl_mod_route.reconfigure_reads import _DUE_FROM  # pyright: ignore[reportPrivateUsage]
from tl_mod_schemareg.analysis import _TRAVELERS  # pyright: ignore[reportPrivateUsage]

VALUES = {
    "open": names.OPEN,
    "working": names.IN_PROGRESS,
    "issue": names.ISSUE,
    "system": names.SYSTEM,
}


def _population(sql: str) -> str:
    """``FROM`` to the last condition, with the constants in and the reader's filter out."""
    for name, value in VALUES.items():
        sql = re.sub(rf":{name}\b", f"'{value}'", sql)
    body = sql[sql.index("FROM ") :].partition(" GROUP BY ")[0]
    return body.replace(" AND {visible}", "")


def test_the_impact_report_counts_the_travelers_the_due_list_reads() -> None:
    due = _population(_DUE_FROM)
    for only_for_the_list in (
        "LEFT JOIN cur_core_record sr ON sr.id = t.subject_id ",
        " AND r.key > :after",
    ):
        assert only_for_the_list in due
        due = due.replace(only_for_the_list, "")
    assert _population(_TRAVELERS) == due
