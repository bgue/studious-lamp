"""The Details of an issue (P2-QUAL Q3b): the generic rows with the issue's own status.

The envelope of an issue has no workflow status, so the generic ``Status`` row would say nothing
beside the status the register holds.
"""

from __future__ import annotations

from typing import Any

from tl_tui.client import ClientInterface
from tl_tui.details import DetailRow, register
from tl_tui.details.generic import generic_rows
from tl_tui.display import Labels
from tl_tui.errors import CLIENT_ERRORS


@register("quality.Issue")
def issue_rows(
    client: ClientInterface, project: str, record: dict[str, Any], labels: Labels
) -> list[DetailRow]:
    rows = generic_rows(record, labels)
    at = next(i for i, row in enumerate(rows) if row.label == "Status")
    try:
        found = client.get_register_record(project, "issues", str(record["key"]), sections=False)
    except CLIENT_ERRORS:  # a reader without the register's word: no status rather than a dash
        return rows[:at] + rows[at + 1 :]
    rows[at] = DetailRow("Status", str(found.row["issue_status"]), section=rows[at].section)
    return rows
