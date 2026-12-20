"""The relay controls of the web (P2-FIELD T07b): the relay button of "My text and chat", and the
"Send as text" form on a thread message of the record's Thread tab.

The fake SMS adapter is injected with ``use_services`` (as ``test_web_channels.py`` does), so no
adapter is installed and no network is touched. The thread reads of the tab are faked where the
tab's own rules are under test; the route tests run the real commands on the module's world.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from unittest import mock

import pytest
from tl_core import confidentiality as cf
from tl_core import settings
from tl_core.integration.contract import RecordRef
from tl_core.threads.contract import ThreadMessageView
from tl_core.threads.messages import (
    PostThreadMessage,
    RetractThreadMessage,
    handle_post_thread_message,
    handle_retract_thread_message,
)
from tl_core.threads.queries import ThreadPage
from tl_mod_channel.handlers.common import use_services
from tl_mod_channel.handlers.relay import MSG_NOT_RELAYABLE, MSG_OFF
from tl_testkit.channels.fake_sms import FakeSms
from tl_web.reads import WebReadClient

OWN = "http://127.0.0.1"
LINK = "https://tl.example"
PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
URL = "/web/me/channels"
RELAY_ON = "/web/me/relay/on"
RELAY_OFF = "/web/me/relay/off"
SMS = "+1 416 555 0101"
SMS_OTHER = "+1 212 555 0102"
SMS_THIRD = "+1 647 555 0103"
NEVER = "01J000000000000000000000"
BOUND_ID = re.compile(r'name="binding_id" value="([^"]+)"')
SEND_AS_TEXT = "Send as text"


@pytest.fixture
def sms() -> Iterator[FakeSms]:
    fake = FakeSms()
    with use_services(adapters=lambda: {"fake-sms": fake}):
        yield fake


@pytest.fixture(autouse=True)
def record_link() -> Iterator[None]:
    """``api.public_base_url`` is a platform default only (no layer of a test world can set it), so
    the relay's record link is the one the handler would build from it: the seam is ``link_of``."""

    def link_of(conn: Any, scope: str, key: str) -> str:
        return f"{LINK}/web/p/{PROJECT}/records/{key}"

    with mock.patch("tl_mod_channel.handlers.relay.link_of", link_of):
        yield


def person(world: Any, name: str) -> Any:
    """A client signed in as ``name`` with its csrf token (the web session of that person)."""
    return world.web(name)


def page_post(web: Any, path: str, **fields: str) -> Any:
    return web.client.post(f"{path}", data={"csrf": web.csrf, **fields}, headers={"Origin": OWN})


def start(web: Any, address: str = SMS) -> Any:
    return page_post(web, f"{URL}/start", adapter="fake-sms", address=address)


def code_of(sms: FakeSms) -> str:
    found = re.search(r"[0-9]{6}", sms.outbox[-1].message.body)
    assert found is not None
    return found.group(0)


def bind(world: Any, sms: FakeSms, name: str, address: str = SMS) -> str:
    """Start and confirm a binding of ``name`` on the fake SMS; the binding id."""
    web = person(world, name)
    assert start(web, address).status_code == 303
    assert page_post(web, f"{URL}/confirm", code=code_of(sms)).status_code == 303
    found = BOUND_ID.findall(web.client.get(URL).text)
    assert found, name
    return found[-1]


def switch(world: Any, key: str, value: Any, layer: str = "company") -> None:
    with world.backend(False) as uow:
        settings.set_setting(
            uow, key=key, layer=layer, value=value, actor="user:boss", source="test", reason="t"
        )


def relay_switch_on(world: Any, on: bool = True) -> None:
    switch(world, "threads.enabled", True)
    switch(world, "threads.enabled_types", ["core.Record", "correspondence.TechnicalItem"])
    switch(world, "channel.relay.enabled", on, layer=f"project:{PROJECT}")
    # the default quiet hours (19:00 to 06:00, project time) would hold a relay on a real clock
    switch(world, "channel.quiet_hours", {}, layer=f"project:{PROJECT}")


def post_message(world: Any, who: str, record_id: str, body: str) -> str:
    """A thread message written in the web (no ``via``), by the real command; its id."""
    cmd = PostThreadMessage(
        actor=f"user:{who}", source="web", scope=SCOPE, record_id=record_id, body=body
    )
    with world.backend(False) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), f"user:{who}")):
            return str(handle_post_thread_message(uow, cmd).key)


def retract(world: Any, who: str, record_id: str, message_id: str) -> None:
    cmd = RetractThreadMessage(
        actor=f"user:{who}", source="web", scope=SCOPE, record_id=record_id,
        message_id=message_id, reason="withdrawn",
    )  # fmt: skip
    with world.backend(False) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), f"user:{who}")):
            handle_retract_thread_message(uow, cmd)


def relay_path(record_id: str, message_id: str) -> str:
    return f"/web/p/{PROJECT}/records/{record_id}/thread/{message_id}/relay"


def without_csrf(text: str) -> str:
    """The page with its per-render csrf tokens (43 url-safe characters) taken out."""
    return re.sub(r'"[A-Za-z0-9_-]{43}"', '""', text)


def tab_path(record_id: str, query: str = "?tab=thread") -> str:
    return f"/web/p/{PROJECT}/records/{record_id}{query}"


# --- the relay button of "My text and chat" ------------------------------------------------


def test_an_active_opted_in_binding_offers_turn_on_then_turn_off(
    fresh_world: Any, sms: FakeSms
) -> None:
    bid = bind(fresh_world, sms, "amy", SMS_OTHER)
    amy = person(fresh_world, "amy")
    page = amy.client.get(URL).text
    assert "Notices: on" in page and "State: active" in page
    assert "Turn on relay texts" in page and "Turn off relay texts" not in page
    assert page_post(amy, RELAY_ON, binding_id=bid).status_code == 303
    page = amy.client.get(URL).text
    assert "Turn off relay texts" in page and "Turn on relay texts" not in page
    assert page_post(amy, RELAY_OFF, binding_id=bid).status_code == 303
    assert "Turn on relay texts" in amy.client.get(URL).text


def test_a_pending_notices_only_ended_or_stopped_binding_offers_no_relay_button(
    fresh_world: Any, sms: FakeSms
) -> None:
    amy = person(fresh_world, "amy")
    assert start(amy, SMS_OTHER).status_code == 303
    assert "relay texts" not in amy.client.get(URL).text  # pending
    bid = bind(fresh_world, sms, "bob", SMS)
    bob = person(fresh_world, "bob")
    assert page_post(bob, f"{URL}/notices-only", binding_id=bid).status_code == 303
    assert "State: notices only" in bob.client.get(URL).text
    assert "relay texts" not in bob.client.get(URL).text
    assert page_post(bob, f"{URL}/opt-out", binding_id=bid).status_code == 303
    assert "relay texts" not in bob.client.get(URL).text
    assert page_post(bob, f"{URL}/end", binding_id=bid).status_code == 303
    assert "relay texts" not in bob.client.get(URL).text


def test_a_non_owner_binding_id_answers_like_a_made_up_id_and_changes_nothing(
    fresh_world: Any, sms: FakeSms
) -> None:
    bid = bind(fresh_world, sms, "bob", SMS)
    amy = person(fresh_world, "amy")
    other = page_post(amy, RELAY_ON, binding_id=bid)
    made_up = page_post(amy, RELAY_ON, binding_id=NEVER)
    assert other.status_code == made_up.status_code
    assert other.text == made_up.text
    assert other.status_code == 404  # the page of a missing thing, the same for both
    bob = person(fresh_world, "bob")
    assert "Turn on relay texts" in bob.client.get(URL).text


def test_a_relay_route_without_csrf_or_for_an_agent_is_refused(
    fresh_world: Any, sms: FakeSms
) -> None:
    bid = bind(fresh_world, sms, "amy", SMS_OTHER)
    amy = person(fresh_world, "amy")
    for path in (RELAY_ON, RELAY_OFF):
        out = amy.client.post(path, data={"binding_id": bid}, headers={"Origin": OWN})
        assert out.status_code == 403
    bot = fresh_world.client(fresh_world.agent_token, app=fresh_world.app)
    for path in (RELAY_ON, RELAY_OFF):
        assert bot.post(path, data={"binding_id": bid}, headers={"Origin": OWN}).status_code == 401
    assert "Turn on relay texts" in amy.client.get(URL).text


# --- the Send as text form on the Thread tab ------------------------------------------------

#: (author, kind, body, flags): the viewer is ``bob``; the tab's own rules decide each form.
MESSAGES = [
    ("user:bob", "message", "<i>hi</i> my own line", {}),
    ("user:amy", "message", "A colleague's line", {}),
    ("user:bob", "message", "withdrawn", {"retracted": True}),
    ("user:bob", "message", "came by text", {"via": "sms"}),
    ("user:bob", "system", "A system line", {}),
    ("user:bob", "dispatch", "A dispatch", {}),
    ("user:bob", "reminder", "A reminder", {}),
]


def relay_reads(seen: dict[str, Any]) -> list[tuple[str, str | None]]:
    """The reads of the relay setting (the record frame reads other settings for its labels)."""
    return [call for call in seen["settings"] if call[0] == "channel.relay.enabled"]


def thread_fakes(world: Any, *, relay_on: bool) -> tuple[Any, dict[str, Any]]:
    """Patches for the two reads of the tab: the thread page and the relay setting."""
    rid = world.ids["open_rfi"]
    messages = []
    kinds = []
    for n, (author, kind, body, flags) in enumerate(MESSAGES):
        view = {"retracted": False, "via": None, **flags}
        messages.append(
            ThreadMessageView(
                message_id=f"MSG{n:03d}", record_id=rid, author=author, body=body,
                posted_at=f"2026-11-02T07:{n:02d}:00Z", **view,
            )
        )  # fmt: skip
        kinds.append(kind)
    page = ThreadPage(
        record=RecordRef(id=rid, key=world.numbers["open_rfi"], record_type="rfi"),
        enabled=True, dispatch_enabled=False, messages=messages, kinds=kinds,
        seqs=list(range(len(messages))), next_before=None,
    )  # fmt: skip
    seen: dict[str, Any] = {"settings": []}

    def thread_page(self: Any, record_id: str, **kwargs: Any) -> Any:
        return page

    def get_setting(self: Any, key: str, *, project: str | None = None) -> Any:
        seen["settings"].append((key, project))
        return SimpleNamespace(effective=SimpleNamespace(value=relay_on))

    patches = (
        mock.patch.object(WebReadClient, "thread_page", thread_page),
        mock.patch.object(WebReadClient, "get_setting", get_setting),
    )
    return patches, seen


def _get(world: Any, name: str, path: str) -> str:
    return world.web(name).client.get(path).text


def test_relay_off_shows_no_send_as_text_form(fresh_world: Any) -> None:
    rid = fresh_world.ids["open_rfi"]
    patches, seen = thread_fakes(fresh_world, relay_on=False)
    with patches[0], patches[1]:
        text = _get(fresh_world, "bob", tab_path(rid))
    assert SEND_AS_TEXT not in text
    assert relay_reads(seen) == [("channel.relay.enabled", PROJECT)]


def test_relay_on_offers_a_form_for_the_viewers_own_web_message_only(fresh_world: Any) -> None:
    rid = fresh_world.ids["open_rfi"]
    patches, seen = thread_fakes(fresh_world, relay_on=True)
    with patches[0], patches[1]:
        on = _get(fresh_world, "bob", tab_path(rid))
    assert on.count(f">{SEND_AS_TEXT}</button>") == 1
    assert on.count(f'action="{relay_path(rid, "MSG000")}"') == 1
    for n in range(1, len(MESSAGES)):
        assert relay_path(rid, f"MSG{n:03d}") not in on
    assert "&lt;i&gt;hi&lt;/i&gt; my own line" in on
    assert 'aria-label="Send as text ' in on


def test_the_tab_forms_are_the_only_ones_added_by_relay(fresh_world: Any) -> None:
    rid = fresh_world.ids["open_rfi"]
    patches, _ = thread_fakes(fresh_world, relay_on=False)
    with patches[0], patches[1]:
        off = _get(fresh_world, "bob", tab_path(rid))
    patches, _ = thread_fakes(fresh_world, relay_on=True)
    with patches[0], patches[1]:
        on = _get(fresh_world, "bob", tab_path(rid))
    assert on.count("<form") == off.count("<form") + 1


def test_a_viewer_who_wrote_nothing_reads_no_setting_and_gets_no_form(fresh_world: Any) -> None:
    rid = fresh_world.ids["open_rfi"]
    patches, seen = thread_fakes(fresh_world, relay_on=True)
    with patches[0], patches[1]:
        text = _get(fresh_world, "boss", tab_path(rid))
    assert SEND_AS_TEXT not in text
    assert relay_reads(seen) == []


def test_the_status_line_shows_counts_and_a_bad_count_shows_nothing(fresh_world: Any) -> None:
    rid = fresh_world.ids["open_rfi"]
    patches, _ = thread_fakes(fresh_world, relay_on=True)
    with patches[0], patches[1]:
        good = _get(fresh_world, "bob", tab_path(rid, "?tab=thread&sent=2&notsent=1"))
        bad = _get(fresh_world, "bob", tab_path(rid, "?tab=thread&sent=x&notsent=1"))
        huge = _get(fresh_world, "bob", tab_path(rid, "?tab=thread&sent=99999&notsent=1"))
        not_a_count = _get(fresh_world, "bob", tab_path(rid, "?tab=thread&sent=2&notsent=x"))
    assert "Sent as text to 2 readers. 1 not sent." in good
    assert "Sent as text to" not in bad
    assert "Sent as text to" not in huge
    assert "Sent as text to" not in not_a_count


def test_the_body_excerpt_is_escaped(fresh_world: Any) -> None:
    rid = fresh_world.ids["open_rfi"]
    patches, _ = thread_fakes(fresh_world, relay_on=True)
    with patches[0], patches[1]:
        text = _get(fresh_world, "bob", tab_path(rid))
    assert "<i>hi" not in text


# --- the route that sends as text (real commands on the module's world) ---------------------


def relay_world(world: Any, sms: FakeSms) -> None:
    """Threads on for the record type, relay on for the project, one reader opted in to relay."""
    relay_switch_on(world)
    reader = bind(world, sms, "amy", SMS_OTHER)
    assert page_post(person(world, "amy"), RELAY_ON, binding_id=reader).status_code == 303


def send(world: Any, who: str, record_id: str, message_id: str) -> Any:
    web = person(world, who)
    return web.client.post(
        relay_path(record_id, message_id), data={"csrf": web.csrf}, headers={"Origin": OWN}
    )


def test_the_author_sends_as_text_to_an_opted_in_reader_and_is_answered_with_counts(
    fresh_world: Any, sms: FakeSms
) -> None:
    relay_world(fresh_world, sms)
    rid = fresh_world.ids["open_rfi"]
    mid = post_message(fresh_world, "bob", rid, "Pour is moved to Monday")
    before = len(sms.outbox)
    out = send(fresh_world, "bob", rid, mid)
    assert out.status_code == 303
    assert out.headers["location"].endswith("?tab=thread&sent=1&notsent=0")
    assert len(sms.outbox) == before + 1
    entry = sms.outbox[-1].message
    assert "5550102" in repr(entry.to)  # the reader who opted in
    key = fresh_world.numbers["open_rfi"]
    assert entry.body.startswith(f"{key}: Pour is moved to Monday")
    assert entry.body.endswith(f"{LINK}/web/p/{PROJECT}/records/{key}")
    shown = person(fresh_world, "bob").client.get(out.headers["location"]).text
    assert "Sent as text to 1 readers. 0 not sent." in shown


def test_a_reader_without_the_opt_in_gets_nothing_and_is_not_counted(
    fresh_world: Any, sms: FakeSms
) -> None:
    # The relay path takes only the readers who opted in: a reader who did not is silent (not
    # counted in ``notsent``, see the report); the count is the one reader who was sent to.
    relay_world(fresh_world, sms)
    bind(fresh_world, sms, "boss", SMS_THIRD)  # bound, never opted in to relay
    rid = fresh_world.ids["open_rfi"]
    mid = post_message(fresh_world, "bob", rid, "Gate closes at five")
    before = len(sms.outbox)
    out = send(fresh_world, "bob", rid, mid)
    assert out.status_code == 303
    assert out.headers["location"].endswith("?tab=thread&sent=1&notsent=0")
    assert len(sms.outbox) == before + 1
    assert "5550102" in repr(sms.outbox[-1].message.to)
    assert "5550103" not in repr([entry.message.to for entry in sms.outbox[before:]])


def test_a_message_that_may_not_relay_gets_the_one_fixed_text_and_no_text_is_sent(
    fresh_world: Any, sms: FakeSms
) -> None:
    relay_world(fresh_world, sms)
    rid = fresh_world.ids["open_rfi"]
    mine = post_message(fresh_world, "bob", rid, "Withdrawn soon")
    retracted = post_message(fresh_world, "bob", rid, "Will be withdrawn")
    retract(fresh_world, "bob", rid, retracted)
    theirs = post_message(fresh_world, "amy", rid, "Amy's line")
    before = len(sms.outbox)
    answers = [
        send(fresh_world, "amy", rid, mine),  # not the author's
        send(fresh_world, "bob", rid, retracted),  # retracted
        send(fresh_world, "bob", rid, theirs),  # a colleague's message
    ]
    for out in answers:
        assert MSG_NOT_RELAYABLE in out.text
    assert len(sms.outbox) == before


def test_a_missing_message_sends_nothing_and_is_not_the_fixed_text(
    fresh_world: Any, sms: FakeSms
) -> None:
    # Deviation (see the report): the merged handler lets ``ThreadMessageNotFoundError`` through,
    # so a missing message is the 404 page, not ``MSG_NOT_RELAYABLE``. Asserted as it is.
    relay_world(fresh_world, sms)
    rid = fresh_world.ids["open_rfi"]
    before = len(sms.outbox)
    out = send(fresh_world, "bob", rid, NEVER)
    assert out.status_code == 404
    assert len(sms.outbox) == before


def test_relay_off_answers_the_setting_text(fresh_world: Any, sms: FakeSms) -> None:
    relay_world(fresh_world, sms)
    relay_switch_on(fresh_world, on=False)
    rid = fresh_world.ids["open_rfi"]
    mid = post_message(fresh_world, "bob", rid, "Off when off")
    before = len(sms.outbox)
    out = send(fresh_world, "bob", rid, mid)
    assert MSG_OFF in out.text
    assert len(sms.outbox) == before


def test_the_relay_route_refuses_a_missing_csrf_token_and_an_agent(
    fresh_world: Any, sms: FakeSms
) -> None:
    relay_world(fresh_world, sms)
    rid = fresh_world.ids["open_rfi"]
    mid = post_message(fresh_world, "bob", rid, "Csrf line")
    before = len(sms.outbox)
    bob = person(fresh_world, "bob")
    bare = bob.client.post(relay_path(rid, mid), headers={"Origin": OWN})
    assert bare.status_code == 403
    bot = fresh_world.client(fresh_world.agent_token, app=fresh_world.app)
    agent = bot.post(relay_path(rid, mid), data={"csrf": "x"}, headers={"Origin": OWN})
    assert agent.status_code == 401
    assert len(sms.outbox) == before  # nothing sent by the refused posts


def test_a_record_the_viewer_cannot_read_answers_as_one_that_does_not_exist(
    fresh_world: Any, sms: FakeSms
) -> None:
    # A real message on a record bob cannot read (boss can), so the only difference between the two
    # records is the record itself. Asked with the relay on and then off: MSG_OFF must not leak.
    relay_world(fresh_world, sms)
    hidden = fresh_world.ids["restricted_rfi"]
    real = post_message(fresh_world, "boss", hidden, "Restricted line for the hidden test")
    for relay_on in (True, False):
        relay_switch_on(fresh_world, on=relay_on)
        missing = send(fresh_world, "bob", NEVER, NEVER)
        hidden_answer = send(fresh_world, "bob", hidden, real)
        assert missing.status_code == 404
        assert hidden_answer.status_code == missing.status_code
        assert without_csrf(hidden_answer.text) == without_csrf(missing.text)
        assert MSG_OFF not in hidden_answer.text and MSG_NOT_RELAYABLE not in hidden_answer.text
        assert "Restricted line" not in hidden_answer.text
