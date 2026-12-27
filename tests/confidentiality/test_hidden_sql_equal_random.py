"""P2-HSQL-B: the old statement and the stored-subject statement agree on 3,000 random records.

Random chains of every linked type, constraints (some about a constraint), travelers with a class of
their own, drafts, empty, dangling, self and circular subjects, over the hand-written world of
``test_hidden_sql_equal_old``. The second subjects (a scope's own document, a viewpoint's pinned
one) are the one thing the old statement never read, so they are the one difference allowed, and it
is computed, not assumed.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf

from tests.confidentiality.old_links import OLD_LINKS
from tests.confidentiality.test_hidden_sql_equal_old import (
    CORR,
    DOC,
    SUB,
    VIEWERS,
    Row,
    build_world,
    ids_of,
    old_hidden_sql,
    world_rows,
)

COUNT = 3_000
_CLASSES = ["internal", "restricted", "privileged", "bogus", None]
_ROOTS = {
    CORR: "confidentiality",
    DOC: "confidentiality",
    "techreg.Item": "class",
    "legacy.LoadRun": "confidentiality",
    "core.Note": None,
}


def random_rows(count: int, seed: int = 7) -> tuple[list[Row], dict[str, str]]:
    """``count`` rows whose subjects point back into the rows before them, and, for the scopes and
    viewpoints among them, the document each names as its second subject."""
    rnd = random.Random(seed)
    links = {link[0]: link[3] for link in OLD_LINKS}
    rows: list[Row] = []
    ids: list[str] = []
    documents: list[str] = []
    second: dict[str, str] = {}
    for n in range(count):
        rid = f"r{n:05d}"
        cols: dict[str, str] = {}
        if n < count // 5 or rnd.random() < 0.15:
            kind = rnd.choice(list(_ROOTS))
            column, value = _ROOTS[kind], rnd.choice(_CLASSES)
            if column and value:
                cols[column] = value
            if kind == DOC:
                documents.append(rid)
        else:
            kind = rnd.choice([*links, "core.Constraint"])
            column = links.get(kind, "subject_id")
            required = kind == "core.Constraint"
            subject = (
                rnd.choice(ids)
                if required or rnd.random() < 0.93
                else rnd.choice([None, "nowhere"])
            )
            if subject:
                cols[column] = subject
            if kind == SUB:
                cols["answer_class"] = rnd.choice(["internal", "internal", "restricted"])
                cols["author"] = rnd.choice(["user:ann", "user:bo"])
                if rnd.random() < 0.6:
                    cols["submitted_on"] = "2026-11-01"
            if kind == "route.Traveler" and rnd.random() < 0.3:
                cols["held_class"] = "restricted"
            if kind in ("models.Scope", "models.Viewpoint") and rnd.random() < 0.5:
                own = "document_id" if kind == "models.Scope" else "scope_document_id"
                cols[own] = second[rid] = rnd.choice(documents)
        rows.append((rid, kind, cols))
        ids.append(rid)
    _close_loops(rnd, rows)
    return rows, second


def _close_loops(rnd: random.Random, rows: list[Row]) -> None:
    """Point some linked rows at themselves, some pairs at each other, and some constraints at a
    constraint."""
    columns = {link[0]: link[3] for link in OLD_LINKS} | {"core.Constraint": "subject_id"}
    linked = [n for n, (_, kind, _) in enumerate(rows) if kind in columns]
    picked = rnd.sample(linked, 180)

    def point(n: int, at: int) -> None:
        rows[n][2][columns[rows[n][1]]] = rows[at][0]  # pyright: ignore[reportIndexIssue]

    for n in picked[:60]:
        point(n, n)
    for a, b in zip(picked[60:120:2], picked[61:120:2], strict=True):
        point(a, b)
        point(b, a)
    constraints = [n for n in linked if rows[n][1] == "core.Constraint"]
    for n in rnd.sample(constraints, 30):
        point(n, rnd.choice(constraints))


def test_three_thousand_random_records_get_the_old_answers(
    new_db: Callable[[], DbTarget],
) -> None:
    extra, second = random_rows(COUNT)
    target = new_db()
    create_schema(target)
    with open_uow(target) as uow:
        ids = build_world(uow.conn(), [*world_rows(), *extra])
    each = "SELECT l.id FROM cur_core_record l WHERE l.id IN ({})"
    with open_uow(target, readonly=True) as uow:
        conn = uow.conn()
        for name, viewer in VIEWERS.items():
            old = ids_of(conn, old_hidden_sql(viewer), viewer)
            whole = ids_of(conn, cf.hidden_sql(viewer), viewer)
            sql = cf.hidden_sql(viewer, only="hr.id = l.id")
            assert sql is not None
            assert ids_of(conn, each.format(sql), viewer) == whole, name
            plus = {rid for rid, document in second.items() if document in old}
            assert whole == old | plus, (name, sorted(whole ^ (old | plus))[:10])
            assert len(old) > 300 and len(ids) - len(old) > 300, (name, len(old))


def test_the_random_world_is_not_vacuous() -> None:
    rows, second = random_rows(COUNT)
    subjects = {link[3] for link in OLD_LINKS} | {"subject_id"}
    named = [cols[c] for _, _, cols in rows for c in subjects & cols.keys()]
    assert {kind for _, kind, _ in rows} >= {link[0] for link in OLD_LINKS} | {"core.Constraint"}
    assert "nowhere" in named and len(second) > 50
    assert any(kind == SUB and "submitted_on" not in cols for _, kind, cols in rows)
    about = {
        rid: cols[c] for rid, _, cols in rows for c in subjects & cols.keys()
    }  # one subject column each
    assert sum(rid == to for rid, to in about.items()) >= 30
    assert sum(rid != to and about.get(to) == rid for rid, to in about.items()) >= 30
    kinds = {rid: kind for rid, kind, _ in rows}
    assert any(kinds[rid] == kinds.get(to) == "core.Constraint" for rid, to in about.items())
