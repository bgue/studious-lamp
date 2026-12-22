"""The depth lint of the hidden-record statement (ADR-0043 decision 4, design 2.5).

The statement follows a record's subject ``hops`` times (``confidentiality._HOPS``) and the record
it lands on governs. A chain that can go on past that point, to a record whose own subject is a
source, would be governed by a record that has no class of its own: the hidden record would read as
visible. The lint finds every such chain from the declarations alone: it takes no database and no
module state, so a test can plant a deep chain and the next pack inherits it.

``links`` are the record types that have a subject (the ``SUBJECT_LINKS`` rows); ``edges`` say, for
each link type, which record types its subject can be (only the types that matter: other link types
and sources; a plain record ends a chain); ``governing`` are the record types of every
``ConfidentialSource`` and of its ``ChildSource`` declarations. A chain is a violation when it
lands, after ``hops`` hops, on a record type that has a subject, is not governing, and can still
reach a governing type.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping


def reaches(
    start: str,
    links: Collection[str],
    edges: Mapping[str, Collection[str]],
    governing: Collection[str],
) -> bool:
    """Whether a chain from ``start`` can come to a governing type, however long."""
    seen: set[str] = set()
    stack = [start]
    while stack:
        found = stack.pop()
        if found in seen:
            continue
        seen.add(found)
        if found != start and found in governing:
            return True
        if found in links:
            stack.extend(edges.get(found, ()))
    return False


def deep_chains(
    links: Collection[str],
    edges: Mapping[str, Collection[str]],
    governing: Collection[str],
    hops: int,
) -> list[tuple[str, ...]]:
    """Every chain of ``hops`` hops that ends on a link type that is not governing but can still
    reach a governing type (sorted). Empty when the tree is sound."""
    found: set[tuple[str, ...]] = set()

    def walk(path: tuple[str, ...]) -> None:
        last = path[-1]
        if len(path) == hops + 1:
            if last in links and last not in governing and reaches(last, links, edges, governing):
                found.add(path)
            return
        if last not in links:
            return  # a record with no subject ends the chain: it governs itself
        for nxt in edges.get(last, ()):
            walk((*path, nxt))

    for start in links:
        walk((start,))
    return sorted(found)


def undeclared(links: Collection[str], edges: Mapping[str, Collection[str]]) -> list[str]:
    """The link types that have no row in ``edges`` (a new ``SUBJECT_LINKS`` row must say what its
    subject can be), and the rows of ``edges`` that name no link type (a stale row)."""
    return sorted({*links} ^ {*edges})
