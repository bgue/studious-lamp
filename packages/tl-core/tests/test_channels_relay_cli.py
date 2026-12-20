"""`tl channel relay send` (P2-FIELD S5): the same command through the CLI, a count and no name."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_cli.main import app  # noqa: E402
from tl_mod_channel.handlers.common import use_services  # noqa: E402
from tl_testkit.channels.notify_world import Lab  # noqa: E402
from tl_testkit.channels.relay_world import (  # noqa: E402
    Fake,
    bodies,
    chat,
    clock,
    db,
    fake,
    join,
    lab,
    post,
    settle,
    sms,
)
from typer.testing import CliRunner  # noqa: E402

__all__ = ["chat", "clock", "db", "fake", "lab", "sms"]

ULID = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b")


def tl(lab: Lab, tmp_path: Path, actor: str, *argv: str) -> Any:
    if str(lab.db).startswith("postgres"):  # `--actor` alone is accepted on a ledger file only
        pytest.skip(
            "the CLI acts as --actor on a ledger file only (ADR-0009); a server needs a session"
        )
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "session.json")}
    adapters = {"fake-sms": lab.sms, "fake-chat": lab.chat}
    with use_services(adapters=lambda: adapters, clock=lab.clock):
        return CliRunner().invoke(
            app,
            ["--db", str(lab.db), "channel", "relay", *argv, "--actor", actor],
            env=env,
        )


def key_of(lab: Lab, record: str) -> str:
    return str(lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0].key)


def test_the_cli_sends_a_message_as_text_and_prints_a_count(
    lab: Lab, fake: Fake, tmp_path: Path
) -> None:
    record, message, _ = settle(lab, fake)
    join(lab, "pnair", fake, 2)
    fake.outbox.clear()
    key = key_of(lab, record)
    done = tl(lab, tmp_path, "user:rgarcia", "send", key, message, "--project", "P123")
    assert done.exit_code == 0, done.output
    route = "sms" if fake.name == "fake-sms" else "chat"
    assert done.output.splitlines() == [f"relayed {key}  sent 2", f"  {route} 2"]
    assert len(bodies(fake)) == 2 and not ULID.search(done.output)
    for word in ("lchen", "pnair", "+1", "u-10"):
        assert word not in done.output


def test_the_cli_refuses_with_the_one_text_and_a_hidden_record_is_a_missing_one(
    lab: Lab, fake: Fake, tmp_path: Path
) -> None:
    record, _, _ = settle(lab, fake)
    key = key_of(lab, record)
    theirs = post(lab, "user:pnair", record, "not yours to relay")
    refused = tl(lab, tmp_path, "user:rgarcia", "send", key, theirs, "--project", "P123")
    assert refused.exit_code == 1 and "that message cannot be sent as text" in refused.output
    missing = tl(
        lab, tmp_path, "user:rgarcia", "send", "P123-PUN-9999", theirs, "--project", "P123"
    )
    assert missing.exit_code == 1 and "no record P123-PUN-9999" in missing.output
    assert fake.outbox == []
