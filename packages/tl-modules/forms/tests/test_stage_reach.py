"""The stage of a record's form from the JSON route and the terminal (P2-SITEFORMS S9, part A).

``GET /forms/for/{key}?stage=`` and ``tl form for|record KEY --stage`` run the stage binding of the
record's source as the person. A record that is hidden, absent or typeless, a source with no
``stage_binding`` and a stage the source does not know answer the one 404, with the same bytes
whatever the cause, and the source's private ``_context`` never leaves the server. The permits
source is the real one (decision D16 of S3); the web page and its POST are walked in
``packages/tl-web/tests/test_web_forms_stage.py``.
"""

from __future__ import annotations

import json
import typing
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_cli.main import app
from tl_core import confidentiality as cf
from tl_core.forms.registry import load_form_sources
from tl_core.schema_provider import use_provider
from tl_core.services.errors import RecordNotFoundError
from tl_mod_forms import bound, routes, views
from tl_mod_forms import cli as forms_cli
from tl_mod_forms.errors import MSG_UNKNOWN
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import PASSWORD, SCOPE, World, shared_provider
from typer.testing import CliRunner, Result

PROJECT = SCOPE.removeprefix("project:")
NOTE = "all clear"


@pytest.fixture
def pw(new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    target = new_db()
    create_schema(target)
    w = World(target)
    w.people()
    monkeypatch.setattr(permit_handlers, "now", lambda: w.at)
    monkeypatch.setattr(common_handlers, "now", lambda: w.at)

    class Frozen(datetime):  # the terminal reads the clock itself: hold it at the world's
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return w.at

    monkeypatch.setattr(forms_cli, "datetime", Frozen)
    monkeypatch.setattr(routes, "datetime", Frozen)
    with use_provider(shared_provider()):
        yield w


def hidden_active(world: World) -> str:
    secret = world.hidden_record()
    permit = world.request(who="dora", for_record_id=secret)
    world.person("eve", ("user", "document_controller"), grant="superuser")
    world.call("eve", "ApprovePermit", permit=permit)
    world.issue(permit, who="eve")
    return permit


def key_of(world: World, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def ask(world: World, who: str, key: str, stage: str | None) -> Any:
    """``GET /forms/for/{key}`` as ``who``: the route function in the viewer's context."""
    ctx = SimpleNamespace(backend=lambda readonly: open_uow(world.db, readonly=readonly))
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
    with cf.use_viewer(viewer):
        return routes.get_form_for_record(key, ctx, who, PROJECT, stage)  # type: ignore[arg-type]


def refused(world: World, who: str, key: str, stage: str | None) -> str:
    with pytest.raises(RecordNotFoundError) as caught:
        ask(world, who, key, stage)
    return str(caught.value)


def test_the_route_answers_the_binding_of_a_known_stage_without_the_private_context(
    pw: World,
) -> None:
    permit = pw.active()
    key = key_of(pw, permit)
    on = ask(pw, "uma", key, "sign_on")
    assert (on.command, on.available, on.record_type) == ("SignOnPermit", True, "permits.Permit")
    assert on.fixed_args == {"permit": permit}  # the source's own ``_context`` is not a client's
    back = ask(pw, "rob", key, "hand_back")
    assert (back.command, back.available) == ("HandBackPermit", True)
    for got in (on, back):
        assert (
            "_context" not in json.dumps(got.model_dump()) and "ptw-" not in got.model_dump_json()
        )
    own = ask(pw, "uma", key, None)  # no stage: the record's own form, as before
    assert own.record_type == "permits.Permit" and own.command != "SignOnPermit"


def test_a_hidden_an_absent_an_unknown_stage_and_a_source_with_no_stages_answer_the_same(
    pw: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = pw.active()
    key = key_of(pw, permit)
    hidden = key_of(pw, hidden_active(pw))
    texts = {
        "absent": refused(pw, "uma", "P123-PRM-9999", "sign_on"),
        "hidden": refused(pw, "uma", hidden, "sign_on"),
        "unknown stage": refused(pw, "uma", key, "bogus"),
        "hand back by a stranger": refused(pw, "uma", key, "hand_back"),
        "stage on an absent record": refused(pw, "uma", "P123-PRM-9999", "bogus"),
    }
    plain = {
        **load_form_sources(),
        "permits.Permit": SimpleNamespace(  # a source with no stage_binding
            record_type="permits.Permit",
            view_word=load_form_sources()["permits.Permit"].view_word,
            binding=load_form_sources()["permits.Permit"].binding,
        ),
    }
    monkeypatch.setattr(bound, "load_form_sources", lambda: plain)
    monkeypatch.setattr(views, "load_form_sources", lambda: plain)
    texts["a source with no stages"] = refused(pw, "uma", key, "sign_on")
    assert set(texts.values()) == {"no such form"}, texts


def test_the_stage_is_a_plain_string_so_a_bad_one_is_never_a_422_for_a_hidden_record() -> None:
    """A ``Literal`` stage would answer 422 before the record is looked at, and a hidden record
    with a bad stage would differ from one with a good stage (S9 mutation 3)."""
    hint = typing.get_type_hints(routes.get_form_for_record, include_extras=True)["stage"]
    shown = repr(hint)
    assert "Literal" not in shown and "str" in shown


# --- the terminal ---------------------------------------------------------------------------------


class Cli:
    def __init__(self, world: World, tmp: Path) -> None:
        self.world = world
        self.env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp / "session.json")}

    def run(self, who: str, *argv: str) -> Result:
        if str(self.world.db).startswith("postgresql"):
            signed = CliRunner().invoke(
                app,
                ["--db", str(self.world.db), "login", who, "--password-stdin"],
                env=self.env,
                input=PASSWORD,
            )
            assert signed.exit_code == 0, signed.output
        done = CliRunner().invoke(
            app, ["--db", str(self.world.db), *argv, "--actor", f"user:{who}"], env=self.env
        )
        assert "Traceback" not in done.output
        return done


@pytest.fixture
def cli(pw: World, tmp_path: Path) -> Cli:
    return Cli(pw, tmp_path)


def test_tl_form_for_and_record_take_the_stage(pw: World, cli: Cli) -> None:
    permit = pw.active()
    key = key_of(pw, permit)
    shown = cli.run("uma", "form", "for", key, "--project", PROJECT, "--stage", "sign_on")
    assert shown.exit_code == 0, shown.output
    assert "command SignOnPermit" in shown.output and "note  text" in shown.output
    sent = cli.run(
        "uma", "form", "record", key, "--project", PROJECT, "--stage", "sign_on",
        "--answer", f"note={NOTE}",
    )  # fmt: skip
    assert sent.exit_code == 0, sent.output
    assert "recorded SignOnPermit" in sent.output
    rows = pw.rows("SELECT payload FROM events WHERE event_type = 'Permit.SignedOn'")
    assert [json.loads(r["payload"])["person"] for r in rows] == ["user:uma"]
    again = cli.run(
        "uma", "form", "record", key, "--project", PROJECT, "--stage", "sign_on",
        "--answer", f"note={NOTE}",
    )  # fmt: skip
    assert again.exit_code != 0 and "already_signed_on" in again.output  # the form's own reason
    assert len(pw.rows("SELECT 1 FROM events WHERE event_type = 'Permit.SignedOn'")) == 1


def test_tl_form_with_an_unknown_stage_or_a_hidden_or_absent_key_prints_the_same_error(
    pw: World, cli: Cli
) -> None:
    key = key_of(pw, pw.active())
    hidden = key_of(pw, hidden_active(pw))
    outs = {
        (verb, name): cli.run("uma", "form", verb, k, "--project", PROJECT, "--stage", stage)
        for verb in ("for", "record")
        for name, k, stage in (
            ("absent", "P123-PRM-9999", "sign_on"),
            ("hidden", hidden, "sign_on"),
            ("unknown", key, "bogus"),
        )
        # a dev ledger reads as its owner, who reads restricted items: ``for`` of a hidden record
        # is a Postgres walk (a signed-in person); ``record`` reads as ``--actor``
        if (verb, name) != ("for", "hidden")
    }
    for (verb, name), got in outs.items():
        assert got.exit_code != 0, (verb, name)
        assert got.output.replace(hidden, "K").replace(key, "K").replace("P123-PRM-9999", "K") == (
            "error: no form for K\n"
        ), (verb, name, got.output)
    assert MSG_UNKNOWN  # (the unit of work's own text is the status line of the page, not here)
