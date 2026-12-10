"""The four projectors: a rebuild from the events gives the rows the live path gave."""

from __future__ import annotations

from typing import Any

from tl_adapters.db import rebuild_projections
from tl_mod_models.names import TABLES
from tl_testkit.models.world import ELSEWHERE, LOCATOR, World, write_viewpoint

ORDER = {
    "cur_models_model": "id",
    "cur_models_model_revision": "id",
    "cur_models_scope": "id",
    "cur_models_viewpoint": "id",
}


def snapshot(world: World) -> dict[str, list[dict[str, Any]]]:
    out = {t: world.rows(f"SELECT * FROM {t} ORDER BY {ORDER[t]}") for t in TABLES.values()}
    out["envelope"] = world.rows(
        "SELECT id, type, title, version, last_seq FROM cur_core_record "
        "WHERE type LIKE 'models.%' ORDER BY id"
    )
    return out


def test_a_rebuild_twice_gives_the_rows_of_the_live_path(world: World) -> None:
    model = world.register()
    world.call("dora", "AddModelRevision", model_id=model, locator=ELSEWHERE, note="v2")
    scope = str(world.call("dora", "AddScope", model_id=model, title="CWA", storage="external",
                           locator=LOCATOR).stream_id)  # fmt: skip
    stored = world.stored()
    world.call("ada", "RetireScope", scope_id=scope, reason="done")
    world.call("ada", "RetireModel", model_id=stored, reason="old")
    write_viewpoint(world, "dora", model, guid="g")
    live = snapshot(world)
    assert all(live[t] for t in TABLES.values())
    for _ in range(2):
        rebuild_projections(world.db)
        assert snapshot(world) == live


def test_retire_sets_the_fields_and_leaves_the_rest(world: World) -> None:
    model = world.register()
    before = world.rows("SELECT * FROM cur_models_model WHERE id = :i", i=model)[0]
    world.call("ada", "RetireModel", model_id=model, reason="Superseded")
    after = world.rows("SELECT * FROM cur_models_model WHERE id = :i", i=model)[0]
    changed = {k for k in after if after[k] != before[k]}
    assert changed == {"lifecycle", "retired_by", "retire_reason", "last_seq"}
    assert after["retire_reason"] == "Superseded"
