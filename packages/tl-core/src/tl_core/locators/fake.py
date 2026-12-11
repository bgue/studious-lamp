"""The fake locator, for development and tests (ADR-0023 decision 2; entry point ``fake``).

It answers from ``fake_data.py`` (or from a mapping a test gives) and **ignores the viewer on
purpose**: the restricted-document hit is in the raw page, and ``visible_page`` is what keeps it
from a reader. No clock, no randomness, no network. Its own cursor is ``o<offset>``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING

from sqlalchemy import Connection, bindparam, text

from tl_core.locators import fake_data as data
from tl_core.locators.contract import (
    DrawingHit,
    Hit,
    Locator,
    LocatorPage,
    LocatorQuery,
    ModelHit,
)
from tl_core.locators.fragment import DrawingFragment, ModelFragment, print_fragment

if TYPE_CHECKING:
    from tl_core.confidentiality import Viewer


class FakeLocator:
    """Hits of a record, in the order given, a raw page at a time."""

    def __init__(
        self,
        lookup: Callable[[str], Sequence[Hit]],
        *,
        index_as_of: str | None = data.INDEX_AS_OF,
    ) -> None:
        self._lookup = lookup
        self._as_of = index_as_of

    @classmethod
    def from_hits(
        cls, mapping: Mapping[str, Sequence[Hit]], *, index_as_of: str | None = data.INDEX_AS_OF
    ) -> FakeLocator:
        """A fake over ``mapping`` (record id -> hits); an unknown record has none."""
        held = {k: tuple(v) for k, v in mapping.items()}
        return cls(lambda record_id: held.get(record_id, ()), index_as_of=index_as_of)

    @classmethod
    def from_connection(cls, conn: Connection) -> FakeLocator:
        """The demo data, keyed by the record's number and resolved through ``conn``."""
        return cls(lambda record_id: _demo_hits(conn, record_id))

    def locate(
        self, query: LocatorQuery, viewer: Viewer, *, limit: int, cursor: str | None
    ) -> LocatorPage:
        hits = [h for h in self._lookup(query.record_id) if _kind(h) in query.kinds]
        start = _offset(cursor)
        chunk = hits[start : start + limit]
        more = start + limit < len(hits)
        return LocatorPage(
            hits=tuple(chunk),
            index_as_of=self._as_of,
            next_cursor=f"o{start + limit}" if more else None,
        )


def _kind(hit: Hit) -> str:
    return "model" if isinstance(hit, ModelHit) else "drawing"


def _offset(cursor: str | None) -> int:
    if cursor is None:
        return 0
    if not cursor.startswith("o") or not cursor[1:].isdigit():
        raise ValueError("not a fake cursor")
    return int(cursor[1:])


def _numbers_of(specs: Sequence[data.Spec]) -> set[str]:
    keys: set[str] = set()
    for spec in specs:
        if isinstance(spec, data.DrawingSpec):
            keys.add(spec.document)
            if spec.revision is not None:
                keys.add(f"{spec.document}@{spec.revision}")
        else:
            keys.update((spec.document, spec.model))
    return keys


def _demo_hits(conn: Connection, record_id: str) -> tuple[Hit, ...]:
    row = conn.execute(
        text("SELECT key FROM cur_core_record WHERE id = :i"), {"i": record_id}
    ).first()
    specs = data.DATA.get(str(row[0])) if row is not None and row[0] else None
    if not specs:
        return ()
    statement = text(
        "SELECT id, key FROM cur_core_record WHERE key IN :keys ORDER BY scope, id"
    ).bindparams(bindparam("keys", expanding=True))
    ids: dict[str, str] = {}
    for found_id, key in conn.execute(statement, {"keys": sorted(_numbers_of(specs))}):
        ids.setdefault(str(key), str(found_id))
    hits: list[Hit] = []
    for spec in specs:
        made = _hit(spec, ids)
        if made is not None:
            hits.append(made)
    return tuple(hits)


def _hit(spec: data.Spec, ids: Mapping[str, str]) -> Hit | None:
    doc = ids.get(spec.document)
    if doc is None:
        return None
    if isinstance(spec, data.DrawingSpec):
        rev = "~"
        if spec.revision is not None:
            found = ids.get(f"{spec.document}@{spec.revision}")
            if found is None:
                return None
            rev = found
        fragment = print_fragment(
            DrawingFragment(doc=doc, rev=rev, page=spec.page, region=spec.region)
        )
        return DrawingHit(doc, fragment, spec.label, spec.confidence, spec.matched_on)
    model = ids.get(spec.model)
    if model is None:
        return None
    fragment = print_fragment(
        ModelFragment(
            doc=doc, rev="~", scope=None, elements=spec.elements, box=spec.box, camera=None
        )
    )
    return ModelHit(doc, model, fragment, spec.label, spec.confidence, spec.matched_on)


def build_fake_locator(conn: Connection) -> Locator:
    """The entry point ``fake``: the factory ``(conn) -> Locator``."""
    return FakeLocator.from_connection(conn)
