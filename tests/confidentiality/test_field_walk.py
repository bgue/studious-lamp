"""P2-FIELD walk rows (README, "Confidentiality design"): written with each piece, run in the
pre-live checklist (owner, 2026-12-19), not in a piece gate.

``::report`` (S2b): the reads of bindings, for five kinds of reader. Two worlds are built the same
way except that world A holds a binding of ``rgarcia`` and world B holds none. For every reader who
is neither the owner nor an admin, ``own_bindings`` answers an empty list and ``all_bindings``
refuses with one text, equal in A and in B, so the binding is not told by a difference; the owner
sees the binding with a masked tail and never the address; the admin sees it in A only.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.password import prepare_password
from tl_mod_channel import views
from tl_mod_channel.commands import ConfirmBinding, StartBinding
from tl_mod_channel.handlers.common import use_services
from tl_mod_channel.handlers.confirm import handle_confirm_binding
from tl_mod_channel.handlers.start import handle_start_binding
from tl_testkit.channels.fake_sms import FakeSms

PASSWORD = "correct horse battery"
NUMBER = "+14165550101"
#: anonymous (no account), internal, internal holding more words, a controller, an agent.
READERS = ("user:ghost", "user:uma", "user:vera", "user:dora", "agent:scout")
PEOPLE = {
    "ada": ("person", ("admin",)),
    "rgarcia": ("person", ("user",)),
    "uma": ("person", ("user",)),
    "vera": ("person", ("user",)),
    "dora": ("person", ("user", "document_controller")),
    "scout": ("agent", ("user",)),
}


def build(db: DbTarget, bound: bool) -> None:
    create_schema(db)
    for name, (kind, roles) in PEOPLE.items():
        with open_uow(db) as uow:
            accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind=kind,  # type: ignore[arg-type]
                roles=list(roles),
                password=None if kind == "agent" else prepare_password(PASSWORD, username=name),
                by="svc:test",
            )
    if not bound:
        return
    sms = FakeSms()
    with use_services(adapters=lambda: {"fake-sms": sms}):
        start = StartBinding(
            actor="user:rgarcia",
            source="test",
            scope="company",
            address_kind="phone_e164",
            address=NUMBER,
            adapter_instance="fake-sms",
        )
        with open_uow(db) as uow:
            handle_start_binding(uow, start)
        code = sms.outbox[-1].message.body.split("code is ")[1][:6]
        confirm = ConfirmBinding(actor="user:rgarcia", source="test", scope="company", code=code)
        with open_uow(db) as uow:
            handle_confirm_binding(uow, confirm)


@pytest.fixture
def worlds(new_db: Callable[[], DbTarget]) -> Iterator[dict[str, DbTarget]]:
    made = {"bound": new_db(), "empty": new_db()}
    build(made["bound"], True)
    build(made["empty"], False)
    yield made


def observe(db: DbTarget, reader: str) -> tuple[list[Any], str]:
    with open_uow(db, readonly=True) as uow:
        own = views.own_bindings(uow.conn(), reader)
        try:
            views.all_bindings(uow.conn(), reader)
        except ForbiddenError as refused:
            return own, str(refused)
    raise AssertionError("a reader who is not an admin read every binding")


@pytest.mark.parametrize("reader", READERS)
def test_report_a_reader_who_is_not_the_owner_cannot_tell_a_binding_from_none(
    worlds: dict[str, DbTarget], reader: str
) -> None:
    assert observe(worlds["bound"], reader) == observe(worlds["empty"], reader)
    assert observe(worlds["bound"], reader)[0] == []


def test_report_the_owner_and_the_admin_see_it_and_never_the_address(
    worlds: dict[str, DbTarget],
) -> None:
    with open_uow(worlds["bound"], readonly=True) as uow:
        (mine,) = views.own_bindings(uow.conn(), "user:rgarcia")
        (seen,) = views.all_bindings(uow.conn(), "user:ada")
    assert mine == seen and mine.masked_tail == "…01" and NUMBER not in repr(mine)
    with open_uow(worlds["empty"], readonly=True) as uow:
        assert views.all_bindings(uow.conn(), "user:ada") == []


# --- S3 (notifier): ``::notice``, ``::feed``, ``::events``. Written, not run in a gate. -----------


def _lab_world() -> Any:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages" / "tl-core" / "tests"))
    import test_channels_notify_world as w  # pyright: ignore[reportMissingImports]

    return w


def test_notice_a_record_a_person_may_not_read_is_never_sent_and_leaves_no_row(
    new_db: Callable[[], DbTarget],
) -> None:
    """``::notice``: a notice about a hidden record for a bound assignee sends nothing; the world
    with the hidden record and the world without it look the same to the fakes and the table."""
    w = _lab_world()
    seen: list[tuple[int, int]] = []
    for hidden in (True, False):
        lab = _make_lab(w, new_db)
        lab.bind("rgarcia", lab.sms)
        secret = lab.world.hidden_record() if hidden else None
        lab.world.call(
            "dora", "RaisePunchItem", subject="S", assignee="user:rgarcia", from_record_id=secret
        )
        lab.run()
        seen.append((len(lab.sms.outbox), len(lab.notices())))
    assert seen == [(0, 0), (1, 1)]  # hidden: nothing at all; visible: the one notice


@pytest.mark.parametrize("reader", READERS)
def test_feed_a_reader_sees_no_notifier_line_about_a_record_hidden_from_them(
    new_db: Callable[[], DbTarget], reader: str
) -> None:
    """``::feed``: the line a notice leaves is hidden with its record, for five kinds of reader."""
    from tl_core import confidentiality as cf
    from tl_core.services.feed_queries import list_feed

    w = _lab_world()
    lab = _make_lab(w, new_db)
    secret = lab.world.hidden_record()
    lab.world.call(
        "dora", "RaisePunchItem", subject="S", assignee="user:dora", from_record_id=secret
    )
    lab.run()  # dora may read it and is unbound: the feed line is the only trace
    assert lab.feed() != []
    with open_uow(lab.db, readonly=True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), reader)):
            page = list_feed(uow, "project:P123")
    is_controller = reader == "user:dora"
    assert is_controller or all(i.actor != "svc:channel-notifier" for i in page.items)


def test_events_no_channel_payload_holds_the_id_of_a_record(new_db: Callable[[], DbTarget]) -> None:
    """``::events``: a ULID scan of every channel payload finds no record id."""
    w = _lab_world()
    lab = _make_lab(w, new_db)
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia")
    lab.run()
    ids = {
        str(r.id)
        for r in lab.rows("SELECT id FROM cur_core_record WHERE type <> 'channel.Binding'")
    }
    assert item in ids
    for row in lab.rows(
        "SELECT payload FROM events "
        "WHERE event_type LIKE 'Channel.%' OR event_type LIKE 'Binding.%'"
    ):
        assert not any(i in str(row.payload) for i in ids)


def _make_lab(w: Any, new_db: Callable[[], DbTarget]) -> Any:
    from tl_core.settings import resolver  # noqa: F401
    from tl_testkit.channels.fake_chat import FakeChat
    from tl_testkit.quality.punch_world import World

    clock = w.Clock()
    target = new_db()
    create_schema(target)
    world = World(target)
    world.people()
    world.person("rgarcia", ("user",))
    lab = w.Lab(target, world, clock, FakeSms(clock=clock), FakeChat(clock=clock))
    lab.base = ""  # api.public_base_url is a platform default only: no link in these lines
    return lab


# --- S4 (inbound): ``::inbound``, ``::thread``. Written, not run in a gate. -----------------------

#: (who, address): a sender who may not read the restricted item, another, and a controller who may.
SENDERS = (("rgarcia", "+1 416 555 0101"), ("uma", "+1 416 555 0102"), ("vera", "+1 416 555 0103"))


def _inbound_world(new_db: Callable[[], DbTarget]) -> tuple[Any, Any, str, str]:
    _lab_world()
    import test_channels_inbound_world as iw  # pyright: ignore[reportMissingImports]

    lab = _make_lab(_lab_world(), new_db)
    box = iw.Inbox(lab)
    box.enable_threads("correspondence.Correspondence", "quality.PunchItem")
    secret = lab.world.hidden_record()
    key = str(lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=secret)[0].key)
    return box, lab, secret, key


@pytest.mark.parametrize("who,address", SENDERS)
def test_inbound_a_key_the_sender_cannot_read_answers_as_a_key_that_does_not_exist(
    new_db: Callable[[], DbTarget], who: str, address: str
) -> None:
    """``::inbound``: for each reader without the right, a hidden key, a missing key and an unknown
    number get the same line, the same length and the same counts; a reader with the right (the
    controller) is the positive control and posts."""
    box, lab, _, hidden_key = _inbound_world(new_db)
    lab.bind(who, lab.sms, address)
    lab.bind("dora", lab.sms, "+1 416 555 0104")
    views: list[Any] = []
    for sender, typed in (
        (address, f"{hidden_key} hi"),
        (address, "ZZ-999 hi"),
        ("+14165550188", f"{hidden_key} hi"),
    ):
        lab.sms.outbox.clear()
        before = (box.count("events"), len(box.posts()))
        box.sms(typed, sender=sender.replace(" ", ""))
        lines = [m.message.body for m in lab.sms.outbox]
        views.append((lines, [len(x) for x in lines], len(box.posts()) - before[1]))
    assert views[0] == views[1] == views[2] and views[0][2] == 0
    lab.sms.outbox.clear()
    from tl_core.channels.inbound import Received

    assert box.sms(f"{hidden_key} a controller reads it", sender="+14165550104") is Received.POSTED


@pytest.mark.parametrize("who,address", SENDERS)
def test_thread_a_post_is_made_only_for_a_record_the_bound_account_may_read(
    new_db: Callable[[], DbTarget], who: str, address: str
) -> None:
    """``::thread``: the thread of a hidden record gains no message from a sender who cannot read
    it, and the focus left by an earlier notice does not widen that."""
    box, lab, secret, _ = _inbound_world(new_db)
    lab.bind(who, lab.sms, address)
    with open_uow(lab.db) as uow:
        from sqlalchemy import text

        uow.conn().execute(
            text("INSERT INTO ch_session (binding_id, record_id, expires_at) VALUES (:b, :r, :e)"),
            {
                "b": str(lab.rows("SELECT id FROM cur_channel_binding")[0].id),
                "r": secret,
                "e": "2999-01-01T00:00:00Z",
            },
        )
    from tl_core.channels.inbound import Received

    assert box.sms("done, painted", sender=address.replace(" ", "")) is Received.REFUSED
    assert box.posts() == [] and box.count("cur_thread_message") == 0


# --- S6b (HALT plan): ``::halt``. Written, not run in a gate. -------------------------------------

#: anonymous (no account, so the lowest viewer), internal, internal holding the read word only, and
#: a controller cleared for restricted records (the positive control).
HALT_READERS = (
    ("ghost", "+1 416 555 0171"),
    ("uma", "+1 416 555 0172"),
    ("vera", "+1 416 555 0173"),
    ("dora", "+1 416 555 0174"),
)


@pytest.mark.parametrize("who,address", HALT_READERS)
def test_halt_a_permit_the_sender_cannot_read_is_omitted_like_a_missing_key(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch, who: str, address: str
) -> None:
    """``::halt``: for each reader without the right, ``HALT`` of a hidden permit's key and of its
    area gives the same line, length and counts as ``HALT`` of a key that does not exist, plans
    nothing, and tells no party; the cleared controller is the positive control and gets a plan."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages" / "tl-core" / "tests"))
    import test_channels_stopwork_world as sw  # pyright: ignore[reportMissingImports]
    from tl_testkit.channels.fake_chat import FakeChat

    clock = sw.Clock()
    target = new_db()
    create_schema(target)
    box = sw.build_field(
        target, clock, FakeSms(clock=clock), FakeChat(clock=clock), monkeypatch, bind=False
    )
    lab = box.lab
    for name, number in (("pam", "+1 416 555 0102"), ("sue", "+1 416 555 0103")):
        lab.bind(name, lab.sms, number)  # parties, so that a notice would show
    hidden_key = box.key(box.hidden_permit())
    if who != "ghost":
        lab.bind(who, lab.sms, address)
    lab.sms.outbox.clear()
    sender = address.replace(" ", "")
    seen: list[Any] = []
    for typed in (hidden_key, "secret area", "P123-PTW-9999"):
        lab.sms.outbox.clear()
        before = (box.count("events"), box.count("ch_notice"), box.count("ch_session"))
        box.text(f"HALT {typed}", sender=sender)
        after = (box.count("events"), box.count("ch_notice"), box.count("ch_session"))
        lines = [m.message.body for m in lab.sms.outbox]
        counts = [a - b for a, b in zip(after, before, strict=True)]
        seen.append((lines, [len(x) for x in lines], counts))
    if who == "dora":  # the positive control: she reads it, so it is planned and the parties told
        assert seen[0] != seen[2] and seen[1] != seen[2]
    else:
        assert seen[0] == seen[1] == seen[2]
        assert box.safety() == [] and lab.feed() == []


@pytest.mark.parametrize("who,address", (("vera", "+1 416 555 0173"), ("uma", "+1 416 555 0172")))
def test_halt_a_sender_who_may_read_but_not_suspend_gets_the_answer_of_a_missing_key(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch, who: str, address: str
) -> None:
    """``::halt``: a viewer (holds ``permits.view``, not ``permits.suspend``) who names a readable
    permit by key or area gets the line, length and counts of a missing key, and no ``ch_session``
    row, no safety notice and no feed line; the ordinary person (uma) is the positive control."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages" / "tl-core" / "tests"))
    import test_channels_stopwork_world as sw  # pyright: ignore[reportMissingImports]
    from tl_testkit.channels.fake_chat import FakeChat

    clock = sw.Clock()
    target = new_db()
    create_schema(target)
    box = sw.build_field(
        target, clock, FakeSms(clock=clock), FakeChat(clock=clock), monkeypatch, bind=False
    )
    lab = box.lab
    for name, number in (("pam", "+1 416 555 0102"), ("sue", "+1 416 555 0103")):
        lab.bind(name, lab.sms, number)  # parties, so that a notice would show
    lab.bind(who, lab.sms, address)
    permit = box.permit(area="open area")
    sender = address.replace(" ", "")
    seen: list[Any] = []
    for typed in (box.key(permit), "open area", "P123-PTW-9999"):
        lab.sms.outbox.clear()
        before = (box.count("events"), box.count("ch_notice"))
        box.text(f"HALT {typed}", sender=sender)
        after = (box.count("events"), box.count("ch_notice"))
        lines = [m.message.body for m in lab.sms.outbox]
        seen.append(
            (lines, [len(x) for x in lines], [a - b for a, b in zip(after, before, strict=True)])
        )
    if who == "uma":
        assert seen[0] != seen[2] and seen[1] != seen[2]
    else:
        assert seen[0] == seen[1] == seen[2]
        assert box.count("ch_session") == 0 and box.safety() == [] and lab.feed() == []


# --- S5 (relay): ``::relay``. Written, not run in a gate. ----------------------------------------


def _relay_world() -> Any:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages" / "tl-core" / "tests"))
    import test_channels_relay_world as w  # pyright: ignore[reportMissingImports]

    return w


@pytest.mark.parametrize("reader", READERS)
def test_relay_a_record_a_reader_may_not_read_answers_as_one_that_does_not_exist(
    new_db: Callable[[], DbTarget], reader: str
) -> None:
    """``::relay``: choosing "send as text" on a hidden record is answered as on a missing one,
    for five kinds of reader (the controller reads the record and is refused for its class);
    nothing is sent and no row is written either way."""
    rw = _relay_world()
    lab = _make_lab(_lab_world(), new_db)
    rw.switch_on(lab)
    lab.bind("rgarcia", lab.sms)
    lab.command("rgarcia", "OptInRelay")
    secret = lab.world.hidden_record()
    message = rw.post(lab, "user:dora", secret, "for the controller")
    lab.sms.outbox.clear()
    answers: list[str] = []
    for record in (secret, "01HZX0000000000000000000RC"):
        try:
            rw.relay_command(lab, reader, record, message, access=False)
        except Exception as exc:
            answers.append(f"{type(exc).__name__}: {str(exc).replace(record, 'R')}")
        else:  # pragma: no cover - a reader that gets through is the failure
            raise AssertionError(f"{reader} relayed a message of a hidden record")
    if reader != "user:dora":
        assert answers[0] == answers[1]
    else:
        assert answers[0].startswith("InvalidStateError")  # readable, but never relayed
    assert lab.sms.outbox == [] and lab.notices() == []


def test_relay_the_senders_count_does_not_change_with_a_reader_who_cannot_read_the_record(
    new_db: Callable[[], DbTarget],
) -> None:
    """``::relay``: one hidden opted-in reader and none leave the sender the same count and line."""
    from tl_core.threads.visibility import install_read_filter

    rw = _relay_world()
    seen: list[tuple[Any, ...]] = []
    for hidden in (True, False):
        lab = _make_lab(_lab_world(), new_db)
        rw.switch_on(lab)
        for name in ("lchen", "pnair"):
            lab.world.person(name, ("user",))
        lab.bind("lchen", lab.sms, rw.address_of(lab.sms, 1))
        lab.command("lchen", "OptInRelay")
        if hidden:
            lab.bind("pnair", lab.sms, rw.address_of(lab.sms, 2))
            lab.command("pnair", "OptInRelay")
        record = lab.punch(None)
        message = rw.post(lab, "user:rgarcia", record, "hello")
        if hidden:
            install_read_filter(lambda uow, rid, actor: actor != "user:pnair")
        try:
            result = rw.relay_command(lab, "user:rgarcia", record, message)
        finally:
            install_read_filter(None)
        seen.append((result.by_route, result.not_sent, result.events, len(lab.sms.outbox)))
    assert seen[0] == seen[1] == ({"sms": 1}, {}, [], 1)
