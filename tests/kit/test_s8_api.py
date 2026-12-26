"""S8: the API answers for scaffold as it did on the hand-written module.

The nine commands go through ``POST /commands/...`` and the register is read through the four
scaffold routes; each status and body was recorded from the hand-written module (``s8_oracle``).
The rest of the world (requests, work packages) is made as the other oracle tests make it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core.auth import sessions
from tl_mod_scaffold import _kit
from tl_testkit.api.harness import Harness
from tl_testkit.scaffold.scaffold_world import PASSWORD, SCOPE, World
from tl_testkit.subjects import fill_subjects

from tests.kit import s8_oracle as s8
from tests.kit.s8_oracle import every_value_used  # noqa: F401
from tests.kit.test_s3_same import Script, the_dismantle_check, the_life

COMMANDS = frozenset(c.name for c in _kit.KIT.commands)
PEOPLE = ("uma", "dora", "vera", "rob")
BASE = "/projects/P123"


class ApiRefused(Exception):
    pass


class ApiWorld(World):
    """The scaffold world whose scaffold commands go through the API."""

    def __init__(self, db: DbTarget, harness: Harness) -> None:
        super().__init__(db)
        self.h = harness
        self.tokens: dict[str, str] = {}
        self.answers: list[Any] = []

    def client(self, who: str) -> Any:
        if who not in self.tokens:
            signed = sessions.sign_in(self.h.backend, username=who, password=PASSWORD)
            self.tokens[who] = signed[1]
        client = self.h.client_for(None)
        client.headers.update({"Authorization": f"Bearer {self.tokens[who]}"})
        return client

    def call(self, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
        if name not in COMMANDS:
            return super().call(who, name, **fields)
        body = {k: v.isoformat() if isinstance(v, datetime) else v for k, v in fields.items()}
        said = self.client(who).post(f"/commands/{name}", json={"scope": scope, **body})
        answer = said.json()
        self.answers.append([name, who, said.status_code, answer])
        if said.status_code != 200:
            raise ApiRefused(said.text)
        return SimpleNamespace(
            stream_id=answer["stream_id"],
            key=answer["key"],
            version=answer["version"],
            events=[SimpleNamespace(**e) for e in answer["events"]],
        )

    def read(self, who: str, path: str, **params: Any) -> None:
        said = self.client(who).get(f"{BASE}/{path}", params=params)
        kind = said.headers.get("content-type", "")
        found = said.json() if "application/json" in kind else said.text
        self.answers.append([who, path, params, said.status_code, found])


@pytest.fixture
def api(db: DbTarget, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[ApiWorld]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    harness = Harness.build(tmp_path, target=db)
    try:
        yield ApiWorld(db, harness)
    finally:
        harness.close()


def reads(w: ApiWorld) -> None:
    keys = [
        str(r["key"])
        for r in w.rows(
            "SELECT key FROM cur_core_record WHERE type = 'scaffold.Scaffold' ORDER BY key"
        )
    ]
    for who in PEOPLE:
        for params in ({}, {"state": "Removed"}, {"tag": "green"}, {"overdue": True}):
            w.read(who, "scaffolds", **params)
        w.read(who, "scaffolds", limit=2)
        w.read(who, "scaffold-due")
        for fmt in ("csv", "jsonl"):
            w.read(who, "scaffold-export", format=fmt)
        for key in (*keys, "P123-SCF-9999"):
            w.read(who, f"scaffolds/{key}")


def hidden_one(w: ApiWorld) -> None:
    """A scaffold whose request serves a restricted record, tagged and past its day."""
    request = w.request()
    subject = w.hidden_record()
    with open_uow(w.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": subject, "i": request},
        )
        fill_subjects(uow.conn(), [request])
    made = w.register(request, who="dora")
    w.advance_as(made, "Erecting", "dora")
    w.call("dora", "TagScaffoldGreen", scaffold=made)


@pytest.mark.parametrize("script", [the_life, the_dismantle_check], ids=lambda f: f.__name__)
def test_the_api_answers_as_before(api: ApiWorld, script: Callable[[Script], None]) -> None:
    api.people()
    script(Script(api, datetime.now().astimezone()))
    hidden_one(api)
    with open_uow(api.db) as uow:  # some standing scaffolds are past their next day
        uow.conn().execute(
            text(
                "UPDATE cur_scaffold_scaffold SET next_due_on = '2026-01-01' "
                "WHERE next_due_on IS NOT NULL"
            )
        )
    reads(api)
    s8.expect("api", s8.Ids().map(api.answers))
