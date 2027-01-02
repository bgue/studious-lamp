"""The tag import's plan knows the rule on record ids (P2-READY S3b, G2)."""

from __future__ import annotations

import pytest
from test_import_apply import HEADER, MAPPING, SCOPE
from tl_adapters.db import DbTarget, open_uow
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_engineering import registry
from tl_mod_engineering.errors import ImportApplyError
from tl_mod_engineering.imports.apply import apply_plan, existing_tags
from tl_mod_engineering.imports.diff import plan_import
from tl_mod_engineering.imports.mapping import read_rows
from tl_mod_engineering.imports.model import ImportPlan
from tl_mod_engineering.testing import seed_registry

pytestmark = pytest.mark.usefixtures("fixture_schemas")
ID = new_ulid()


@pytest.fixture
def ledger(db: DbTarget) -> DbTarget:
    seed_registry(db)
    return db


def plan_of(db: DbTarget, body: str) -> ImportPlan:
    with open_uow(db, readonly=True) as uow:
        return plan_import(read_rows(HEADER + body, MAPPING), existing_tags(uow.conn(), SCOPE))


def apply(db: DbTarget, plan: ImportPlan, *, skip: bool = False) -> int:
    with open_uow(db) as uow:
        return apply_plan(
            uow, SCOPE, plan, actor="user:u", source="import:J", reason="r", skip_invalid=skip
        ).created


def numbers(db: DbTarget) -> list[str]:
    with open_uow(db, readonly=True) as uow:
        return [t.number for t in registry.list_tags(uow.conn(), SCOPE)]


@pytest.mark.parametrize(
    ("row", "column"),
    [
        (f"47-FV-1002,Skid {ID},CV,,,", "SERVICE"),
        (f"47-FV-{ID},Skid,CV,,,", "TAG NO"),
        # a character that JSON escapes stands right before the id
        (f"47-FV-1002,Skid \u2013{ID},CV,,,", "SERVICE"),
        (f"47-FV-1002,Skid\u00a0{ID},CV,,,", "SERVICE"),
        (f"47-FV-1002,Skid\t{ID},CV,,,", "SERVICE"),
    ],
)
def test_a_row_with_an_id_is_invalid_in_the_plan_and_only_it_is_skipped(
    ledger: DbTarget, row: str, column: str
) -> None:
    plan = plan_of(ledger, f"47-FV-1001,Feed,CV,,,\n{row}\n47-FV-1003,Fuel,CV,,,\n")
    assert [(r.line, r.problems) for r in plan.invalid] == [(3, [f"{column}: {MSG_RECORD_ID}"])]
    with pytest.raises(ImportApplyError) as caught:
        apply(ledger, plan)
    assert caught.value.problems == [f"line 3: {column}: {MSG_RECORD_ID}"]
    assert numbers(ledger) == []
    assert apply(ledger, plan, skip=True) == 2
    assert numbers(ledger) == ["47-FV-1001", "47-FV-1003"]


def test_a_new_value_of_an_existing_tag_is_judged_and_an_unchanged_one_is_not(
    ledger: DbTarget,
) -> None:
    apply(ledger, plan_of(ledger, "47-FV-1001,Feed,CV,,,\n"))
    plan = plan_of(ledger, f"47-FV-1001,Skid {ID},CV,,,\n")
    assert [(r.line, r.problems) for r in plan.invalid] == [(2, [f"SERVICE: {MSG_RECORD_ID}"])]
    assert plan.changed == []
    assert plan_of(ledger, "47-FV-1001,Feed,CV,,,\n").unchanged == ["47-FV-1001"]


def test_an_id_in_a_value_is_written_as_the_command_writes_it(ledger: DbTarget) -> None:
    """Only the title is copied into checked streams; the plan refuses no more than the command."""
    plan = plan_of(ledger, f"47-FV-1001,Skid,CV,,{ID},\n47-FV-1002,Skid,CV,,,{ID}\n")
    assert plan.invalid == [] and apply(ledger, plan) == 2


def test_an_id_after_a_line_break_in_a_cell_is_found(ledger: DbTarget) -> None:
    plan = plan_of(ledger, f'47-FV-1001,Feed,CV,,,\n47-FV-1002,"Skid\n{ID}",CV,,,\n')
    assert [r.problems for r in plan.invalid] == [[f"SERVICE: {MSG_RECORD_ID}"]]
    assert apply(ledger, plan, skip=True) == 1
