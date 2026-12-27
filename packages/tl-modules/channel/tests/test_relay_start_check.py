"""``tl channel relay send`` sends from its own process, so it does not run on stale stored
record subjects (P2-HSQL-S)."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import open_uow
from tl_api import startup
from tl_cli.main import app
from tl_mod_channel.handlers.common import use_services
from tl_testkit.channels import relay_world as rw
from tl_testkit.channels.relay_world import chat, clock, db, lab, sms  # noqa: F401 - fixtures
from typer.testing import CliRunner


def empty_table(conn: Connection) -> None:
    conn.execute(text("DELETE FROM cur_core_subject"))


def one_stale_row(conn: Connection) -> None:
    done = conn.execute(
        text("UPDATE cur_core_subject SET subject_id = NULL WHERE subject_id IS NOT NULL")
    )
    assert done.rowcount == 1


def failing_statement(conn: Connection) -> None:
    conn.execute(text("SELECT 1 FROM no_such_SECRET"))


@pytest.mark.parametrize("state", [empty_table, one_stale_row, failing_statement])
def test_a_refused_relay_send_sends_nothing_and_names_no_record(
    lab: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
    state: Any,
) -> None:
    record, message, _ = rw.settle(lab, lab.sms)
    item = rw.correspondence_item(lab)
    with open_uow(lab.db) as uow:
        conn = uow.conn()
        # the punch item is about the item, in the module's column and the stored subject alike
        for sql in (
            "UPDATE cur_quality_punch_item SET source_id = :s WHERE id = :i",
            "UPDATE cur_core_subject SET subject_id = :s WHERE id = :i",
        ):
            conn.execute(text(sql), {"s": item, "i": record})
    key = rw.key_of(lab, record)
    lab.sms.outbox.clear()
    env = {"TL_DB": str(lab.db), "TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "s.json")}
    words = ["channel", "relay", "send", key, message, "--project", "P123"]
    words += ["--actor", "user:rgarcia"]
    if str(lab.db).startswith("postgresql"):  # a server ledger takes a session, not --actor alone
        login = ["login", "rgarcia", "--password-stdin"]
        done = CliRunner().invoke(app, login, env=env, input=rw.PASSWORD)
        assert done.exit_code == 0, done.output

    def send() -> Any:
        adapters = {"fake-sms": lab.sms, "fake-chat": lab.chat}
        with use_services(adapters=lambda: adapters, clock=lab.clock):
            return CliRunner().invoke(app, words, env=env)

    with monkeypatch.context() as patched:
        if state is failing_statement:
            patched.setattr(startup, "subject_drift", failing_statement)
        else:
            with open_uow(lab.db) as uow:
                state(uow.conn())
        refused = send()

    assert refused.exit_code == 1, refused.output
    assert "start again" in refused.output
    assert key not in refused.output and "SECRET" not in refused.output
    assert rw.bodies(lab.sms) == []

    with open_uow(lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_subject SET subject_id = :s WHERE id = :i"),
            {"s": item, "i": record},
        )
    if state is empty_table:
        done = CliRunner().invoke(
            app, ["projections", "rebuild", "--only", "core_subject"], env=env
        )
        assert done.exit_code == 0, done.output
    sent = send()
    assert sent.exit_code == 0, sent.output
    assert len(rw.bodies(lab.sms)) == 1
