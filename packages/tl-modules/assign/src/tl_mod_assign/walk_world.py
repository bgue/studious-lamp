"""The walk harness of the route and assign surfaces (P2-RT1 S4; ADR-0016, ADR-0040 decision 27).

``WalkWorld`` builds, through commands only, an open scope item and a restricted one, a traveler on
each and an assignment on each, and gives the five readers the existing walks use: a plain user, a
document controller, an agent, an admin and the system. A hidden record must answer as one that
never existed, on every surface: ``assert_hidden_equals_missing`` compares the two answers (status,
body text, count). A surface ticket (web, QR, CLI) adds one walk row: it calls the surface as each
reader for the open record, the restricted one and an id that was never made, wraps each reply with
``Answer`` (``answer_of_response`` for an HTTP reply, ``answer_of_error`` for a raised refusal) and
compares them; see the README of this package.

No awp record carries a confidentiality class (D22), so the restricted scope item is classed by a
test-only confidential source (a table of ids and classes) that ``classify`` installs. A traveler is
then hidden with its item and an assignment with its traveler, by the real ``SUBJECT_LINKS`` rows;
nothing here patches ``is_hidden``. Everything the walk needs is made before the class is set (as a
person who may read it), so the one world serves every reader.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import Connection, event, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.modules import ConfidentialSource, confidential_sources

from tl_mod_assign.testing import RtWorld

SCOPE_ITEM: Final = "awp.ScopeItem"
CLASS_TABLE: Final = "rt1_walk_class"
#: A word only the restricted scope item (and what hangs on it) holds: no response a reader who
#: may not read the item gets may hold it.
SECRET_WORD: Final = "SECRETSLAB"
#: An id that was never made (a ULID of the right shape).
MISSING_ID: Final = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
MISSING_KEY: Final = "P123-TRV-9999"

#: The five readers, by name. ``user``, ``controller`` (a document controller) and ``admin`` are
#: people; ``agent`` reads at the lowest class and can never be named; ``system`` reads everything.
READERS: Final[dict[str, cf.Viewer]] = {
    "user": cf.Viewer(actor="user:rob", level=0, account="user:rob"),
    "controller": cf.Viewer(actor="user:dora", level=1, account="user:dora"),
    "agent": cf.Viewer(actor="agent:bot", level=0, account=""),
    "admin": cf.Viewer(actor="user:ada", level=1, account="user:ada"),
    "system": cf.Viewer(actor="system", level=1, account="", system=True),
}
#: The readers that read the restricted scope item and so what hangs on it.
MAY_READ_SECRET: Final = frozenset({"controller", "admin", "system"})


@dataclass(frozen=True)
class Answer:
    """What a surface said: its status (an HTTP status; 200 or the refusal's class name's status
    for a call that is not HTTP), its body text and how many records it counted, if it counts."""

    status: int | str
    body: str
    count: int | None = None


def answer_of_response(response: Any, *, count: int | None = None) -> Answer:
    """An ``Answer`` from an HTTP reply (anything with ``status_code`` and ``content``)."""
    body = response.content.decode("utf-8", errors="replace")
    return Answer(int(response.status_code), body, count)


def answer_of_error(error: BaseException, *, count: int | None = None) -> Answer:
    """An ``Answer`` from a refusal raised by a command or a view: its class and its text."""
    return Answer(type(error).__name__, str(error), count)


def assert_hidden_equals_missing(
    hidden: Answer, missing: Answer, *, swap: dict[str, str] | None = None
) -> None:
    """The answer for a hidden record is the answer for one that never existed: the same status,
    the same counts and the same text once ``swap`` (the hidden id, key or word to the missing
    one) has been applied to the hidden answer's text."""
    body = hidden.body
    for hidden_word, missing_word in (swap or {}).items():
        body = body.replace(hidden_word, missing_word)
    assert hidden.status == missing.status, (hidden, missing)
    assert hidden.count == missing.count, (hidden, missing)
    assert body == missing.body, (hidden, missing)


@contextmanager
def count_statements(conn: Connection) -> Iterator[list[str]]:
    """The statements ``conn`` runs inside the block (to prove a read asks a fixed number)."""
    seen: list[str] = []

    def record(_c: Any, _cur: Any, statement: str, *_rest: Any) -> None:
        seen.append(statement)

    event.listen(conn.engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(conn.engine, "before_cursor_execute", record)


class WalkWorld(RtWorld):
    """``RtWorld`` plus an open and a restricted line of work. ``build`` then ``classify`` once."""

    open_item = ""
    secret_item = ""
    open_traveler = ""
    secret_traveler = ""
    open_assignment = ""
    secret_assignment = ""

    def people(self) -> None:
        super().people()
        self.person("dora", ("user", "document_controller"))
        self.grant("dora", "route", "superuser")
        self.grant("dora", "assign", "superuser")
        self.grant("dora", "quality", "superuser")

    def build(self) -> None:
        """Two scope items, a traveler on each, an assignment of two steps on each (all by
        ``uma``, who reads both while no class is set)."""
        self.open_item = self.scope_item()
        self.secret_item = self.scope_item(description=SECRET_WORD)
        self.open_traveler = self.traveler("uma", self.open_item)
        self.secret_traveler = self.traveler("uma", self.secret_item)
        self.open_assignment = self.offer(self.open_traveler)
        self.secret_assignment = self.offer(self.secret_traveler)

    def scope_item(
        self,
        commodity: str = "concrete",
        qty: str = "12",
        cold: bool = False,
        *,
        description: str = "Slab pour",
    ) -> str:
        made = self.call(
            "uma",
            "CreateScopeItem",
            commodity=commodity,
            description=description,
            qty=qty,
            uom="m3",
            est_hours="8.0",
        )
        item = str(made.stream_id)
        if cold:
            self.set_psets(item, {"site": {"cold_weather": True}})
        return item

    def offer(self, traveler: str, to: str = "rob", who: str = "uma") -> str:
        """An assignment of ``formwork`` and ``rebar`` of ``traveler`` to ``to`` (the id)."""
        lines = [
            {"kind": "step", "traveler_id": traveler, "step_key": key}
            for key in ("formwork", "rebar")
        ]
        made = self.call(
            who,
            "OfferAssignment",
            assignee_id=f"user:{to}",
            window_start="2026-12-02",
            window_end="2026-12-03",
            lines=lines,
        )
        return str(made.stream_id)

    def classify(self, monkeypatch: Any) -> None:
        """Set the class of every scope item: ``restricted`` for the secret one, ``internal`` for
        the rest, by a test-only confidential source installed with ``monkeypatch`` (a pytest
        ``MonkeyPatch``; the source is removed when it undoes). Call it once, after ``build``."""
        with open_uow(self.db) as uow:
            conn = uow.conn()
            conn.execute(
                text(f"CREATE TABLE {CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT NOT NULL)")
            )
        self.set_class(self.secret_item, "restricted")
        for row in self.rows("SELECT id FROM cur_awp_scope_item"):
            if row["id"] != self.secret_item:
                self.set_class(str(row["id"]), "internal")
        source = ConfidentialSource(
            record_types=frozenset({SCOPE_ITEM}),
            table=CLASS_TABLE,
            id_column="id",
            class_column="cls",
        )
        monkeypatch.setattr(cf, "confidential_sources", lambda: [*confidential_sources(), source])

    def set_class(self, item: str, cls: str) -> None:
        """The class of a scope item (after ``classify`` a new item must be given one, or it is
        hidden from everyone)."""
        with open_uow(self.db) as uow:
            conn = uow.conn()
            conn.execute(text(f"DELETE FROM {CLASS_TABLE} WHERE id = :i"), {"i": item})
            conn.execute(
                text(f"INSERT INTO {CLASS_TABLE} (id, cls) VALUES (:i, :c)"), {"i": item, "c": cls}
            )

    def open_traveler_on_new_item(self, who: str = "uma") -> str:
        """A traveler on a new scope item of the lowest class (after ``classify``)."""
        item = self.scope_item()
        self.set_class(item, "internal")
        return self.traveler(who, item)

    def key(self, record: str) -> str:
        return str(self.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))

    def read(self, reader: str, read: Callable[..., Any], *args: Any, **kw: Any) -> Any:
        """``read(conn, SCOPE, *args, viewer=<reader's viewer>, **kw)`` in a read-only unit."""
        from tl_testkit.quality.punch_world import SCOPE

        with open_uow(self.db, readonly=True) as uow:
            return read(uow.conn(), SCOPE, *args, viewer=READERS[reader], **kw)


__all__ = [
    "MAY_READ_SECRET",
    "MISSING_ID",
    "MISSING_KEY",
    "READERS",
    "SECRET_WORD",
    "Answer",
    "WalkWorld",
    "answer_of_error",
    "answer_of_response",
    "assert_hidden_equals_missing",
    "count_statements",
]
