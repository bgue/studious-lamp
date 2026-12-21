"""The depth lint (P2-REGISTER S1): a chain that can end, at hop `_HOPS`, at a record that is not a
source."""

from __future__ import annotations

import pytest
from tl_core import confidentiality as cf
from tl_core.modules import confidential_sources
from tl_mod_techreg.depth_lint import deep_chains, reaches, undeclared

#: What the subject column of each `SUBJECT_LINKS` row can name, as far as it matters to the
#: depth: other link types and sources. A plain record (an IWP, a scope item) ends a chain and
#: is left out. Reviewed by hand from the handlers; the open rows (a code's target, an inspection's
#: subject, a permit's record) accept any record, so the list is what the tree is used with, and the
#: handlers' own guards (an inspection is planned only against a subject that names none) bound the
#: rest.
EDGES: dict[str, tuple[str, ...]] = {
    # an IWP or a CWP (handlers/requisitions.py)
    "requisitions.LaborRequisition": (),
    "requisitions.MaterialRequisition": (),
    "requisitions.GeneralRequisition": (),
    "requisitions.ScaffoldRequest": (),
    "requisitions.WorkOrder": (
        "requisitions.LaborRequisition",
        "requisitions.MaterialRequisition",
        "requisitions.GeneralRequisition",
        "requisitions.ScaffoldRequest",
    ),
    # `SOURCE_REFUSED` refuses every `SUBJECT_LINKS` type and a constraint as a punch source
    "quality.PunchItem": (),
    "forms.Submission": ("quality.PunchItem", "route.Traveler"),
    "forms.IntakeItem": ("forms.IntakeCode",),
    "forms.IntakeCode": (),
    "qr.ScanCode": (
        "permits.Permit",
        "quality.Inspection",
        "quality.PunchItem",
        "forms.Submission",
        "route.Traveler",
    ),
    "quality.Inspection": ("route.Traveler",),
    "scaffold.Scaffold": (),
    "scaffold.ScaffoldInspection": ("scaffold.Scaffold",),
    "permits.Permit": (),
    "permits.Isolation": (),
    "permits.GasTest": ("permits.Permit",),
    "models.Model": ("documents.Document",),
    "models.ModelRevision": ("models.Model",),
    "models.Scope": ("models.Model",),
    "models.Viewpoint": ("models.Model",),
    # a scope item of the work packaging module: no class, no subject. When a traveler can carry an
    # item (`techreg.Item`), this row gains it and the traveler must be a source (P2-REGISTER S3)
    "route.Traveler": (),
    "assign.Assignment": ("route.Traveler",),
}


def governing_types() -> frozenset[str]:
    types: set[str] = set()
    for source in confidential_sources():
        types |= source.record_types
        for child in source.children:
            types |= child.record_types
    return frozenset(types)


def test_the_real_tree_has_no_chain_that_ends_at_a_record_without_a_class() -> None:
    links = [row[0] for row in cf.SUBJECT_LINKS]
    assert undeclared(links, EDGES) == [], "state what the subject of each row can be"
    assert "techreg.Item" in governing_types()
    assert deep_chains(links, EDGES, governing_types(), cf._HOPS) == []  # pyright: ignore[reportPrivateUsage]


def test_a_planted_deep_chain_fails() -> None:
    links = {"a.A", "b.B", "c.C"}
    edges = {"a.A": ("b.B",), "b.B": ("c.C",), "c.C": ("s.S",)}
    governing = {"s.S"}
    assert deep_chains(links, edges, governing, 2) == [("a.A", "b.B", "c.C")]
    # one more hop would be followed: the same chain is sound at three hops
    assert deep_chains(links, edges, governing, 3) == []
    # the record the chain lands on is a source: sound
    assert deep_chains(links, edges, governing | {"c.C"}, 2) == []
    # the record it lands on can never reach a source: nothing is hidden by a deeper subject
    assert deep_chains(links, {**edges, "c.C": ()}, governing, 2) == []
    # a record with no subject ends the chain on its own
    assert deep_chains(links - {"c.C"}, edges, governing, 2) == []


def test_the_traveler_on_an_item_is_the_case_the_lint_exists_for() -> None:
    """After a traveler can carry a register item (S3, S4) the chain code, inspection, traveler,
    item ends at the traveler unless the traveler is a source: the real tree plus that one edge
    fails."""
    links = [row[0] for row in cf.SUBJECT_LINKS]
    edges = {**EDGES, "route.Traveler": ("techreg.Item",)}
    found = deep_chains(links, edges, governing_types(), cf._HOPS)  # pyright: ignore[reportPrivateUsage]
    assert ("qr.ScanCode", "quality.Inspection", "route.Traveler") in found
    assert ("assign.Assignment", "route.Traveler", "techreg.Item") not in found  # lands on a source
    with_source = governing_types() | {"route.Traveler"}
    assert deep_chains(links, edges, with_source, cf._HOPS) == []  # pyright: ignore[reportPrivateUsage]


def test_a_missing_or_a_stale_row_is_named() -> None:
    assert undeclared({"a.A", "b.B"}, {"a.A": ()}) == ["b.B"]
    assert undeclared({"a.A"}, {"a.A": (), "z.Z": ()}) == ["z.Z"]


def test_reaches_follows_link_types_only() -> None:
    links = {"a.A", "b.B"}
    assert reaches("a.A", links, {"a.A": ("b.B",), "b.B": ("s.S",)}, {"s.S"})
    assert not reaches("a.A", links, {"a.A": ("p.P",), "p.P": ("s.S",)}, {"s.S"})  # p.P is plain


@pytest.mark.parametrize("hops", [0, 1])
def test_a_shorter_cap_finds_the_chains_it_would_miss(hops: int) -> None:
    links = {"a.A", "b.B"}
    found = deep_chains(links, {"a.A": ("b.B",), "b.B": ("s.S",)}, {"s.S"}, hops)
    assert found == ([("a.A",), ("b.B",)] if hops == 0 else [("a.A", "b.B")])
