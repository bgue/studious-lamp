"""The viewpoint writer: BCF fields with their caps, the class of its model, no door command."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.services.errors import RecordNotFoundError
from tl_mod_models import service
from tl_mod_models.errors import ModelsRuleError
from tl_mod_models.service import ViewpointBody, ViewpointDraft
from tl_testkit.models.world import LOCATOR, World, viewpoint_body, write_viewpoint

VEC = {"x": 0.0, "y": 1.0, "z": 2.0}
PLANE = {"location": VEC, "direction": VEC}
GID = "2O2Fr$t4X7Zf8NOew3FLOH"


def test_a_viewpoint_is_recorded_with_its_fields_and_a_canonical_json(world: World) -> None:
    model = world.register()
    made = write_viewpoint(
        world, "uma", model, guid="vp-1", fragment="tlf:1;m=x", title="North face"
    )
    row = world.rows("SELECT * FROM cur_models_viewpoint WHERE id = :i", i=str(made.stream_id))[0]
    assert (row["model_id"], row["guid"], row["fragment"]) == (model, "vp-1", "tlf:1;m=x")
    assert row["created_by"] == "user:uma"
    expected = json.dumps(
        ViewpointBody(**viewpoint_body()).model_dump(exclude_none=True),
        sort_keys=True,
        separators=(",", ":"),
    )
    assert row["viewpoint"] == expected  # compact and sorted: one text for one viewpoint
    title = world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=str(made.stream_id))
    assert title == "North face"
    assert world.scalar("SELECT COUNT(*) FROM events WHERE event_type = 'Viewpoint.Recorded'") == 1


def test_an_orthogonal_camera_planes_and_selection_are_taken(world: World) -> None:
    model = world.register()
    body: dict[str, Any] = {
        "orthogonal_camera": {
            "camera_view_point": VEC,
            "camera_direction": VEC,
            "camera_up_vector": VEC,
            "view_to_world_scale": 2.5,
        },
        "clipping_planes": [PLANE] * 6,
        "components": {"selection": [GID] * 200},
    }
    assert write_viewpoint(world, "uma", model, viewpoint=body)


@pytest.mark.parametrize(
    "body",
    [
        {"clipping_planes": [PLANE] * 7},
        {"components": {"selection": [GID] * 201}},
        {"components": {"selection": [""]}},
        {"components": {"selection": ["a b"]}},
        {"components": {"selection": ["x" * 65]}},
        {"perspective_camera": {"camera_view_point": VEC}},
        {"perspective_camera": {**viewpoint_body()["perspective_camera"], "field_of_view": 0}},
        {"perspective_camera": {**viewpoint_body()["perspective_camera"], "field_of_view": 180}},
        {"orthogonal_camera": {**viewpoint_body()["perspective_camera"], "view_to_world_scale": 0}},
        {"surprise": 1},
    ],
)
def test_a_viewpoint_over_a_cap_or_off_the_fields_is_refused(body: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ViewpointBody(**body)


def test_the_selection_is_bounded_in_the_schema_so_every_caller_gets_the_bound() -> None:
    schema = ViewpointBody.model_json_schema()["$defs"]["_Components"]["properties"]["selection"]
    assert (schema["maxItems"], schema["items"]["minLength"], schema["items"]["maxLength"]) == (
        200,
        1,
        64,
    )
    assert ViewpointBody(components={"selection": ["g" * 64] * 200})  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        ViewpointBody(components={"selection": ["x" * 65]})  # type: ignore[arg-type]


def test_the_text_fields_have_their_caps(world: World) -> None:
    model = world.register()
    base = {"model_id": model, "viewpoint": {}}
    assert ViewpointDraft(**base, title="t" * 120, fragment="f" * 6000, guid="g" * 64)
    for bad in ({"title": "t" * 121}, {"title": "t", "fragment": "f" * 6001}, {"title": ""}):
        with pytest.raises(ValidationError):
            ViewpointDraft(**{"title": "t", **base, **bad})  # type: ignore[arg-type]


def test_two_cameras_are_refused(world: World) -> None:
    model = world.register()
    both = {**viewpoint_body(), "orthogonal_camera": {
        "camera_view_point": VEC, "camera_direction": VEC, "camera_up_vector": VEC,
        "view_to_world_scale": 1.0}}  # fmt: skip
    with pytest.raises(ModelsRuleError, match="one camera"):
        write_viewpoint(world, "uma", model, viewpoint=both)


def test_the_json_is_capped_at_16_kib(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    body = ViewpointBody(**viewpoint_body())
    assert service.viewpoint_json(body)
    monkeypatch.setattr(service, "MAX_VIEWPOINT_BYTES", 100)
    with pytest.raises(ModelsRuleError, match="16 KiB"):
        service.viewpoint_json(body)
    assert service.MAX_VIEWPOINT_BYTES == 100 and 16 * 1024 == 16384


def test_a_viewpoint_takes_the_class_of_its_model(world: World) -> None:
    open_model = world.stored(doc=world.open_doc)
    secret_model = world.stored(doc=world.secret_doc)
    open_vp = str(write_viewpoint(world, "dora", open_model).stream_id)
    secret_vp = str(write_viewpoint(world, "dora", secret_model).stream_id)
    user = cf.Viewer(actor="user:uma", level=0, account="user:uma")
    controller = cf.Viewer(actor="user:dora", level=1, account="user:dora")
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert cf.is_hidden(conn, open_vp, user) is False
        assert cf.is_hidden(conn, secret_vp, user) is True
        assert cf.is_hidden(conn, secret_vp, controller) is False
        assert cf.is_hidden(conn, secret_vp) is True  # the default viewer
    columns = world.rows("SELECT * FROM cur_models_viewpoint")[0].keys()  # no class of its own
    assert "confidentiality" not in columns and "class" not in columns


def test_a_viewpoint_of_a_model_the_writer_cannot_read_is_an_unknown_model(world: World) -> None:
    secret_model = world.stored(doc=world.secret_doc)
    never = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    with pytest.raises(RecordNotFoundError) as hidden:
        write_viewpoint(world, "uma", secret_model)
    with pytest.raises(RecordNotFoundError) as missing:
        write_viewpoint(world, "uma", never)
    assert str(hidden.value) == str(missing.value) == "no model with that id"
    assert world.count("cur_models_viewpoint") == 0


def test_a_scope_and_a_revision_must_belong_to_the_model(world: World) -> None:
    mine, other = world.register(title="Mine"), world.register(title="Other")
    scope = str(world.call("dora", "AddScope", model_id=mine, title="S", storage="external",
                           locator=LOCATOR).stream_id)  # fmt: skip
    revision = world.revision_of(mine)
    assert write_viewpoint(world, "uma", mine, model_scope_id=scope, revision_id=revision)
    with pytest.raises(RecordNotFoundError, match="no scope with that id"):
        write_viewpoint(world, "uma", other, model_scope_id=scope)
    with pytest.raises(RecordNotFoundError, match="no record with that id"):
        write_viewpoint(world, "uma", other, revision_id=revision)
    with pytest.raises(RecordNotFoundError):
        write_viewpoint(world, "uma", mine, revision_id=mine)  # a model is not a revision


def test_a_stored_model_pins_a_revision_of_its_document(world: World) -> None:
    stored = world.stored()
    with pytest.raises(RecordNotFoundError, match="no record with that id"):
        write_viewpoint(world, "uma", stored, revision_id="01J9Z6Q4W3X2Y1V0T9S8R7Q6P9")


def test_no_command_in_the_door_writes_a_bare_viewpoint() -> None:
    from tl_core.modules import load_modules

    names = {name for m in load_modules() for name in m.command_words}
    # no command writes a bare viewpoint: the only callers are the two wrappers (P2-MOD3 S1)
    assert not [n for n in names if "Viewpoint" in n]
    assert {"CreateFromFragment", "AttachView"} <= names
