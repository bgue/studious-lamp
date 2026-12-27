"""P2-HSQL D: the subject links come from the modules' declarations. The list is the 22 the core
held and the issue's (P2-QUAL U1a); the subject projector copies exactly those, and the statement
reads their stored copy, never the tables (P2-HSQL-B). No ledger: the text is built from the
sources."""

from __future__ import annotations

import re

import pytest
from tl_core import confidentiality as cf
from tl_core.modules import SubjectLink, load_modules
from tl_core.projection import subject

from tests.confidentiality.old_links import OLD_LINKS

VIEWERS = {
    "lowest": cf.LOWEST,
    "agent": cf.Viewer(actor="agent:a"),
    "person": cf.Viewer(actor="user:u", account="user:u"),
    "controller": cf.Viewer(actor="user:c", level=1, account="user:c"),
    "controller_unnamed": cf.Viewer(actor="x", level=1),
}
#: One lookup of the chain: the table joined and the alias of the chain's own prefix.
_LOOKUP = re.compile(r"LEFT JOIN (\w+) (_c\d\w+) ON")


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
    assert len(links) == len(declared()) == len(OLD_LINKS) == 23
    assert set(declared()) == {row[0] for row in OLD_LINKS}
    assert [link.record_type for link in links if link.late] == ["route.Traveler"]


def test_the_projector_copies_exactly_the_listed_links() -> None:
    """The declarations decide what is stored: the subject projector's links are the list."""
    copied = [
        (link.record_type, link.table, link.id_column, link.column)
        for link in subject._links(load_modules())  # pyright: ignore[reportPrivateUsage]
    ]
    assert sorted(copied) == sorted(OLD_LINKS)


@pytest.mark.parametrize("only", [None, "hr.id = :_cf_id"])
@pytest.mark.parametrize("who", sorted(VIEWERS))
def test_the_statement_looks_up_the_stored_subject_and_no_declared_table(
    who: str, only: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = cf.hidden_sql(VIEWERS[who], only=only)
    assert now is not None
    assert _LOOKUP.findall(now) == [("cur_core_subject", f"_c{n}s") for n in range(3)]
    monkeypatch.setattr(cf, "subject_links", lambda: ())
    assert cf.hidden_sql(VIEWERS[who], only=only) == now
