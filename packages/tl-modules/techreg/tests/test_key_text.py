"""R17 (P2-REGISTER S1, step 6): the core create paths refuse a taken key with one neutral text.

Before, ``CreateRecord`` and the module create helper (the path a tag, a document and every other
module record takes) said ``key 'X' is already used in scope 'Y'``: a person who could not read an
item learned, from that text against a free key, that the key was held. Now every refusal says
``key not available``, whoever holds the key and whoever asks, and the register's own text is that
same constant.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import open_uow
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core import confidentiality as cf
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import KEY_NOT_AVAILABLE, DuplicateKeyError
from tl_core.services.records import create_module_record, handle_create_record
from tl_mod_techreg import errors as e
from tl_mod_techreg.commands import CreateItem
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import PASSWORD, SCOPE


def _core_create(world: ItemWorld, key: str, who: str) -> Any:
    cmd = CreateRecord(
        actor=f"user:{who}",
        source="test",
        scope=SCOPE,
        record_type="core.Record",
        title="t",
        key=key,
    )
    with open_uow(world.db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), cmd.actor)
        with cf.use_viewer(viewer):
            return handle_create_record(uow, cmd)


def _module_create(world: ItemWorld, key: str, who: str) -> Any:
    cmd = CreateItem(
        actor=f"user:{who}", source="test", scope=SCOPE, item_type="piping.iso", pack=PACK
    )
    with open_uow(world.db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), cmd.actor)
        with cf.use_viewer(viewer):
            return create_module_record(uow, cmd, record_type=ITEM, title="t", key=key)


def _held_keys(world: ItemWorld) -> list[str]:
    line = world.item("LINE-1", "piping.line")
    secret = world.item("200-SECRET", "piping.iso", line)
    world.set_class(secret, "restricted")
    voided = world.item("200-VOIDED", "piping.iso", line)
    world.run_sql("UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=voided)
    world.record("awp.IWP", "PLAIN-IWP")
    return ["LINE-1", "200-SECRET", "200-VOIDED", "PLAIN-IWP"]


def test_key_not_available_core(world: ItemWorld) -> None:
    """The record create and the module create refuse a held key (hidden, voided, visible) alike."""
    keys = _held_keys(world)
    texts = []
    for key in keys:
        for create in (_core_create, _module_create):
            for who in ("uma", "dora"):  # dora reads the restricted item, uma does not
                with pytest.raises(DuplicateKeyError) as caught:
                    create(world, key, who)
                texts.append(str(caught.value))
    assert set(texts) == {"key not available"}
    assert not any(word in text for word in (*keys, SCOPE) for text in texts)


def test_the_register_text_is_the_core_text() -> None:
    assert e.MSG_KEY == KEY_NOT_AVAILABLE == "key not available"


@pytest.mark.parametrize("bad", ["4\u202e4", "4\x1b[2J", "4\n4"], ids=["rlo", "esc", "newline"])
@pytest.mark.parametrize("nested", [False, True], ids=["plain", "nested"])
def test_a_property_value_holds_no_control_or_direction_character(
    world: ItemWorld, tmp_path: Path, bad: str, nested: bool
) -> None:
    line = world.item("LINE-1", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    values = {"weld": {"welder": [{"stamp": bad}] if nested else bad}}
    bodies: list[tuple[str, dict[str, Any]]] = [
        ("CreateItem", {"item_type": "piping.iso", "pack": PACK, "key": "200-1045-02",
                        "parent_id": line, "values": values}),
        ("ReviseRegisterItem", {"item": iso, "revision": "B", "values": values}),
        ("SupersedeItem", {"item": iso, "reason": "r", "key": "200-1045-03", "values": values}),
    ]  # fmt: skip
    before = len(world.rows("SELECT event_id FROM events"))
    factory = open_backend(world.db)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=world.db, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))
    try:
        client = TestClient(app)
        signed = client.post("/auth/sign-in", json={"username": "ada", "password": PASSWORD})
        header = {"Authorization": f"Bearer {signed.json()['token']}"}
        before = len(world.rows("SELECT event_id FROM events"))
        for name, body in bodies:
            said = client.post(f"/commands/{name}", headers=header, json={"scope": SCOPE, **body})
            assert said.status_code == 422, (name, said.text)
            assert bad not in said.text, name
    finally:
        factory.close()
    assert len(world.rows("SELECT event_id FROM events")) == before
