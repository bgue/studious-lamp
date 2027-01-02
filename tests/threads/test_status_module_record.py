"""``/status`` on a record that only its module's commands move (P2-READY S12)."""

from __future__ import annotations

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_core.integration.contract import Problem, RecordRef
from tl_core.threads.contract import DispatchContext, ParsedDispatch, StatusArgs
from tl_core.threads.targets.status import StatusTarget


@pytest.mark.parametrize("target", ["Closed", "no such state", "Active"])
def test_a_permit_is_refused_and_its_stored_state_is_not_told(db: DbTarget, target: str) -> None:
    """A lapsed permit is stored as Active: the reply names no state and no way out of one."""
    context = DispatchContext(
        record=RecordRef(id="a-permit", record_type="permits.Permit"),
        record_status="Active",
        scope="project:P123",
        actor="user:a",
        today="2026-10-17",
        now="2026-10-17T09:00:00+00:00",
    )
    parsed = ParsedDispatch(line=f"/status {target}", args=StatusArgs(target=target))
    with open_uow(db, readonly=True) as uow:
        answer = StatusTarget().plan(uow, context, parsed)
    assert answer == Problem(
        code="unsupported_record_type",
        message="TransitionWorkflow cannot change a permits.Permit record: it changes through the "
        "permits module's own commands",
    )
