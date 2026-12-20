"""The relay opt-in commands and `tl channel relay optin|optout` (P2-FIELD S5, ADR-0038 B).

``RelayThreadMessage`` itself needs a record and a thread: its tests are
``packages/tl-core/tests/test_channels_relay_*.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from channel_support import CHAT_A, SMS_A
from pydantic import ValidationError
from tl_adapters.db import DbTarget, rebuild_projections
from tl_cli.main import app
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import InvalidStateError, RecordNotFoundError
from tl_mod_channel.commands import OptInRelay, OptOutRelay, RelayThreadMessage
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms
from typer.testing import CliRunner

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]
Bind = Callable[..., str]


def flag(sql: Rows, binding_id: str) -> bool:
    (row,) = sql("SELECT relay_opt_in FROM cur_channel_binding WHERE id = :i", i=binding_id)
    return bool(row.relay_opt_in)


def test_an_opt_in_writes_one_event_with_ids_only_and_a_second_none(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    assert not flag(sql, mine)  # off until the person says so
    first = run("rgarcia", "OptInRelay")
    assert [e.event_type for e in first.events] == ["Binding.RelayOptedIn"]
    assert first.events[0].payload == {"binding_id": mine, "feed_policy": "none"}
    assert flag(sql, mine) and run("rgarcia", "OptInRelay").events == []


def test_an_opt_out_reverses_it_and_the_flag_survives_a_rebuild(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows, db: DbTarget
) -> None:
    mine = bind("rgarcia", sms)
    run("rgarcia", "OptInRelay")
    rebuild_projections(db)
    assert flag(sql, mine)
    done = run("rgarcia", "OptOutRelay")
    assert [e.event_type for e in done.events] == ["Binding.RelayOptedOut"]
    assert not flag(sql, mine) and run("rgarcia", "OptOutRelay").events == []
    rebuild_projections(db)
    assert not flag(sql, mine)


def test_with_no_binding_named_every_binding_that_takes_it_is_changed(
    run: Run, sms: FakeSms, chat: FakeChat, bind: Bind, sql: Rows
) -> None:
    first, second = bind("rgarcia", sms, SMS_A), bind("rgarcia", chat, CHAT_A)
    assert len(run("rgarcia", "OptInRelay").events) == 2
    assert flag(sql, first) and flag(sql, second)
    assert len(run("rgarcia", "OptOutRelay", binding_id=first).events) == 1
    assert not flag(sql, first) and flag(sql, second)


def test_stop_still_wins_so_a_binding_that_opted_out_of_notices_cannot_opt_in_to_relay(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    run("rgarcia", "OptOut")
    with pytest.raises(InvalidStateError):
        run("rgarcia", "OptInRelay", binding_id=mine)
    assert run("rgarcia", "OptInRelay").events == [] and not flag(sql, mine)
    run("rgarcia", "OptIn")
    assert len(run("rgarcia", "OptInRelay").events) == 1


def test_a_crew_phone_that_is_notices_only_is_never_relayed_to(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    run("rgarcia", "SetNoticesOnly", binding_id=mine)
    with pytest.raises(InvalidStateError):
        run("rgarcia", "OptInRelay", binding_id=mine)
    assert not flag(sql, mine)


def test_another_person_s_binding_is_a_binding_that_does_not_exist(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    theirs = bind("pnair", sms)
    for name in ("OptInRelay", "OptOutRelay"):
        with pytest.raises(RecordNotFoundError):
            run("rgarcia", name, binding_id=theirs)
        with pytest.raises(RecordNotFoundError):
            run("rgarcia", name)  # rgarcia has none
    with pytest.raises(RecordNotFoundError):
        run("ada", "OptInRelay", binding_id=theirs)  # an admin does not opt in for another
    assert not flag(sql, theirs)


@pytest.mark.parametrize("who", ["scout", "simu"])
@pytest.mark.parametrize("name", ["OptInRelay", "OptOutRelay"])
def test_an_agent_or_a_sim_runs_neither(run: Run, who: str, name: str) -> None:
    with pytest.raises(ForbiddenError):
        run(who, name, access=False)


def test_the_models_take_no_account_and_no_unknown_field() -> None:
    base: dict[str, Any] = {"actor": "user:a", "source": "test", "scope": "company"}
    for model, extra in (
        (OptInRelay, {}),
        (OptOutRelay, {}),
        (RelayThreadMessage, {"record_id": "r", "message_id": "m"}),
    ):
        assert model.model_validate({**base, **extra})
        for field in ("account", "address", "body", "binding_account"):
            with pytest.raises(ValidationError):
                model.model_validate({**base, **extra, field: "x"})


def cli(db: DbTarget, tmp_path: Path, *argv: str) -> Any:
    if str(db).startswith("postgres"):  # `--actor` alone is accepted on a ledger file only
        pytest.skip(
            "the CLI acts as --actor on a ledger file only (ADR-0009); a server needs a session"
        )
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "session.json")}
    return CliRunner().invoke(
        app, ["--db", str(db), "channel", "relay", *argv, "--actor", "user:rgarcia"], env=env
    )


def test_the_cli_opts_in_and_out_and_prints_a_count_only(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows, db: DbTarget, tmp_path: Path
) -> None:
    mine = bind("rgarcia", sms)
    on = cli(db, tmp_path, "optin")
    assert on.exit_code == 0 and on.output.strip() == "relay on  changed 1", on.output
    assert flag(sql, mine)
    assert cli(db, tmp_path, "optin").output.strip() == "relay on  changed 0"
    off = cli(db, tmp_path, "optout")
    assert (
        off.exit_code == 0 and off.output.strip() == "relay off  changed 1" and not flag(sql, mine)
    )
    refused = cli(db, tmp_path, "optin", "--binding", "01HZX0000000000000000000RC")
    assert refused.exit_code == 1 and "no binding with that id" in refused.output
