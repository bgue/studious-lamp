"""P2-HSQL D: the subject links come from the modules' declarations. The list of the 22 is the
one the core held; the statement built from the declarations is the one built from that list, but
for the order of its joins. No ledger: the text is built from the sources."""

from __future__ import annotations

import re

import pytest
from tl_core import confidentiality as cf
from tl_core.modules import SubjectLink

from tests.confidentiality.old_links import OLD_LINKS

VIEWERS = {
    "lowest": cf.LOWEST,
    "agent": cf.Viewer(actor="agent:a"),
    "person": cf.Viewer(actor="user:u", account="user:u"),
    "controller": cf.Viewer(actor="user:c", level=1, account="user:c"),
    "controller_unnamed": cf.Viewer(actor="x", level=1),
}
#: One join of the chain: ``LEFT JOIN <table> <alias> ON <alias>.<id> = COALESCE(<arguments>)``.
_JOIN = re.compile(r"LEFT JOIN (\w+) (_c\d\w+) ON \2\.(\w+) = COALESCE\(([^)]*)\)")
_ALIAS = re.compile(r"\b_c(\d)\w+\b")


def declared() -> dict[str, SubjectLink]:
    return {link.record_type: link for link in cf.subject_links()}


@pytest.mark.parametrize("row", OLD_LINKS, ids=[row[0] for row in OLD_LINKS])
def test_each_link_is_declared_with_the_same_table_and_columns(
    row: tuple[str, str, str, str],
) -> None:
    link = declared()[row[0]]
    assert (link.record_type, link.table, link.id_column, link.column) == row


def test_there_is_no_link_beyond_the_list_and_only_the_traveler_is_late() -> None:
    links = cf.subject_links()
    assert len(links) == len(declared()) == len(OLD_LINKS) == 22
    assert set(declared()) == {row[0] for row in OLD_LINKS}
    assert [link.record_type for link in links if link.late] == ["route.Traveler"]


def _shape(sql: str) -> list[tuple[str, str, str, tuple[str, ...]]]:
    """Every join as ``(hop, table, id column, what it is joined to)``, the aliases (numbered by
    position) replaced by the hop and table they stand for, in no order."""
    names = {alias: table for table, alias, _, _ in _JOIN.findall(sql)}

    def named(text: str) -> str:
        return _ALIAS.sub(lambda m: f"{m[1]}:{names[m[0]]}", text)

    return sorted(
        (alias[2], table, column, tuple(sorted(named(a) for a in args.split(", "))))
        for table, alias, column, args in _JOIN.findall(sql)
    )


@pytest.mark.parametrize("only", [None, "hr.id = :_cf_id"])
@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_the_statement_is_the_lists_but_for_the_order_of_its_joins(
    who: str, only: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = cf.hidden_sql(VIEWERS[who], only=only)
    listed = tuple(SubjectLink(*row) for row in OLD_LINKS)
    monkeypatch.setattr(cf, "subject_links", lambda: listed)
    before = cf.hidden_sql(VIEWERS[who], only=only)
    assert now is not None and before is not None
    assert len(now) == len(before)
    shape = _shape(before)
    # two hops over the list, the first of the whole-ledger form written without a COALESCE list
    assert len(shape) >= len(OLD_LINKS)
    assert _shape(now) == shape
    assert sorted(_ALIAS.sub(r"\1", w) for w in re.split(r"\W+", now)) == sorted(
        _ALIAS.sub(r"\1", w) for w in re.split(r"\W+", before)
    )
