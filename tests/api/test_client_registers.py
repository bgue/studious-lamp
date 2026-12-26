"""The register methods on both clients (P2-KIT-S5): the embedded client and ``ApiClient``.

The ledger of ``test_client_scaffold``, built by the scaffold module's commands. Each person has one
client of each kind on the same database: equal values, and the same exception with the same text
for every refusal. The fake of the screen tests serves the five scaffolds of ``seed_scaffolds``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any

import pytest
import test_client_scaffold
from sqlalchemy import text
from test_client_scaffold import MISSING, PEOPLE, PROJECT, Rig, load_world, plain
from tl_adapters.db import DbTarget, open_uow
from tl_api.backend import open_backend
from tl_api.errors import ApiError
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import load_modules, use_modules
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_mod_scaffold.module import SCAFFOLD_COMMANDS
from tl_testkit.subjects import fill_subjects
from tl_testkit.tui.fakes import FakeClient
from tl_testkit.tui.fakes_scaffold import seed_scaffolds
from tl_tui.embedded import EmbeddedClient

rig = test_client_scaffold.rig  # its ledger and clients
SLUG = "scaffolds"
DESIGN = next(c.model for c in SCAFFOLD_COMMANDS if c.model.__name__ == "DesignScaffold")


def both(rig: Rig, who: str) -> tuple[Any, Any]:
    return rig.api[who], rig.embedded[who]


def refusal(call: Callable[[], Any]) -> tuple[type, str, str]:
    with pytest.raises(Exception) as raised:
        call()
    error = raised.value
    return type(error), str(error), getattr(error, "error", "")


@pytest.mark.parametrize("who", PEOPLE)
def test_the_reads_give_equal_answers_on_both_clients(rig: Rig, who: str) -> None:
    api, emb = both(rig, who)
    for kwargs in (
        {},
        {"limit": 2, "offset": 1},
        {"list_name": "due"},
        {"filters": {"state": "In Use", "tag": "yellow"}},
        {"filters": {"overdue": "true"}},
        {"limit": 0, "offset": -3},
    ):
        assert plain(api.list_register(PROJECT, SLUG, **kwargs)) == plain(
            emb.list_register(PROJECT, SLUG, **kwargs)
        ), kwargs
    key = rig.keys["in_use"]
    assert plain(api.get_register_record(PROJECT, SLUG, key)) == plain(
        emb.get_register_record(PROJECT, SLUG, key)
    )
    for fmt in ("csv", "jsonl"):
        assert api.export_register(PROJECT, SLUG, fmt=fmt) == emb.export_register(
            PROJECT, SLUG, fmt=fmt
        )
    assert api.export_register(
        PROJECT, SLUG, fmt="csv", list_name="due", filters={"tag": "green"}
    ) == emb.export_register(PROJECT, SLUG, fmt="csv", list_name="due", filters={"tag": "green"})


def test_the_picker_gives_equal_options_and_sends_the_query(rig: Rig) -> None:
    api, emb = both(rig, "uma")
    every = api.register_options(PROJECT, "RegisterScaffold", "request_id")
    assert every and every == emb.register_options(PROJECT, "RegisterScaffold", "request_id")
    narrowed = api.register_options(PROJECT, "RegisterScaffold", "request_id", query=every[0].key)
    assert narrowed == [every[0]]
    assert narrowed == emb.register_options(
        PROJECT, "RegisterScaffold", "request_id", query=every[0].key
    )


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.list_register(PROJECT, "nothing"),
        lambda c: c.list_register(PROJECT, ".."),
        lambda c: c.list_register(PROJECT, SLUG, list_name="zzz"),
        lambda c: c.list_register(PROJECT, SLUG, filters={"zzz": "1"}),
        lambda c: c.list_register(PROJECT, SLUG, filters={"tag:x": "1"}),
        lambda c: c.list_register(PROJECT, SLUG, filters={"tag": "blue"}),
        lambda c: c.list_register(PROJECT, SLUG, filters={"tag": "a:b"}),
        lambda c: c.get_register_record(PROJECT, SLUG, MISSING),
        lambda c: c.get_register_record(PROJECT, SLUG, "a/b"),
        lambda c: c.get_register_record(PROJECT, SLUG, ".."),
        lambda c: c.get_register_record(PROJECT, SLUG, ""),
        lambda c: c.export_register(PROJECT, SLUG, fmt="xml"),
        lambda c: c.register_options(PROJECT, "NoSuchCommand", "x"),
        lambda c: c.register_options(PROJECT, "RaiseRequisition", "x"),
        lambda c: c.register_options(PROJECT, "RegisterScaffold", "title"),
        lambda c: c.register_options(PROJECT, "RegisterScaffold", ".."),
    ],
)
def test_a_refusal_is_the_same_on_both_clients(rig: Rig, call: Callable[[Any], Any]) -> None:
    api, emb = both(rig, "uma")
    assert refusal(lambda: call(api)) == refusal(lambda: call(emb))


def test_the_refusals_are_the_documented_classes(rig: Rig) -> None:
    for client in both(rig, "uma"):
        with pytest.raises(RecordNotFoundError, match="no such record"):
            client.get_register_record(PROJECT, SLUG, MISSING)
        with pytest.raises(ValueError, match="unknown filter"):
            client.list_register(PROJECT, SLUG, filters={"zzz": "1"})
        with pytest.raises(ApiError) as raised:
            client.list_register(PROJECT, "nothing")
        assert (raised.value.status, raised.value.error) == (404, "register_not_found")


def design(rig: Rig, actor: str, name: str) -> Command:
    detail = rig.embedded["uma"].get_register_record(PROJECT, SLUG, rig.keys[name])
    record = detail.row["id"]
    return DESIGN.model_validate(
        {"actor": actor, "source": "tui", "scope": f"project:{PROJECT}", "scaffold": record}
    )


def test_kit_command_runs_on_both_clients(rig: Rig) -> None:
    api, emb = both(rig, "uma")
    command = design(rig, "user:uma", "formula")  # Requested
    result = api.kit_command("DesignScaffold", command)
    assert result.events
    with pytest.raises(Exception, match="Requested") as again:
        emb.kit_command("DesignScaffold", command)
    assert refusal(lambda: api.kit_command("DesignScaffold", command))[0] is again.type
    assert emb.get_register_record(PROJECT, SLUG, rig.keys["formula"]).row["state"] == "Designed"


def test_kit_command_runs_in_process_and_notes_its_own_write(rig: Rig) -> None:
    emb = rig.embedded["uma"]
    result = emb.kit_command("DesignScaffold", design(rig, "user:uma", "formula"))
    assert result.events and result.version > 1
    assert emb.own_writes.note(result) is result


def test_kit_command_keeps_the_gates(rig: Rig) -> None:
    command = design(rig, "user:rob", "formula")
    for client in both(rig, "uma"):
        with pytest.raises(ForbiddenError, match="not a kit command"):
            client.kit_command("RaiseRequisition", command)
        with pytest.raises(ForbiddenError, match="not a kit command"):
            client.kit_command("ErectScaffold", command)
    with pytest.raises(ForbiddenError, match="actor"):
        rig.embedded["uma"].kit_command("DesignScaffold", command)


def test_no_embedded_client_is_made_for_an_agent(rig: Rig) -> None:
    with pytest.raises(ValueError, match="agent_must_propose"):
        EmbeddedClient(rig.embedded["uma"]._uow, actor="agent:bot")  # pyright: ignore[reportPrivateUsage, reportArgumentType]


# --- hidden rows and missing words, in process as over HTTP -------------------------------------


@pytest.fixture
def targets() -> list[DbTarget]:
    return []


@pytest.fixture
def new_db(new_db: Callable[[], DbTarget], targets: list[DbTarget]) -> Callable[[], DbTarget]:
    """The suite's ``new_db``, remembering what it made, so a test can seed the rig's ledger."""

    def make() -> DbTarget:
        targets.append(new_db())
        return targets[-1]

    return make


@dataclass
class Hidden:
    """A restricted scaffold and a restricted request in the rig's ledger, and one open request."""

    db: DbTarget
    key: str  # the hidden scaffold
    request_id: str  # the hidden request
    request_key: str
    open_request_id: str

    @contextmanager
    def client(self, who: str) -> Iterator[EmbeddedClient]:
        factory = open_backend(self.db)
        try:
            yield EmbeddedClient(factory, actor=f"user:{who}")
        finally:
            factory.close()


@pytest.fixture
def hidden(rig: Rig, targets: list[DbTarget]) -> Hidden:
    db = targets[-1]
    world = load_world().World(db)
    secret = world.hidden_record()
    scaffold = world.register(location_text="Hidden unit")
    spare = world.request(body={"subject": "Hidden request"})
    shown = world.request(body={"subject": "Open request"})
    with open_uow(db) as uow:
        for table, record in (
            ("cur_scaffold_scaffold", scaffold),
            ("cur_requisitions_scaffold_request", spare),
        ):
            uow.conn().execute(
                text(f"UPDATE {table} SET for_record_id = :s WHERE id = :i"),
                {"s": secret, "i": record},
            )
            fill_subjects(uow.conn(), [record])
    key, request_key = (
        str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))
        for record in (scaffold, spare)
    )
    return Hidden(db, key, spare, request_key, shown)


def test_a_hidden_row_is_left_out_of_every_read_of_both_clients(rig: Rig, hidden: Hidden) -> None:
    with hidden.client("dora") as cleared:  # the rows are there for who may read them
        assert cleared.list_register(PROJECT, SLUG).total == 6
        offered = cleared.register_options(PROJECT, "RegisterScaffold", "request_id")
        assert hidden.request_id in [o.id for o in offered]
    for client in both(rig, "rob"):
        page = client.list_register(PROJECT, SLUG)
        assert page.total == len(page.rows) == 5
        assert hidden.key not in [r["key"] for r in page.rows]
        for fmt in ("csv", "jsonl"):
            assert hidden.key not in client.export_register(PROJECT, SLUG, fmt=fmt)
        options = client.register_options(PROJECT, "RegisterScaffold", "request_id")
        ids = [o.id for o in options]
        assert hidden.open_request_id in ids and hidden.request_id not in ids
        asked = client.register_options(
            PROJECT, "RegisterScaffold", "request_id", query=hidden.request_key
        )
        assert asked == []
        assert refusal(
            lambda c=client: c.get_register_record(PROJECT, SLUG, hidden.key)
        ) == refusal(lambda c=client: c.get_register_record(PROJECT, SLUG, MISSING))


@contextmanager
def view_word(word: str) -> Iterator[None]:
    """The installed modules, the scaffold register asking ``word`` to be viewed."""
    specs = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            kit = replace(spec.kit, records=(replace(first, view_word=word), *rest))
            spec = replace(spec, kit=kit)
        specs.append(spec)
    with use_modules(specs):
        yield


def test_in_process_a_read_without_the_view_word_is_refused(rig: Rig) -> None:
    key = rig.keys["in_use"]
    with view_word("scaffold.tag.green"):  # a controller's word
        for read in (
            lambda c: c.list_register(PROJECT, SLUG),
            lambda c: c.get_register_record(PROJECT, SLUG, key),
            lambda c: c.get_register_record(PROJECT, SLUG, MISSING),
            lambda c: c.export_register(PROJECT, SLUG, fmt="csv"),
        ):
            with pytest.raises(ForbiddenError):
                read(rig.embedded["uma"])
        assert rig.embedded["sue"].list_register(PROJECT, SLUG).total == 5


def test_in_process_the_picker_without_the_commands_word_is_refused(
    rig: Rig, hidden: Hidden
) -> None:
    with hidden.client("vera") as viewer:  # a viewer of scaffold
        assert viewer.list_register(PROJECT, SLUG).total == 5
        with pytest.raises(ForbiddenError, match="RegisterScaffold"):
            viewer.register_options(PROJECT, "RegisterScaffold", "request_id")


# --- the fake of the screen tests ---------------------------------------------------------------


def test_the_fake_serves_the_seeded_scaffolds() -> None:
    fake = FakeClient()
    keys = seed_scaffolds(fake)
    page = fake.list_register(PROJECT, SLUG)
    assert page.total == 5 and [r["key"] for r in page.rows] == keys
    assert page.rows[2]["subject"] == "Scaffold 3" and page.rows[2]["tag"] == "green"
    due = fake.list_register(PROJECT, SLUG, list_name="due")
    assert [r["key"] for r in due.rows] == [keys[2], keys[4]]
    assert fake.list_register(PROJECT, SLUG, filters={"state": "Modify"}).total == 1
    assert fake.list_register(PROJECT, SLUG, limit=2, offset=1).rows == page.rows[1:3]
    detail = fake.get_register_record(PROJECT, SLUG, keys[4])
    assert [c["result"] for c in detail.children["inspections"]] == ["pass", "fail"]
    assert detail.row["modify_reason"] == "Cracked toe board"
    assert fake.export_register(PROJECT, SLUG, fmt="csv").startswith("key,subject,state,tag")
    assert fake.register_options(PROJECT, "RegisterScaffold", "request_id") == []
    for call in (
        lambda: fake.get_register_record(PROJECT, SLUG, MISSING),
        lambda: fake.list_register(PROJECT, "nothing"),
        lambda: fake.list_register(PROJECT, SLUG, filters={"zzz": "1"}),
    ):
        with pytest.raises((RecordNotFoundError, ApiError, ValueError)):
            call()
    command = DESIGN.model_validate(
        {"actor": "user:uma", "source": "tui", "scope": "project:P123", "scaffold": "SCF-1"}
    )
    fake.kit_command("DesignScaffold", command)
    assert fake.kit_commands == [command]
    with pytest.raises(ForbiddenError):
        fake.kit_command("ErectScaffold", command)
