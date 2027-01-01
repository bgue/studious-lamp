"""Signed out, a link keeps its address through sign-in (P2-WEB A-S2, gate A-G2): the closed list
of return addresses, the ``Location`` of the bounce, the sign-in page, and the one-use fill link."""

from __future__ import annotations

import html
import importlib.util
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import text
from tl_web.app import bounce_location, safe_next

SIGN_IN = "/web/sign-in"
CODE = "ABCDEFGH23456789"
HEX = "0123456789abcdef0123"
LONG = "a" * 64
STAGE = "s" * 32
LISTED = [
    f"/web/q/{CODE}",
    "/web/p/P123/records/P123-RFI-0001",
    f"/web/p/{LONG}/records/{LONG}",
    "/web/p/P123/today",
    "/web/p/P123/my-work",
    "/web/p/P123/assignments/A-1.b_2",
    "/web/p/P123/travelers/T-1",
    "/web/forms/my?project=P123",
    "/web/forms/t/talk?project=P123",
    f"/web/forms/t/talk?project=P123&fill={HEX}",
    "/web/forms/for/IWP-1?project=P123",
    "/web/forms/for/IWP-1?project=P123&stage=pre_pour",
    f"/web/forms/for/{LONG}?project={LONG}&stage={STAGE}",
]
NOT_LISTED = [
    "",
    "//x",
    "https://x",
    "https://x/web/p/P123/today",
    "/web/../x",
    "/web/p/../today",
    "/web/p/P123/records/..",
    "/web/p/./records/K",
    "/api/x",
    "%2f%2fx",
    "/web/p/P123%2ftoday",
    "\\\\x",
    "/web/p/P123/today\n",
    "/web/p/P123/to\nday",
    " /web/p/P123/today",
    "/web/p/P123/today?x=1",
    "/web/p/P123/today#x",
    "/web/p/P123/Today",
    "/web/p/P123/today/",
    "/web/p/P123/records/K?tab=history",
    "/web/p/P123/records/K/x",
    f"/web/p/{LONG}a/today",
    f"/web/p/P123/records/{LONG}a",
    "/web/p/P123/rfis",
    "/web/forms/my",
    "/web/forms/my?project=P123&x=1",
    f"/web/forms/t/talk?project=P123&fill={HEX[:19]}",
    f"/web/forms/t/talk?project=P123&fill={HEX}4",
    f"/web/forms/t/talk?project=P123&fill={HEX.upper()}",
    f"/web/forms/t/talk?project=P123&fill={HEX}&x=1",
    f"/web/forms/t/talk?project=P123&x=1&fill={HEX}",
    f"/web/forms/t/talk?fill={HEX}&project=P123",
    "/web/forms/t/talk?project=P123&subject=K",
    f"/web/forms/for/K?project=P123&stage={STAGE}s",
    "/web/forms/for/K?project=P123&stage=A",
    "/web/forms/for/K?project=P123&stage=",
    "/web/p/P123/records/é",
]
HIDDEN, UNKNOWN = "P123-RFI-0002", "P123-RFI-9999"


def next_of(location: str) -> str | None:
    parts = urlsplit(location)
    assert (parts.scheme, parts.netloc, parts.path) == ("", "", SIGN_IN), location
    found = parse_qs(parts.query, strict_parsing=True) if parts.query else {}
    assert set(found) <= {"next"}, location
    return found["next"][0] if found else None


def bounced(client: Any, address: str) -> str:
    answer = client.get(address)
    assert answer.status_code == 303, address
    location: str = answer.headers["location"]
    return location


@pytest.mark.parametrize("address", LISTED)
def test_a_listed_address_round_trips_sign_in(light_world: Any, k: Any, address: str) -> None:
    client = light_world.client()
    location = bounced(client, address)
    assert next_of(location) == address
    # one query parameter, fully encoded: nothing of the address is read as a part of this one
    assert re.fullmatch(r"/web/sign-in\?next=(?:[A-Za-z0-9._~-]|%[0-9A-F]{2})+", location)
    assert len(location) < 512
    page = client.get(location)
    assert page.headers["referrer-policy"] == "strict-origin"
    echoed = html.escape(address)
    assert f'<input type="hidden" name="next" value="{echoed}">' in page.text
    assert f'<p><a href="{echoed}">Already signed in? Open the page</a></p>' in page.text
    assert page.text.index("</form>") < page.text.index("Already signed in?")
    wrong = client.post(
        SIGN_IN,
        data={"username": "bob", "password": "wrong-password-0000", "next": address},
        headers={"Origin": k.OWN},
    )
    assert wrong.status_code == 401
    assert f'<input type="hidden" name="next" value="{echoed}">' in wrong.text
    done = client.post(
        SIGN_IN,
        data={"username": "bob", "password": k.PASSWORD, "next": address},
        headers={"Origin": k.OWN},
    )
    assert done.status_code == 303 and done.headers["location"] == address


@pytest.mark.parametrize("value", NOT_LISTED)
def test_anything_else_is_neither_echoed_nor_followed(light_world: Any, k: Any, value: str) -> None:
    assert safe_next(value) == ""
    client = light_world.client()
    page = client.get(SIGN_IN, params={"next": value})
    assert page.status_code == 200
    assert 'name="next"' not in page.text and "Already signed in?" not in page.text
    for password, status in (("wrong-password-0000", 401), (k.PASSWORD, 303)):
        answer = client.post(
            SIGN_IN,
            data={"username": "bob", "password": password, "next": value},
            headers={"Origin": k.OWN},
        )
        assert answer.status_code == status
        if status == 303:
            assert answer.headers["location"] == "/web/"
        else:
            assert 'name="next"' not in answer.text and "Already signed in?" not in answer.text


@pytest.mark.parametrize(
    "address",
    [
        "/web/p/P123/rfis",
        "/web/p/P123/records/K?tab=history",
        "/web/p/P123/today%0A",
        "/web/p/P123/records/%C3%A9",
        f"/web/forms/t/talk?project=P123&fill={HEX[:19]}",
        f"/web/forms/t/talk?project=P123&fill={HEX}4",
        f"/web/forms/t/talk?project=P123&fill={HEX}&x=1",
        "/web/forms/my?project=%2f%2fx",
        "/web/forms/my?project=https://x",
    ],
)
def test_the_bounce_of_an_unlisted_address_carries_nothing(light_world: Any, address: str) -> None:
    assert bounced(light_world.client(), address) == SIGN_IN


def test_the_bounce_takes_only_an_ascii_query_and_keeps_the_scan_rule() -> None:
    plain = SIGN_IN.encode()
    assert bounce_location("/web/forms/my", b"project=P\xc3\xa9") == plain
    assert bounce_location("/web/forms/my", b"project=P\xff") == plain
    assert bounce_location("/web/forms/my", b"project=P1") == (
        plain + b"?next=%2Fweb%2Fforms%2Fmy%3Fproject%3DP1"
    )
    # a scan path is upper-cased and its query dropped, as before
    scan = plain + f"?next=%2Fweb%2Fq%2F{CODE}".encode()
    assert bounce_location(f"/web/q/{CODE.lower()}", b"x=1") == scan
    assert bounce_location("/web/q/abcdefgh2345678\u017f", b"") == plain  # upper() gives "S"
    assert bounce_location("/web/p/p123/today", b"") == (
        plain + b"?next=%2Fweb%2Fp%2Fp123%2Ftoday"  # no other path changes its case
    )


def test_only_a_get_is_bounced(light_world: Any) -> None:
    client = light_world.client()
    for answer in (client.head("/web/p/P123/today"), client.post("/web/p/P123/today")):
        assert answer.status_code == 401 and "location" not in answer.headers


@pytest.mark.parametrize("how", ["no cookie", "expired session", "signed-out session"])
def test_every_kind_of_signed_out_keeps_the_address(light_world: Any, k: Any, how: str) -> None:
    token = None
    if how != "no cookie":
        token = light_world.sign_in("bob")[1]
        assert light_world.client(token).get("/web/p/P123/today").status_code != 303
    if how == "expired session":
        with light_world.backend(False) as uow:
            uow.conn().execute(text("UPDATE auth_session SET expires_at = '2000-01-01T00:00:00Z'"))
    if how == "signed-out session":
        out = light_world.client(token).post(
            "/web/sign-out", data={"csrf": k.expected_csrf(token)}, headers={"Origin": k.OWN}
        )
        assert out.headers["location"] == SIGN_IN  # sign-out itself carries no address
    client = light_world.client(token)
    for address in ("/web/p/P123/records/P123-RFI-0001", f"/web/forms/t/t?project=P1&fill={HEX}"):
        assert next_of(bounced(client, address)) == address


def test_a_hidden_key_and_an_unknown_key_differ_only_by_the_echoed_key(world: Any) -> None:
    client = world.client()
    seen = []
    for key in (HIDDEN, UNKNOWN):
        location = bounced(client, f"/web/p/P123/records/{key}")
        page = client.get(location)
        seen.append((location.replace(key, "KEY"), page.status_code, page.text.replace(key, "KEY")))
        assert page.text.count(key) == 2  # the hidden field and the link
    assert seen[0] == seen[1]
    assert "SECRET" not in seen[0][2]


def test_a_signed_out_fill_link_bounces_and_is_not_used(forms_world: Any, k: Any) -> None:
    spec = importlib.util.spec_from_file_location(
        "tl_web_tests_forms_link", Path(__file__).with_name("test_web_forms_link.py")
    )
    assert spec is not None and spec.loader is not None
    links = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(links)
    made = links.Link(forms_world)
    token = made.issue(made.fill())
    address = f"/web/forms/t/{made.template}?project=P123&fill={token}"
    client = forms_world.world.client()
    assert next_of(bounced(client, address)) == address
    client.get(bounced(client, address))  # the sign-in page does not use it either
    signed = client.post(
        SIGN_IN,
        data={"username": "bob", "password": k.PASSWORD, "next": address},
        headers={"Origin": k.OWN},
    )
    assert signed.headers["location"] == address
    cookie = signed.headers["set-cookie"].split(";")[0]
    first = client.get(address, headers={"Cookie": cookie})
    assert first.status_code == 200 and links.MARKER in first.text
    assert client.get(address, headers={"Cookie": cookie}).status_code == 404  # now used
