"""HSQL-S1: the hop aliases are short (``_c<hop><base36>``) and still cannot meet any other name.
No ledger: the text is built from the sources, with every ``SUBJECT_LINKS`` row taken."""

from __future__ import annotations

import re

import pytest
from tl_core import confidentiality as cf

#: ``LEFT JOIN <table> <alias> ON``: every alias the chain introduces (the constraint row, each
#: hop table, the governing record).
_JOIN = re.compile(r"LEFT JOIN (\w+) (\w+) ON")
#: The names a caller or the statement itself may use: the outer aliases and the ``WITH`` tables.
_OUTER = {"hr", "l", "r", "d"}
_RESERVED = "_c"


@pytest.fixture
def all_rows(monkeypatch: pytest.MonkeyPatch) -> int:
    """Take every row of ``SUBJECT_LINKS``, whatever modules this environment installed."""
    monkeypatch.setattr(cf, "is_module_record_type", lambda _type: True)
    return len(cf.SUBJECT_LINKS)


def _texts() -> list[str]:
    joins, _ = cf._chain_sql()
    items, from_item, _ = cf._staged_chain_sql()
    return [joins, items + from_item]


def test_hop_aliases_are_unique_and_reserved(all_rows: int) -> None:
    aliases = [cf._hop_alias(hop, number) for hop in range(cf._HOPS) for number in range(all_rows)]
    assert len(set(aliases)) == len(aliases) == cf._HOPS * all_rows
    assert all(a.startswith(_RESERVED) and a[len(_RESERVED)].isdigit() for a in aliases)
    # a row past the first base-36 digit still has its own alias
    assert len({cf._hop_alias(0, n) for n in range(2000)}) == 2000


def test_a_statement_over_every_hop_has_no_duplicate_alias(all_rows: int) -> None:
    for text in _texts():
        aliases = [alias for _, alias in _JOIN.findall(text)]
        assert len(aliases) == len(set(aliases)), "an alias is written twice"
        hops = [a for a in aliases if a[2].isdigit()]
        assert len(hops) == cf._HOPS * all_rows
        assert all(a.startswith(_RESERVED) for a in aliases)


def test_no_alias_is_a_table_or_column_name(all_rows: int) -> None:
    tables = {link[1] for link in cf.SUBJECT_LINKS}
    columns = {link[2] for link in cf.SUBJECT_LINKS} | {link[3] for link in cf.SUBJECT_LINKS}
    named = tables | columns | _OUTER | {"id", "type", "subject_id", "subj", "rid", "rtype"}
    for text in _texts():
        named |= {table for table, _alias in _JOIN.findall(text)}
        aliases = {alias for _, alias in _JOIN.findall(text)}
        assert not aliases & named, sorted(aliases & named)


def test_a_caller_alias_like_a_hop_alias_is_never_captured(all_rows: int) -> None:
    """A caller's ``c0a`` (no underscore) or ``_cf_k`` style outer alias is not one of ours; the
    statement names no alias equal to ``c0a`` and the caller's condition stays outside the chain."""
    viewer = cf.Viewer(actor="user:treyes", level=1, account="user:treyes")
    sql = cf.hidden_sql(viewer, only="hr.id = c0a.id")
    assert sql is not None
    assert len(re.findall(r"(?<!\w)c0a\b", sql)) == 1  # the caller's own text, no alias of ours


@pytest.mark.parametrize("account", ["", "user:treyes"])
def test_the_alias_saving_keeps_headroom(account: str) -> None:
    """The statement was 19,653 bytes at worst (347 spare, less than one row) before HSQL-S1; the
    shorter aliases must leave at least 1,500 spare under the cap (the cap is not touched)."""
    viewer = cf.Viewer(actor=account or "agent:x", level=1, account=account)
    sql = cf.hidden_sql(viewer, only="hr.id = l.id")
    assert sql is not None
    assert len(sql) <= 20_000 - 1_500, f"{len(sql)} bytes"
