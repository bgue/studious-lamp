"""``/pane`` as five readers: user, controller, admin, the person named on privileged items and
the agent (P2-VP2-S2). The answer depends on settings only: every signed-in person gets the same
bytes, with the pane on and with it off; the agent token is the existing 401."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

# pytest runs in importlib mode: a test module cannot import a sibling, so load the helpers by path
_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_helpers)
FRAME, PROJECT, configure = _helpers.FRAME, _helpers.PROJECT, _helpers.configure

PERSONS = ("bob", "ctl", "boss", "amy")  # a user, a document controller, an admin, a named person


def answers(world: Any, app: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in PERSONS:
        _, token = world.sign_in(name)
        out[name] = world.client(token, app=app).get(f"/web/p/{PROJECT}/pane")
    return out


def test_every_signed_in_person_gets_the_same_frame(world: Any) -> None:
    got = answers(world, configure(world))
    assert {r.status_code for r in got.values()} == {200}
    assert {r.text for r in got.values()} == {FRAME}
    assert len({tuple(sorted(r.headers.items())) for r in got.values()}) == 1


def test_every_signed_in_person_gets_the_same_empty_answer_when_it_is_off(world: Any) -> None:
    got = answers(world, configure(world, enabled=False))
    assert {r.status_code for r in got.values()} == {200}
    assert {r.content for r in got.values()} == {b""}
    assert len({tuple(sorted(r.headers.items())) for r in got.values()}) == 1


@pytest.mark.parametrize("on", [True, False])
def test_the_agent_is_the_existing_401_with_no_frame_and_no_difference(
    world: Any, on: bool
) -> None:
    app = configure(world, enabled=on)
    bot = world.client(world.agent_token, app=app).get(f"/web/p/{PROJECT}/pane")
    assert bot.status_code == 401
    assert "iframe" not in bot.text and "viewer.example" not in bot.text


def test_the_answer_names_no_record_and_no_hidden_text(world: Any, k: Any) -> None:
    got = answers(world, configure(world))
    text = next(iter(got.values())).text
    for marker in (world.numbers.get("secret_rfi", "P123-RFI-0002"), "RESTSECRET", "Plant"):
        assert marker not in text
    assert set(k.MAY_READ) == {"bob", "ctl", "boss", "amy", "bot"}  # the five readers


def test_the_route_is_get_only(world: Any, k: Any) -> None:
    app = configure(world)
    verbs = {m for m, p in k.web_routes(app) if p == "/web/p/{project}/pane"}
    assert "GET" in verbs and verbs <= {"GET", "HEAD"}
