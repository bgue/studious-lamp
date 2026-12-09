"""``check_locator``: one https address of at most 2 000 characters, no user part, nothing read."""

from __future__ import annotations

import pytest
from tl_mod_models.errors import MSG_LOCATOR
from tl_mod_models.locator import LocatorError, check_locator

GOOD = "https://files.example.com/plant/unit-1.ifc"
HEAD = "https://example.com/"

ACCEPTED = [
    GOOD,
    "https://files.example.com:8443/a/b.ifc?version=2#part-1",
    "https://[2001:db8::1]/model.ifc",
    "https://example.com/a@b",  # an at-sign in the path is not a user part
    HEAD + "a" * (2000 - len(HEAD)),  # exactly 2 000 characters
]

REFUSED = {
    "http": "http://files.example.com/unit-1.ifc",
    "javascript": "javascript:alert(1)",
    "user and password": "https://user:pw@files.example.com/unit-1.ifc",
    "user only": "https://user@files.example.com/unit-1.ifc",
    "2001 characters": HEAD + "a" * (2001 - len(HEAD)),
    "a space": "https://files.example.com/unit 1.ifc",
    "a newline": "https://files.example.com/unit-1.ifc\n",
    "a tab": "https://files.example.com/\tunit-1.ifc",
    "a control character": "https://files.example.com/\x00unit-1.ifc",
    "a bidi override": "https://files.example.com/‮unit-1.ifc",
    "empty": "",
    "data": "data:text/plain;base64,SGVsbG8=",
    "file": "file:///etc/passwd",
    "no host": "https:///unit-1.ifc",
    "scheme only": "https://",
    "a backslash": "https://files.example.com\\@evil.example/unit-1.ifc",
    "a bad port": "https://files.example.com:99999999/unit-1.ifc",
    "relative": "/unit-1.ifc",
}


@pytest.mark.parametrize("text", ACCEPTED)
def test_an_https_address_is_accepted_unchanged(text: str) -> None:
    assert check_locator(text) == text


@pytest.mark.parametrize("text", REFUSED.values(), ids=REFUSED.keys())
def test_everything_else_is_refused_with_the_one_text(text: str) -> None:
    with pytest.raises(LocatorError) as caught:
        check_locator(text)
    assert str(caught.value) == MSG_LOCATOR
    assert text.strip() not in str(caught.value) or not text.strip()  # no echo of the address


def test_the_refusal_text_is_the_one_the_brief_gives() -> None:
    assert MSG_LOCATOR == (
        "An external location must be an https address of at most 2 000 characters "
        "with no user or password."
    )


def test_a_value_that_is_not_text_is_refused() -> None:
    with pytest.raises(LocatorError):
        check_locator(None)  # type: ignore[arg-type]
