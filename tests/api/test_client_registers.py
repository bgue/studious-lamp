"""The register methods on both clients (P2-KIT-S5): the embedded client and ``ApiClient``.

The ledger of ``test_client_scaffold``, built by the scaffold module's commands. Each person has one
client of each kind on the same database: equal values, and the same exception with the same text
for every refusal. The fake of the screen tests serves the five scaffolds of ``seed_scaffolds``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import test_client_scaffold
from test_client_scaffold import MISSING, PEOPLE, PROJECT, Rig, plain
from tl_api.errors import ApiError
from tl_core.auth.errors import ForbiddenError
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_mod_scaffold.module import SCAFFOLD_COMMANDS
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
