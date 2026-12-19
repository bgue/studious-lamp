"""A notice is made once, a fault stays with its notice, and the stops are read again (S3 review).

Covers the once-only send (F1: the id from the event and the binding, the record before the send),
the guard on each notice (F3), the release path (F4), consent read again on every try (F5), the
meter keyed by project id (F6), the purge under the kill switch (F7) and the copies pinned (F11).
"""

from __future__ import annotations

import logging
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from test_channels_notify_world import Lab, at, chat, clock, db, key_of, lab, sms  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.notify import feed, send  # noqa: E402
from tl_core.channels.notify.meter import used  # noqa: E402
from tl_core.channels.notify.send import DEFAULT_ZONE, notice_id_for  # noqa: E402
from tl_core.channels.notify.templates import TemplateError  # noqa: E402
from tl_core.channels.service import held_notices, release  # noqa: E402
from tl_core.channels.types import Blocked  # noqa: E402
from ulid import ULID  # noqa: E402

__all__ = ["chat", "clock", "db", "lab", "sms"]


def states(lab: Lab) -> list[str]:
    return sorted(str(n.state) for n in lab.notices())


def events(lab: Lab, event_type: str) -> list[Any]:
    return lab.rows("SELECT payload FROM events WHERE event_type = :t", t=event_type)


def rewind(lab: Lab) -> None:
    """Put the cursor back to the start: every event is read again (a replay)."""
    with open_uow(lab.db) as uow:
        uow.conn().execute(text("UPDATE ch_cursor SET seq = 0"))


def meter_units(lab: Lab) -> int:
    return int(lab.rows("SELECT COALESCE(SUM(units), 0) AS u FROM ch_meter")[0].u)


def hold_one(lab: Lab, who: str = "rgarcia", adapter: Any = None) -> str:
    """Bind ``who``, raise a punch item at 22:00 (quiet hours): a held notice. The record id."""
    lab.bind(who, adapter or lab.sms)
    lab.clock.set(at(22))
    item = lab.punch(f"user:{who}")
    lab.run()
    assert states(lab) == ["held"]
    lab.clock.set(at(6, 0, day=4))
    return item


# --- F1: once ---------------------------------------------------------------------------------


def test_the_notice_id_is_a_ulid_made_from_the_event_and_the_binding(lab: Lab) -> None:
    binding = lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.run()
    (event,) = lab.rows("SELECT event_id FROM events WHERE event_type = 'PunchItem.Raised'")
    (notice,) = lab.notices()
    assert notice.notice_id == notice_id_for(event.event_id, binding)
    assert str(ULID.from_str(notice.notice_id)) == notice.notice_id
    assert notice_id_for("e1", "b1") == notice_id_for("e1", "b1") != notice_id_for("e1", "b2")


def test_an_event_read_again_finds_its_notice_and_sends_nothing(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.run()
    rewind(lab)
    stats = lab.run()
    assert stats.read >= 1 and len(lab.sms.outbox) == 1 and states(lab) == ["sent"]
    assert meter_units(lab) == 1 and len(lab.feed()) == 1  # no second line either


def test_a_fault_after_the_send_is_counted_and_never_sent_again(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia")

    def broken(*_: Any, **__: Any) -> Any:
        raise RuntimeError("after the send")

    with monkeypatch.context() as patched:
        patched.setattr(send, "settle", broken)
        lab.run()
    assert len(lab.sms.outbox) == 1  # it went out
    assert states(lab) == ["failed"] and meter_units(lab) == 1  # recorded and counted: not lost
    assert lab.feed() == [
        f"Blocking notice about punch item #{key_of(lab, item)} for user:rgarcia "
        "was not sent: the outcome is not known, so it is not sent again."
    ]
    rewind(lab)
    lab.run()
    lab.run()
    assert len(lab.sms.outbox) == 1 and meter_units(lab) == 1


def test_a_run_that_stopped_after_the_send_leaves_a_row_the_next_run_closes(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")

    def gone(*_: Any, **__: Any) -> Any:
        raise RuntimeError("the process stopped")

    with monkeypatch.context() as patched:
        patched.setattr(send, "settle", gone)
        patched.setattr(
            send, "_close", lambda *a, **k: send.Route("x", "feed_only")
        )  # nor could it write the failure
        lab.run()
    assert states(lab) == ["queued"] and len(lab.sms.outbox) == 1 and meter_units(lab) == 1
    stats = lab.run()  # the next run
    assert states(lab) == ["failed"] and stats.failed == 1
    assert "not known" in lab.feed()[-1]
    rewind(lab)
    lab.run()
    assert len(lab.sms.outbox) == 1 and meter_units(lab) == 1


def test_a_fault_before_the_send_takes_the_count_back(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")

    def broken(*_: Any, **__: Any) -> Any:
        raise RuntimeError("the check")

    with monkeypatch.context() as patched:
        patched.setattr(send, "stop_reason", broken)
        lab.run()
    assert lab.sms.outbox == [] and states(lab) == ["failed"] and meter_units(lab) == 0
    assert "a fault stopped it" in lab.feed()[-1]


def test_a_held_notice_that_was_sent_is_not_sent_by_a_stale_release(lab: Lab) -> None:
    hold_one(lab)
    with open_uow(lab.db, readonly=True) as uow:
        (stale,) = held_notices(uow.conn(), 10)
    assert lab.run().released == 1 and len(lab.sms.outbox) == 1
    with open_uow(lab.db) as uow:
        assert release(uow, lab.env(), stale) is None  # claimed once: a second claim finds nothing
    assert len(lab.sms.outbox) == 1 and states(lab) == ["sent"] and meter_units(lab) == 1


# --- F3: a fault stays with its notice ---------------------------------------------------------


def test_a_template_fault_fails_that_notice_and_not_the_line(
    lab: Lab, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.bind("pnair", lab.chat)
    lab.punch("user:rgarcia")
    lab.punch("user:pnair")
    real = send.render
    seen: list[int] = []

    def sometimes(*a: Any, **k: Any) -> str:
        seen.append(1)
        if len(seen) == 1:
            raise TemplateError("broken")
        return real(*a, **k)

    with monkeypatch.context() as patched, caplog.at_level(logging.WARNING):
        patched.setattr(send, "render", sometimes)
        stats = lab.run()
    assert states(lab) == ["failed", "sent"] and stats.raised == 2
    assert sum("a fault stopped it" in line for line in lab.feed()) == 1
    assert "broken" not in caplog.text  # the type only
    assert lab.run().raised == 0 and len(lab.chat.outbox) + len(lab.sms.outbox) == 1  # not wedged


def test_a_fault_on_the_release_path_fails_that_held_notice_and_the_rest_go(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.bind("pnair", lab.chat)
    lab.clock.set(at(22))
    lab.punch("user:rgarcia")
    lab.punch("user:pnair")
    lab.run()
    assert states(lab) == ["held", "held"]
    lab.clock.set(at(6, 0, day=4))
    real = send.render
    seen: list[int] = []

    def sometimes(*a: Any, **k: Any) -> str:
        seen.append(1)
        if len(seen) == 1:
            raise TemplateError("broken")
        return real(*a, **k)

    with monkeypatch.context() as patched:
        patched.setattr(send, "render", sometimes)
        lab.run()
    assert states(lab) == ["failed", "sent"]
    assert sum("a fault stopped it" in line for line in lab.feed()) == 1
    lab.run()
    assert states(lab) == ["failed", "sent"]  # the failed one is not tried again


def test_a_fault_before_the_judgement_of_a_held_notice_fails_it_too(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    hold_one(lab)

    def broken(*_: Any, **__: Any) -> Any:
        raise RuntimeError("the binding read")

    with monkeypatch.context() as patched:
        patched.setattr(send, "binding", broken)
        lab.run()
    assert states(lab) == ["failed"] and lab.sms.outbox == []
    assert "a fault stopped it" in lab.feed()[-1]


def test_an_event_that_cannot_be_handled_says_so_in_the_feed_and_the_line_goes_on(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia")
    from tl_core.channels.notify import worker

    def broken(*_: Any, **__: Any) -> Any:
        raise RuntimeError("the accounts")

    with monkeypatch.context() as patched:
        patched.setattr(worker, "account_refs", broken)
        stats = lab.run()
    assert stats.failed == 1 and lab.sms.outbox == []
    assert lab.feed() == [
        f"Blocking notice about punch item #{key_of(lab, item)} was not sent: a fault stopped it."
    ]
    assert lab.run().raised == 0 and lab.sms.outbox == []  # the cursor moved on


# --- F4: the release path reads the stops again -----------------------------------------------


def test_a_notice_held_for_someone_who_then_opted_out_is_not_sent(lab: Lab) -> None:
    hold_one(lab)
    lab.command("rgarcia", "OptOut")
    lab.run()
    assert lab.sms.outbox == [] and states(lab) == ["feed_only"]
    assert lab.feed()[-1].endswith("was not sent: opted out.")


def test_a_notice_held_for_someone_who_then_unbound_is_not_sent(lab: Lab) -> None:
    hold_one(lab)
    (binding,) = lab.rows("SELECT id FROM cur_channel_binding")
    lab.command("rgarcia", "EndBinding", binding_id=binding.id)
    lab.sms.outbox.clear()  # the module told the address its binding changed; not a notice
    lab.run()
    assert lab.sms.outbox == [] and states(lab) == ["feed_only"]
    assert "was not sent" in lab.feed()[-1]


def test_a_notice_held_for_a_record_the_person_can_no_longer_read_is_not_sent_or_told(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    hold_one(lab)
    lines = len(lab.feed())
    with monkeypatch.context() as patched:
        patched.setattr(send, "is_hidden", lambda *a, **k: True)
        lab.run()
    assert lab.sms.outbox == [] and states(lab) == ["feed_only"] and len(lab.feed()) == lines


def test_the_kill_switch_while_a_notice_is_held_keeps_it_held_until_it_is_off(lab: Lab) -> None:
    hold_one(lab)
    lab.set("channel.kill_switch", True)
    assert lab.run().released == 0
    assert lab.sms.outbox == [] and states(lab) == ["held"]
    lab.set("channel.kill_switch", False)
    assert lab.run().released == 1 and len(lab.sms.outbox) == 1 and states(lab) == ["sent"]


# --- F5: consent is read on every try ----------------------------------------------------------


def test_consent_is_read_again_after_a_wait_and_the_wait_holds_no_transaction(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.sms.fail_next("provider_down")

    def sleep(seconds: float) -> None:
        lab.waits.append(seconds)
        lab.command("rgarcia", "OptOut")  # a write while the worker waits: it holds no lock

    worker = lab.worker()
    worker._env = replace(worker._env, sleep=sleep)  # pyright: ignore[reportPrivateUsage]
    worker.run_once()
    assert lab.waits == [1.0] and lab.sms.outbox == []
    assert states(lab) == ["feed_only"] and meter_units(lab) == 0
    assert lab.feed()[-1].endswith("was not sent: opted out.")


def test_the_kill_switch_is_read_again_after_a_wait(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.sms.fail_next("provider_down")

    def sleep(seconds: float) -> None:
        lab.set("channel.kill_switch", True)

    worker = lab.worker()
    worker._env = replace(worker._env, sleep=sleep)  # pyright: ignore[reportPrivateUsage]
    worker.run_once()
    assert lab.sms.outbox == [] and "kill switch" in lab.feed()[-1] and meter_units(lab) == 0


# --- F6: the meter is keyed by the project id --------------------------------------------------


def test_the_meter_is_keyed_by_the_project_id_as_the_schema_says(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.run()
    assert [r.project for r in lab.rows("SELECT project FROM ch_meter")] == ["P123"]
    with open_uow(lab.db, readonly=True) as uow:
        found = used(uow.conn(), "P123", "2026-03")
    assert (found.units, found.usd_micro) == (1, 0)
    lab.set("channel.volume.monthly_cap_units", 1)  # the stop reads the same key
    lab.punch("user:rgarcia")
    lab.run()
    assert len(lab.sms.outbox) == 1 and "monthly spend or volume cap" in lab.feed()[-1]


# --- F11: copies pinned ------------------------------------------------------------------------


def test_the_default_zone_is_toronto_until_a_setting_gives_one() -> None:
    assert DEFAULT_ZONE == "America/Toronto"  # a G3 owner question; a change must be seen here


def test_a_block_opts_the_binding_out_with_its_reason_once(lab: Lab) -> None:
    binding = lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.sms.send = _blocked  # type: ignore[method-assign]
    lab.run()
    (event,) = events(lab, "Binding.OptedOut")
    assert '"reason": "blocked"' in str(event.payload).replace('":"', '": "')
    (row,) = lab.rows(
        "SELECT consent, opt_out_reason FROM cur_channel_binding WHERE id = :i", i=binding
    )
    assert (row.consent, row.opt_out_reason) == ("opted_out", "blocked")
    assert states(lab) == ["failed"] and meter_units(lab) == 0


def test_a_block_that_comes_after_the_binding_ended_opts_nothing_out(lab: Lab) -> None:
    binding = lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")

    real = lab.sms.send

    def end_then_block(_: Any) -> Any:
        lab.sms.send = real  # type: ignore[method-assign]  # the farewell of the end goes by it
        lab.command("rgarcia", "EndBinding", binding_id=binding)
        raise Blocked

    lab.sms.send = end_then_block  # type: ignore[method-assign]
    lab.run()
    assert events(lab, "Binding.OptedOut") == []  # an ended binding is not changed
    assert states(lab) == ["failed"]


def _blocked(_: Any) -> Any:
    raise Blocked


# --- F9: a line about a record is posted only when its tag resolved ---------------------------


def test_a_line_whose_record_tag_did_not_resolve_has_no_key_in_it(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia")
    lab.set("channel.volume.monthly_cap_units", 1)  # the alert at 80 percent: a line for admins
    with monkeypatch.context() as patched:
        patched.setattr(feed, "parse_post", lambda *a, **k: [])
        lab.run()
    lines = lab.feed()
    assert lines and key_of(lab, item) not in " ".join(lines)
    assert feed.WITHHELD in lines
    assert all(
        line in (feed.WITHHELD, feed.ALERT + feed.WITHHELD) or " #" not in line for line in lines
    )


def test_on_release_an_opt_out_is_judged_before_the_caps(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    lab.clock.set(at(22))
    lab.punch("user:rgarcia")
    lab.punch("user:rgarcia")
    lab.run()
    assert states(lab) == ["held", "held"]
    lab.command("rgarcia", "OptOut")
    lab.set("channel.notices.per_person_per_day", 1)  # each held notice now sees the other: over
    lab.clock.set(at(6, 0, day=4))
    lab.run()
    assert lab.sms.outbox == [] and states(lab) == ["feed_only", "feed_only"]
    assert all(line.endswith("was not sent: opted out.") for line in lab.feed()[-2:])  # stop wins
    assert meter_units(lab) == 0
