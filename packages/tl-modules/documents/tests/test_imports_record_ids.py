"""The document import's plan knows the rule on record ids (P2-READY S3b, G2)."""

from __future__ import annotations

import pytest
from docworld import World
from test_imports_apply import SCOPE, TEMPLATE, apply, loaded
from tl_adapters.db import open_uow
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_documents.imports.apply import ImportRefusedError
from tl_mod_documents.imports.diff import plan_import
from tl_mod_documents.imports.mapping import load_mapping, read_rows
from tl_mod_documents.imports.model import ImportPlan

__all__ = ["loaded"]

ID = new_ulid()
HEADER = (
    "DOC NO,TITLE,DOC TYPE,DISCIPLINE,ORIGINATOR,REV,STATUS,REV DATE,FILE PATH,CHECKED BY,REMARKS\n"
)


def row(number: str, title: str = "A title", originator: str = "", rev: str = "") -> str:
    return f"{number},{title},ISOMETRIC,PIPING,{originator},{rev},,,,,\n"


def plan_of(world: World, body: str) -> ImportPlan:
    rows = read_rows(HEADER + body, load_mapping(TEMPLATE))
    with open_uow(world.db, readonly=True) as uow:
        return plan_import(uow.conn(), SCOPE, rows)


@pytest.mark.parametrize(
    ("bad", "column"),
    [
        (row(f"ISO-{ID}"), "DOC NO"),
        (row(f"ISO-\u2013{ID}"), "DOC NO"),
    ],
)
def test_a_row_with_an_id_is_invalid_in_the_plan_and_only_it_is_skipped(
    loaded: World, bad: str, column: str
) -> None:
    plan = plan_of(loaded, row("ISO-0901") + bad + row("ISO-0903"))
    assert [(r.line, r.problems) for r in plan.invalid] == [(3, [f"{column}: {MSG_RECORD_ID}"])]
    with pytest.raises(ImportRefusedError):
        apply(loaded, plan)
    assert loaded.scalar("SELECT COUNT(*) FROM cur_documents_document") == 0
    assert len(apply(loaded, plan, skip_invalid=True)) == 2


def test_an_id_in_another_text_is_written_as_the_command_writes_it(loaded: World) -> None:
    """Only the number is copied into transmittals; the plan refuses no more than the command."""
    body = row("ISO-0901", title=f"See {ID}") + row("ISO-0902", originator=ID)
    plan = plan_of(loaded, body)
    assert plan.invalid == [] and len(apply(loaded, plan)) == 2
