"""P2-TOOLS-CF1: the hidden-record statement embeds many times in one statement.

SQLite 3.54 refuses a statement that holds a few copies of a ``WITH`` table joined thirty times
("VIEWs and/or subqueries nested too deep"); the text is now one ``SELECT`` with the chain joined
once. A list read embeds it once per ``NOT IN`` (a count, a join condition, the row filter), so the
test embeds it far more often than any read does, on whatever SQLite runs the tests (3.53 and 3.54
both accept it; the interpreter that ships 3.54 is the one that failed before)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from tl_adapters.db import create_schema
from tl_core import confidentiality as cf

#: The most copies any read embeds is three; each of the two statements below embeds COPIES (the
#: old text failed at three copies, 3.54 takes sixteen).
COPIES = 6


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("account", ["", "user:treyes"])
def test_the_whole_ledger_text_reads_one_with_table_once_and_has_no_union(
    level: int, account: str
) -> None:
    viewer = cf.Viewer(actor=account or "agent:x", level=level, account=account)
    sql = cf.hidden_sql(viewer)
    assert sql is not None
    # one table, the chain (its lookups are of one small table, so no fence between the hops)
    assert sql.startswith("WITH _cf_chain AS MATERIALIZED (")
    assert sql.count("_cf_chain AS MATERIALIZED (") == 1
    assert sql.count("WITH") == 1 and sql.count("FROM _cf_chain") == 1 and "UNION" not in sql
    assert sql.count("SELECT hr.id FROM") == 1


@pytest.mark.parametrize("only", [None, "hr.id = r.id"])
def test_a_statement_can_embed_the_hidden_records_many_times(
    tmp_path: Path, only: str | None
) -> None:
    viewer = cf.Viewer(actor="user:treyes", level=0, account="user:treyes")
    sql = cf.hidden_sql(viewer, only=only)
    assert sql is not None
    create_schema(tmp_path / "t.db")
    engine = create_engine(f"sqlite:///{tmp_path / 't.db'}")
    where = " AND ".join(f"r.id NOT IN ({sql})" for _ in range(COPIES))
    counts = ", ".join(
        f"(SELECT COUNT(*) FROM cur_links l JOIN cur_core_record t ON t.id = l.from_id "
        f"WHERE l.to_id = r.id AND t.id NOT IN ({sql}))"
        for _ in range(COPIES)
    )
    with engine.connect() as conn:
        params = cf.params_for(sql, viewer)
        assert (
            conn.execute(
                text(f"SELECT r.id, {counts} FROM cur_core_record r WHERE {where}"), params
            ).all()
            == []
        )
