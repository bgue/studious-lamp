"""The five readers walk the upload route (P2-VP2 S8): who may upload where, the one 404 page,
and an upload id that only its own account can find.

The readers are the web world's five: ``bob`` (user), ``ctl`` (document controller), ``boss``
(admin), ``amy`` (the person named on the privileged items) and ``bot`` (agent). The upload route
is mounted the way ``test_web_log_standard.py`` mounts its fake page.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.queries import find_account
from tl_core.files.uploads import PendingUploads
from tl_web import routers

HIDDEN = "HIDDEN1"  # every reader but the admin holds only `viewer` here (explicit grant)
OPEN = "P123"
READERS = ("bob", "ctl", "boss", "amy", "bot")
BODY = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01" + b"walk" * 20


def jpeg(n: int) -> bytes:
    return BODY + b"%04d" % n


@pytest.fixture
def walk_world(light_world: Any, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr(routers, "PAGE_MODULES", (*routers.PAGE_MODULES, "tl_web.uploads"))
    world = light_world
    world.app = world.make_app()
    with world.backend(False) as uow:
        for name in READERS:
            account = find_account(uow.conn(), username=name)
            assert account is not None
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:boss", source="test", scope="company",
                    account_id=account.account_id, project=f"project:{HIDDEN}", module="*",
                    role="viewer", reason="the walk hides this project",
                ),
            )  # fmt: skip
    return SimpleNamespace(world=world, webs={name: world.web(name) for name in READERS})


def send(web: Any, project: str, data: bytes) -> Any:
    return web.client.post(
        f"/web/uploads/p/{project}",
        files={"file": ("a.jpg", data, "image/jpeg")},
        headers=web.headers(),
    )


def test_hidden_is_the_one_404_page_for_every_person_who_holds_no_word(walk_world: Any) -> None:
    world = walk_world.world
    seen: set[int] = set()
    for name in ("bob", "ctl", "amy"):
        web = walk_world.webs[name]
        missing = web.client.get("/web/nowhere")  # the page differs by session only (its token)
        assert missing.status_code == 404
        hidden = send(web, HIDDEN, jpeg(1))
        malformed = send(web, "bad%20id", jpeg(1))
        # byte for byte the page any missing project gives: no 403, no word revealed
        assert hidden.status_code == 404 and hidden.content == missing.content, name
        assert malformed.status_code == 404 and malformed.content == missing.content, name
        assert "403" not in hidden.text and "upload" not in hidden.text.lower()
        seen.add(len(hidden.content))
    assert len(seen) == 1
    with world.backend(True) as uow:
        assert uow.conn().exec_driver_sql("SELECT COUNT(*) FROM pending_upload").scalar_one() == 0


def test_each_person_uploads_only_where_they_hold_the_word(walk_world: Any) -> None:
    for name in ("bob", "ctl", "amy"):
        web = walk_world.webs[name]
        assert send(web, OPEN, jpeg(1)).status_code == 201, name
        assert send(web, HIDDEN, jpeg(2)).status_code == 404, name
    # the admin holds every word on every project: the hidden one is open to the admin
    boss = walk_world.webs["boss"]
    assert send(boss, OPEN, jpeg(1)).status_code == 201
    assert send(boss, HIDDEN, jpeg(2)).status_code == 201


def test_the_agent_is_the_401_everywhere(walk_world: Any) -> None:
    bot = walk_world.webs["bot"]
    answers = {send(bot, project, jpeg(1)).status_code for project in (OPEN, HIDDEN, "bad%20id")}
    assert answers == {401}


def test_another_persons_upload_id_is_unknown_to_find(walk_world: Any) -> None:
    world = walk_world.world
    ids = {}
    for name in ("bob", "ctl", "amy", "boss"):
        response = send(walk_world.webs[name], OPEN, jpeg(7))  # the same bytes, four accounts
        assert response.status_code == 201
        ids[name] = response.json()["upload_id"]
    assert len(set(ids.values())) == 4  # no account is answered another's id
    held = PendingUploads(world.store)
    actors = {"bob": "user:bob", "ctl": "user:ctl", "amy": "user:amy", "boss": "user:boss"}
    with world.backend(True) as uow:
        for owner, upload_id in ids.items():
            for name, actor in actors.items():
                found = held.find(uow, actor=actor, project=OPEN, upload_id=upload_id)
                assert (found is not None) == (name == owner), (owner, name)
            wrong_project = held.find(uow, actor=actors[owner], project=HIDDEN, upload_id=upload_id)
            assert wrong_project is None
            agent = held.find(uow, actor="agent:bot", project=OPEN, upload_id=upload_id)
            assert agent is None
