"""V3-P1: the per-row hidden-record statement stays small (it was 106 KB: one copy of the two-hop
subject chain in each of ~30 parts). No ledger: the text is built from the sources."""

from __future__ import annotations

import pytest
from tl_core import confidentiality as cf
from tl_core.modules import ModuleSpec, SubjectLink, load_modules, use_modules

#: The cap on the per-row statement, bytes of SQL.
STATEMENT_CAP = 20_000


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("account", ["", "user:treyes"])
def test_the_per_row_hidden_statement_stays_small(level: int, account: str) -> None:
    viewer = cf.Viewer(actor=account or "agent:x", level=level, account=account)
    sql = cf.hidden_sql(viewer, only="hr.id = l.id")
    assert sql is not None
    assert len(sql) <= STATEMENT_CAP, f"{len(sql)} bytes"


#: The largest statement once the subject is read from its table (P2-HSQL-B), bytes of SQL.
STORED_SUBJECT_SIZE = 7_000


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("account", ["", "user:treyes"])
def test_ten_more_kinds_with_a_subject_add_no_byte(level: int, account: str) -> None:
    viewer = cf.Viewer(actor=account or "agent:x", level=level, account=account)
    extra = [
        ModuleSpec(
            name=f"fake{i}",
            record_types=frozenset({f"fake{i}.Kind"}),
            projectors=lambda: [],
            subjects=(SubjectLink(f"fake{i}.Kind", f"cur_fake{i}_kind", "id", "subject_id"),),
        )
        for i in range(10)
    ]
    for only in ("hr.id = l.id", None):
        before = cf.hidden_sql(viewer, only=only)
        with use_modules([*load_modules(), *extra]):
            assert len(cf.subject_links()) >= 10
            assert cf.hidden_sql(viewer, only=only) == before
        assert before is not None and len(before) < STORED_SUBJECT_SIZE, len(before or "")
