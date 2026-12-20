"""``/web/me/channels``: "My text and chat" (P2-FIELD T07a).

The fake SMS adapter is injected with ``use_services`` (the module's own seam), so no adapter is
installed and no network is touched. The code of a binding is read from the fake's outbox.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import use_services
from tl_testkit.channels.fake_sms import FakeSms

URL = "/web/me/channels"
OWN = "http://127.0.0.1"
SMS = "+1 416 555 0101"
SMS_OTHER = "+1 212 555 0102"
BOUND_ID = re.compile(r'name="binding_id" value="([^"]+)"')


@pytest.fixture
def sms() -> Iterator[FakeSms]:
    fake = FakeSms()
    with use_services(adapters=lambda: {"fake-sms": fake}):
        yield fake


def person(world: Any, k: Any, name: str) -> Any:
    _, token = world.sign_in(name)
    client = world.client(token, app=world.app)
    client.csrf = k.expected_csrf(token)  # type: ignore[attr-defined]
    return client


def post(client: Any, path: str, **fields: str) -> Any:
    data = {"csrf": client.csrf, **fields}  # type: ignore[attr-defined]
    return client.post(f"{URL}{path}", data=data, headers={"Origin": OWN})


def start(client: Any, address: str = SMS) -> Any:
    return post(client, "/start", adapter="fake-sms", address=address)


def code_of(sms: FakeSms) -> str:
    found = re.search(r"[0-9]{6}", sms.outbox[-1].message.body)
    assert found is not None
    return found.group(0)


def wrong_code_for(sms: FakeSms) -> str:
    return "000000" if code_of(sms) != "000000" else "111111"


def binding_ids(text: str) -> list[str]:
    return BOUND_ID.findall(text)


def test_a_person_who_is_not_signed_in_is_redirected_to_sign_in(
    fresh_world: Any, sms: FakeSms
) -> None:
    out = fresh_world.client(app=fresh_world.app).get(URL, follow_redirects=False)
    assert out.status_code in (302, 303, 307)
    assert "/web/sign-in" in out.headers["location"]


def test_the_empty_page_lists_no_binding_and_offers_the_form(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    out = bob.get(URL)
    assert out.status_code == 200
    assert "<h1>My text and chat</h1>" in out.text
    assert 'name="adapter"' in out.text and 'value="fake-sms"' in out.text
    assert 'action="/web/me/channels/start"' in out.text
    assert 'section class="tl-binding"' not in out.text


def test_start_sends_one_code_and_shows_a_pending_block_without_the_number(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    assert start(bob).status_code == 303
    assert len(sms.outbox) == 1
    out = bob.get(URL)
    assert "State: waiting for the code" in out.text
    assert 'action="/web/me/channels/confirm"' in out.text and 'name="code"' in out.text
    assert "416 555 0101" not in out.text and "4165550101" not in out.text
    assert "…01" in out.text  # the masked tail only
    assert code_of(sms) not in out.text


def test_confirm_with_the_code_activates_the_binding(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    start(bob)
    out = post(bob, "/confirm", code=code_of(sms))
    assert out.status_code == 303
    page = bob.get(URL).text
    assert "State: active" in page
    assert "Stop notices" in page and "Notices only" in page and "End" in page


def test_three_wrong_codes_void_the_binding_and_each_shows_the_fixed_text(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    start(bob)
    for _ in range(3):
        out = post(bob, "/confirm", code=wrong_code_for(sms))
        assert out.status_code == 422
        assert "! " + texts.MSG_BAD_CODE in out.text
    assert "State: active" not in bob.get(URL).text


def test_stop_notices_start_again_notices_only_and_end_change_the_shown_state(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    start(bob)
    post(bob, "/confirm", code=code_of(sms))
    bid = binding_ids(bob.get(URL).text)[0]

    assert post(bob, "/opt-out", binding_id=bid).status_code == 303
    page = bob.get(URL).text
    assert "Notices: stopped" in page and "Start again" in page
    assert "Stop notices" not in page

    assert post(bob, "/opt-in", binding_id=bid).status_code == 303
    page = bob.get(URL).text
    assert "Notices: on" in page and "Start again" not in page

    assert post(bob, "/notices-only", binding_id=bid).status_code == 303
    assert "State: notices only" in bob.get(URL).text

    assert post(bob, "/end", binding_id=bid).status_code == 303
    page = bob.get(URL).text
    assert "State: ended" in page
    assert "Stop notices" not in page and ">End<" not in page


def test_an_agent_behind_the_cookie_is_refused_with_401(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bot = fresh_world.client(fresh_world.agent_token, app=fresh_world.app)
    assert bot.get(URL).status_code == 401
    out = bot.post(
        f"{URL}/start", data={"adapter": "fake-sms", "address": SMS}, headers={"Origin": OWN}
    )
    assert out.status_code == 401
    assert not sms.outbox


def test_an_account_or_actor_field_in_the_form_changes_nothing(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    amy = person(fresh_world, k, "amy")
    post(bob, "/start", adapter="fake-sms", address=SMS, account="user:amy", actor="user:amy")
    assert len(sms.outbox) == 1
    assert "State: waiting for the code" in bob.get(URL).text
    assert "State" not in amy.get(URL).text


def test_no_response_holds_the_number_the_code_or_another_accounts_binding(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    amy = person(fresh_world, k, "amy")
    start(bob)
    code_bob = code_of(sms)
    post(bob, "/confirm", code=code_bob)
    bob_ids = binding_ids(bob.get(URL).text)
    assert bob_ids, "bob's active binding carries its id in its buttons"
    start(amy, SMS_OTHER)
    code_amy = code_of(sms)
    bodies = [
        amy.get(URL).text,
        post(amy, "/confirm", code=code_amy).text,
        post(amy, "/confirm", code="000000").text,
        bob.get(URL).text,
    ]
    for body in [*bodies, post(bob, "/confirm", code=code_bob).text]:
        for number in (SMS, SMS_OTHER, "4165550101", "2125550102", code_bob, code_amy):
            assert number not in body
    for body in bodies[:3]:
        for bid in bob_ids:
            assert bid not in body


def test_a_second_persons_page_shows_only_their_own_bindings(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    amy = person(fresh_world, k, "amy")
    start(bob)
    assert "State: waiting for the code" in bob.get(URL).text
    assert "State:" not in amy.get(URL).text
    assert "Add a text number or chat user" in amy.get(URL).text


def test_a_missing_csrf_token_is_refused(fresh_world: Any, k: Any, sms: FakeSms) -> None:
    bob = person(fresh_world, k, "bob")
    out = bob.post(
        f"{URL}/start",
        data={"adapter": "fake-sms", "address": SMS},
        headers={"Origin": OWN},
    )
    assert out.status_code == 403
    assert not sms.outbox


def test_a_refusal_shows_the_modules_fixed_text(fresh_world: Any, k: Any, sms: FakeSms) -> None:
    bob = person(fresh_world, k, "bob")
    start(bob)
    out = start(bob, SMS_OTHER)  # a second address while the first is still unproven
    assert texts.MSG_LIVE in out.text


def test_the_page_works_with_no_adapter_installed(fresh_world: Any, k: Any) -> None:
    with use_services(adapters=lambda: {}):
        bob = person(fresh_world, k, "bob")
        out = bob.get(URL)
        assert out.status_code == 200
        assert "No text or chat service is set up." in out.text
        assert 'action="/web/me/channels/start"' not in out.text


def test_an_adapter_that_does_not_load_offers_none_and_the_loader_text_is_not_shown(
    fresh_world: Any, k: Any
) -> None:
    def broken() -> dict[str, Any]:
        raise RuntimeError("channel adapter 'fake-chat' is a test double and the dev flag is off")

    with use_services(adapters=broken):
        bob = person(fresh_world, k, "bob")
        out = bob.get(URL)
        assert out.status_code == 200
        assert "No text or chat service is set up." in out.text
        assert "test double" not in out.text
        assert start(bob, SMS).status_code == 422


def _active_binding(fresh_world: Any, k: Any, sms: FakeSms, name: str, address: str) -> str:
    """Start and confirm one binding of ``name``; return its id, as the page's buttons carry it."""
    client = person(fresh_world, k, name)
    start(client, address)
    post(client, "/confirm", code=code_of(sms))
    ids = binding_ids(client.get(URL).text)
    assert ids
    return ids[0]


def test_a_wrong_code_after_three_wrong_ones_is_refused_the_voided_way(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    bob = person(fresh_world, k, "bob")
    start(bob)
    real = code_of(sms)
    for _ in range(3):
        post(bob, "/confirm", code=wrong_code_for(sms))
    out = post(bob, "/confirm", code=real)  # the right code, after the void
    assert out.status_code == 422
    assert "! " + texts.MSG_BAD_CODE in out.text
    assert "State: active" not in bob.get(URL).text


@pytest.mark.parametrize("path", ["/opt-out", "/opt-in", "/end", "/notices-only"])
def test_a_foreign_binding_id_answers_as_a_made_up_one(
    fresh_world: Any, k: Any, sms: FakeSms, path: str
) -> None:
    amy_id = _active_binding(fresh_world, k, sms, "amy", SMS_OTHER)
    bob = person(fresh_world, k, "bob")
    amy = person(fresh_world, k, "amy")
    before = amy.get(URL).text
    foreign = post(bob, path, binding_id=amy_id)
    made_up = post(bob, path, binding_id="BND-9999-NOT-A-BINDING")
    assert foreign.status_code == made_up.status_code
    assert foreign.text == made_up.text
    assert amy.get(URL).text == before  # amy's state did not move


def test_a_company_admin_holding_channel_end_may_end_another_binding_by_design(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    """Accepted, by design (D12): ending another account's binding needs ``channel.end``, which the
    controller word holds; an admin with that word may end it from this page."""
    amy_id = _active_binding(fresh_world, k, sms, "amy", SMS_OTHER)
    boss = person(fresh_world, k, "boss")
    out = post(boss, "/end", binding_id=amy_id)
    assert out.status_code == 303
    amy = person(fresh_world, k, "amy")
    assert "State: ended" in amy.get(URL).text


@pytest.mark.parametrize(
    "path,fields",
    [
        ("/start", {"adapter": "fake-sms", "address": SMS}),
        ("/confirm", {"code": "123456"}),
        ("/opt-out", {}),
        ("/opt-in", {}),
        ("/end", {"binding_id": "BND-0001"}),
        ("/notices-only", {"binding_id": "BND-0001"}),
    ],
)
def test_every_post_route_refuses_a_missing_csrf_token(
    fresh_world: Any, k: Any, sms: FakeSms, path: str, fields: dict[str, str]
) -> None:
    bob = person(fresh_world, k, "bob")
    out = bob.post(f"{URL}{path}", data=fields, headers={"Origin": OWN})
    assert out.status_code == 403
    assert not sms.outbox


def test_repeated_buttons_carry_the_reference_key_in_their_label_and_no_address(
    fresh_world: Any, k: Any, sms: FakeSms
) -> None:
    _active_binding(fresh_world, k, sms, "amy", SMS_OTHER)
    amy = person(fresh_world, k, "amy")
    page = amy.get(URL).text
    key = re.search(r"Reference: ([^<\s]+)", page)
    assert key is not None and key.group(1)
    assert f'aria-label="End {key.group(1)}"' in page
    assert f'aria-label="Stop notices {key.group(1)}"' in page
    assert "555 0102" not in page
