"""``POST /web/me/preferences`` as five readers and a foreign origin (P2-VP2-S3).

user (``bob``), controller (``ctl``), admin (``boss``), the person named on privileged items
(``amy``, the system reader of the walks) and the agent (``bot``). Each person writes only their own
layer; the answer is the same bytes for all of them and names nothing; the agent is the 401."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from tl_core.settings import history

_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)

URL = "/web/me/preferences"
KEYS = ("ui.web.viewer_pane", "ui.web.viewer_navigation")
OWN = "http://127.0.0.1"
PERSONS = ("bob", "ctl", "boss", "amy")


def configure(world: Any) -> Any:
    app = _h.configure(world)
    with world.backend(True) as uow:
        world.base = {key: len(history(uow.conn(), key)) for key in KEYS}
    return app


def layers(world: Any) -> dict[str, list[str]]:
    """The layers written since ``configure``, by key."""
    with world.backend(True) as uow:
        return {key: [c.layer for c in history(uow.conn(), key)[world.base[key] :]] for key in KEYS}


def test_each_of_four_persons_writes_only_their_own_layer_with_one_answer(
    world: Any, k: Any
) -> None:
    app = configure(world)
    answers = []
    for name in PERSONS:
        _, token = world.sign_in(name)
        client = world.client(token, app=app)
        answers.append(
            client.post(
                URL,
                data={
                    "csrf": k.expected_csrf(token),
                    "viewer_pane": "off",
                    "viewer_navigation": "on",
                },
                headers={"Origin": OWN},
            )
        )
    assert {a.status_code for a in answers} == {303}
    assert {a.headers["location"] for a in answers} == {URL}
    assert {a.content for a in answers} == {b""}
    written = layers(world)
    for key in KEYS:
        assert sorted(written[key]) == sorted(f"user:{n}" for n in PERSONS)  # no other layer


def test_the_agent_is_the_existing_401_and_writes_nothing(world: Any, k: Any) -> None:
    app = configure(world)
    bot = world.client(world.agent_token, app=app)
    out = bot.post(
        URL,
        data={"csrf": k.expected_csrf(world.agent_token), "viewer_pane": "off"},
        headers={"Origin": OWN},
    )
    assert out.status_code == 401
    assert layers(world) == {key: [] for key in KEYS}


def test_a_foreign_origin_is_refused_for_every_person_and_writes_nothing(
    world: Any, k: Any
) -> None:
    app = configure(world)
    bodies = set()
    for name in PERSONS:
        _, token = world.sign_in(name)
        client = world.client(token, app=app)
        for headers in ({"Origin": "http://evil.example"}, {"Origin": "null"}, {}):
            out = client.post(
                URL, data={"csrf": k.expected_csrf(token), "viewer_pane": "off"}, headers=headers
            )
            assert out.status_code == 403 and out.json()["error"] == "csrf_refused"
            bodies.add(out.content)
    assert len(bodies) == 1
    assert layers(world) == {key: [] for key in KEYS}


def test_the_answer_of_a_write_names_no_record_and_no_hidden_text(world: Any, k: Any) -> None:
    app = configure(world)
    _, token = world.sign_in("ctl")
    out = world.client(token, app=app).post(
        URL, data={"csrf": k.expected_csrf(token), "viewer_pane": "off"}, headers={"Origin": OWN}
    )
    text = out.text + out.headers["location"]  # the policy header is the app's, on every answer
    for marker in ("P123-RFI-0002", "RESTSECRET", "Plant", "viewer.example"):
        assert marker not in text
    assert set(k.MAY_READ) == {"bob", "ctl", "boss", "amy", "bot"}
