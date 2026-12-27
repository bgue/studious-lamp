"""The depth lint (P2-REGISTER S1): a chain that can end, at hop `_HOPS`, at a record that is not a
source."""

from __future__ import annotations

import pytest
from tl_core import confidentiality as cf
from tl_core import subject_chain
from tl_core.modules import confidential_sources
from tl_core.subject_chain import ROOM_LEAF, ROOM_UNDER
from tl_mod_techreg.depth_lint import deep_chains, reaches, undeclared

#: What the subject column of each subject link can name, as far as it matters to the
#: depth: other link types and sources. A plain record (an IWP, a CWP, a tag, a scope item) ends a
#: chain and is left out. Reviewed by hand from the handlers. How DEEP the named record may be is
#: ``ROOM``; a constraint is in no row (``subject_chain`` answers the maximum for one).
_LINK_TYPES = tuple(link.record_type for link in cf.subject_links())
#: A command that takes any record of its project but a form submission.
_ANY = (*(t for t in _LINK_TYPES if t != "forms.Submission"), "documents.Document", "techreg.Item")
_REQUISITIONS = (
    "requisitions.LaborRequisition",
    "requisitions.MaterialRequisition",
    "requisitions.GeneralRequisition",
    "requisitions.ScaffoldRequest",
)
EDGES: dict[str, tuple[str, ...]] = {
    # an IWP or a CWP (handlers/requisitions.py)
    "requisitions.LaborRequisition": (),
    "requisitions.MaterialRequisition": (),
    "requisitions.GeneralRequisition": (),
    "requisitions.ScaffoldRequest": (),
    "requisitions.WorkOrder": _REQUISITIONS,
    # `RaisePunchItem` takes a plain record only (`SOURCE_REFUSED`); a failed inspection answer
    # raises one whose source is the inspection's subject
    "quality.PunchItem": _ANY,
    "forms.Submission": _ANY,
    "forms.IntakeItem": ("forms.IntakeCode",),
    "forms.IntakeCode": _ANY,
    # the record types with a scan card
    "qr.ScanCode": ("permits.Permit", "quality.Inspection", "route.Traveler", "techreg.Item"),
    "quality.Inspection": _ANY,
    # copied from the scaffold request: an IWP or a CWP
    "scaffold.Scaffold": (),
    "scaffold.ScaffoldInspection": ("scaffold.Scaffold",),
    "permits.Permit": _ANY,
    "permits.Isolation": _ANY,
    "permits.GasTest": ("permits.Permit",),
    "models.Model": ("documents.Document",),
    "models.ModelRevision": ("models.Model",),
    "models.Scope": ("models.Model",),
    "models.Viewpoint": ("models.Model",),
    # the root of the chain of what the issue was raised against (quality handlers/issue.py
    # `root_of`): a record that names no subject, never a submission or a constraint. Its own
    # traveler names the issue; that traveler is long, and every writer refuses on it
    # (tests/confidentiality/test_issue_depth.py)
    "quality.Issue": tuple(t for t in _ANY if t not in ("quality.Issue", "route.Traveler")),
    # a scope item of the work packaging module (no class, no subject) or a register item: the
    # traveler is a source, so a chain that ends at it is governed by it (P2-REGISTER S3)
    "route.Traveler": ("techreg.Item",),
    "assign.Assignment": ("route.Traveler",),
}
#: The most hops the record named in each column may have itself: the room of the writer
#: (``subject_chain.require_depth``), or what the only types it takes can have. The rooms bound the
#: chains that have a record of a source type; the others have nothing to hide and count 0.
ROOM: dict[str, int] = {
    **{t: ROOM_UNDER for t in _REQUISITIONS},  # an IWP or a CWP
    "requisitions.WorkOrder": ROOM_LEAF,  # a requisition
    "quality.PunchItem": ROOM_LEAF,
    "forms.Submission": ROOM_LEAF,
    "forms.IntakeItem": ROOM_LEAF,  # a code, whose context has room 0
    "forms.IntakeCode": ROOM_UNDER,
    "qr.ScanCode": ROOM_LEAF,
    "quality.Inspection": ROOM_LEAF,
    "quality.Issue": ROOM_UNDER,  # the root names nothing
    "scaffold.Scaffold": ROOM_UNDER,
    "scaffold.ScaffoldInspection": ROOM_LEAF,
    "permits.Permit": ROOM_UNDER,
    "permits.Isolation": ROOM_LEAF,
    "permits.GasTest": ROOM_LEAF,  # a permit, whose work item has room 0
    "models.Model": ROOM_UNDER,  # a document
    "models.ModelRevision": ROOM_LEAF,
    "models.Scope": ROOM_LEAF,
    "models.Viewpoint": ROOM_LEAF,
    "route.Traveler": ROOM_UNDER,  # a traveler that is not long (U2a)
    "assign.Assignment": ROOM_UNDER,  # the same: it counts 0
}
_UNBOUNDED = dict.fromkeys(ROOM, subject_chain.MAX_DEPTH)


def bounded(
    room: dict[str, int], governing: frozenset[str]
) -> tuple[list[str], dict[str, tuple[str, ...]], set[str]]:
    """``(links, edges, governing)`` for ``deep_chains`` with the depth bound in the node: ``T@n``
    is a record of link type ``T`` whose own chain has at most ``n`` hops; with none it is the
    plain name ``T`` and ends the chain. A traveler counts 0 but the statement follows its
    subject, so it is one node whatever the bound."""
    traveler = "route.Traveler"
    edges: dict[str, tuple[str, ...]] = {}
    sources = set(governing)

    def node(record_type: str, bound: int) -> str:
        if record_type == traveler:
            name, next_bound = traveler, ROOM_LEAF
        elif record_type not in EDGES or bound < 1:
            return record_type
        else:
            name = f"{record_type}@{min(bound, room[record_type] + 1)}"
            next_bound = min(room[record_type], bound - 1)
            if record_type in governing:
                sources.add(name)
        if name not in edges:
            edges[name] = ()
            edges[name] = tuple(node(t, next_bound) for t in EDGES[record_type])
        return name

    for record_type in EDGES:
        node(record_type, room[record_type] + 1)
    return list(edges), edges, sources


def governing_types() -> frozenset[str]:
    types: set[str] = set()
    for source in confidential_sources():
        types |= source.record_types
        for child in source.children:
            types |= child.record_types
    return frozenset(types)


def test_the_real_tree_has_no_chain_that_ends_at_a_record_without_a_class() -> None:
    links = [link.record_type for link in cf.subject_links()]
    assert undeclared(links, EDGES) == [], "state what the subject of each row can be"
    assert set(ROOM) == set(EDGES)
    assert "techreg.Item" in governing_types()
    hops = cf._HOPS  # pyright: ignore[reportPrivateUsage]
    nodes, edges, sources = bounded(ROOM, governing_types())
    assert deep_chains(nodes, edges, sources, hops) == []


def test_without_the_writers_rooms_the_same_rows_are_deep() -> None:
    """What the commands accepted before the depth rule: a gas test, a permit, a punch item."""
    nodes, edges, sources = bounded(_UNBOUNDED, governing_types())
    found = deep_chains(nodes, edges, sources, cf._HOPS)  # pyright: ignore[reportPrivateUsage]
    types = {tuple(name.split("@")[0] for name in chain) for chain in found}
    assert ("permits.GasTest", "permits.Permit", "quality.PunchItem") in types
    assert ("forms.IntakeItem", "forms.IntakeCode", "quality.Inspection") in types
    assert ("qr.ScanCode", "permits.Permit", "quality.Inspection") in types


def test_no_row_takes_a_constraint() -> None:
    """The statement reads a constraint's subject only of the record under test, so no depth
    leaves room for one (the writers: ``tests/confidentiality/test_subject_depth.py``)."""
    assert all("core.Constraint" not in targets for targets in EDGES.values())
    assert max(ROOM.values()) < subject_chain.MAX_DEPTH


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
    """The chain code, inspection, traveler, item ends at the traveler: the real tree passes because
    the traveler is a source, and without that source the lint fails."""
    links = [link.record_type for link in cf.subject_links()]
    assert "route.Traveler" in governing_types()
    without = governing_types() - {"route.Traveler"}
    found = deep_chains(links, EDGES, without, cf._HOPS)  # pyright: ignore[reportPrivateUsage]
    assert ("qr.ScanCode", "quality.Inspection", "route.Traveler") in found
    assert ("assign.Assignment", "route.Traveler", "techreg.Item") not in found  # lands on a source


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
