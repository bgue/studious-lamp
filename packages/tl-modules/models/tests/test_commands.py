"""Register, add a revision, retire, add and retire a scope; the rules each one keeps."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import RecordNotFoundError
from tl_mod_models import views
from tl_mod_models.errors import MSG_LOCATOR, MSG_NOT_EXTERNAL, MSG_RETIRED, ModelsStateError
from tl_testkit.models.world import ELSEWHERE, LOCATOR, OTHER_SCOPE, World

DORA = "user:dora"


def read(world: World, fn: str, *args: object, **kw: object) -> object:
    from tl_adapters.db import open_uow
    from tl_core import confidentiality as cf

    with cf.system_view(), open_uow(world.db, readonly=True) as uow:
        return getattr(views, fn)(uow.conn(), "project:P123", *args, viewer=cf.current_viewer())


def test_an_external_model_is_registered_with_its_address_as_revision_one(world: World) -> None:
    model = world.register(title="Unit 1")
    row = world.rows("SELECT * FROM cur_models_model WHERE id = :i", i=model)[0]
    assert (row["storage"], row["document_id"], row["lifecycle"]) == ("external", None, "active")
    assert row["registered_by"] == DORA
    revisions = world.rows("SELECT seq, locator, model_id FROM cur_models_model_revision")
    assert revisions == [{"seq": 1, "locator": LOCATOR, "model_id": model}]
    assert world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=model) == "Unit 1"


def test_a_stored_model_names_a_document_and_holds_no_address(world: World) -> None:
    model = world.stored()
    row = world.rows("SELECT * FROM cur_models_model WHERE id = :i", i=model)[0]
    assert (row["storage"], row["document_id"]) == ("stored", world.open_doc)
    assert world.count("cur_models_model_revision") == 0


@pytest.mark.parametrize(
    "fields",
    [
        {"storage": "stored"},
        {"storage": "external"},
        {"storage": "stored", "document_id": "X" * 26, "locator": LOCATOR},
        {"storage": "external", "document_id": "X" * 26, "locator": LOCATOR},
        {"storage": "external", "locator": LOCATOR, "unknown": 1},
        {"storage": "stored", "document_id": "X" * 26, "note": "n"},
    ],
)
def test_the_storage_mode_decides_which_place_is_named(fields: dict[str, object]) -> None:
    from tl_mod_models.commands import RegisterModel

    with pytest.raises(ValidationError):
        RegisterModel(actor=DORA, source="test", scope="project:P123", title="T", **fields)  # type: ignore[arg-type]


def test_a_bad_address_is_refused_with_the_one_text_before_anything_is_written(
    world: World,
) -> None:
    before = world.count()
    for bad in ("http://x.example/a.ifc", "https://u:p@x.example/a.ifc", "https://x.example/a b"):
        with pytest.raises(ValidationError) as caught:
            world.register(storage="external", locator=bad)
        assert MSG_LOCATOR in str(caught.value)
        assert "x.example" not in str(caught.value)
    assert world.count() == before


def test_the_service_checks_the_address_again_for_a_command_built_without_validation(
    world: World,
) -> None:
    from tl_adapters.db import open_uow
    from tl_mod_models.commands import RegisterModel
    from tl_mod_models.errors import ModelsRuleError
    from tl_mod_models.service import register_model

    cmd = RegisterModel.model_construct(
        actor=DORA, source="test", scope="project:P123", title="T", storage="external",
        document_id=None, locator="http://x.example/a.ifc", note=None,
        correlation_id=None, causation_id=None,
    )  # fmt: skip
    with open_uow(world.db) as uow, pytest.raises(ModelsRuleError, match="https address"):
        register_model(uow, cmd)


def test_a_stored_registration_names_a_document_the_actor_can_read(world: World) -> None:
    missing = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    with pytest.raises(RecordNotFoundError) as absent:
        world.register("dora", storage="stored", document_id=missing)
    with pytest.raises(RecordNotFoundError) as hidden:
        world.register("uma", storage="stored", document_id=world.secret_doc)
    assert str(hidden.value) == str(absent.value) == "no document with that id"
    assert world.register("dora", storage="stored", document_id=world.secret_doc)
    with pytest.raises(RecordNotFoundError, match="no document with that id"):  # another project
        world.call(
            "dora",
            "RegisterModel",
            scope=OTHER_SCOPE,
            title="T",
            storage="stored",
            document_id=world.open_doc,
        )


def test_a_record_that_is_not_a_document_is_an_unknown_document(world: World) -> None:
    model = world.register()
    with pytest.raises(RecordNotFoundError, match="no document with that id"):
        world.register(storage="stored", document_id=model)


def test_storage_is_fixed_at_registration(world: World) -> None:
    model = world.register()
    world.call("dora", "AddModelRevision", model_id=model, locator=ELSEWHERE)
    world.call("ada", "RetireModel", model_id=model, reason="done")
    row = world.rows("SELECT storage, document_id FROM cur_models_model WHERE id = :i", i=model)[0]
    assert row == {"storage": "external", "document_id": None}
    from tl_mod_models.module import COMMANDS

    holders = {c.model.__name__ for c in COMMANDS if "storage" in c.model.model_fields}
    assert holders == {"RegisterModel", "AddScope"}  # only at the birth of a record


def test_a_new_address_is_a_new_revision_and_the_old_one_stays_readable(world: World) -> None:
    model = world.register()
    world.call("uma", "AddModelRevision", model_id=model, locator=ELSEWHERE, note="re-export")
    revisions = read(world, "revisions_of", model)
    assert [(r.seq, r.locator, r.note) for r in revisions] == [  # type: ignore[attr-defined]
        (1, LOCATOR, None),
        (2, ELSEWHERE, "re-export"),
    ]
    assert world.count("cur_models_model") == 1
    assert world.scalar("SELECT COUNT(*) FROM events WHERE event_type = 'ModelRevision.Added'") == 2


def test_only_an_external_model_takes_a_revision(world: World) -> None:
    stored = world.stored()
    with pytest.raises(ModelsStateError, match=MSG_NOT_EXTERNAL):
        world.call("dora", "AddModelRevision", model_id=stored, locator=LOCATOR)
    assert world.count("cur_models_model_revision") == 0


def test_a_retired_model_takes_no_revision_scope_or_second_retirement(world: World) -> None:
    model = world.register()
    world.call("ada", "RetireModel", model_id=model, reason="Superseded")
    assert (
        world.scalar("SELECT lifecycle FROM cur_models_model WHERE id = :i", i=model) == "retired"
    )
    for name, fields in (
        ("AddModelRevision", {"locator": ELSEWHERE}),
        ("AddScope", {"title": "S", "storage": "external", "locator": LOCATOR}),
        ("RetireModel", {"reason": "again"}),
    ):
        with pytest.raises(ModelsStateError, match=MSG_RETIRED):
            world.call("ada", name, model_id=model, **fields)


def test_retiring_needs_the_controller_word_and_registering_the_user_word(world: World) -> None:
    model = world.register("uma")
    with pytest.raises(ForbiddenError):
        world.call("uma", "RetireModel", model_id=model, reason="no")
    world.call("ada", "RetireModel", model_id=model, reason="yes")
    assert (
        world.scalar("SELECT retired_by FROM cur_models_model WHERE id = :i", i=model) == "user:ada"
    )


def test_the_scopes_of_a_retired_model_answer_as_retired(world: World) -> None:
    model = world.register()
    kept = str(world.call("dora", "AddScope", model_id=model, title="CWA 1",
                          storage="external", locator=LOCATOR).stream_id)  # fmt: skip
    gone = str(world.call("dora", "AddScope", model_id=model, title="CWA 2",
                          storage="stored", document_id=world.open_doc).stream_id)  # fmt: skip
    world.call("ada", "RetireScope", scope_id=gone, reason="not needed")
    assert [s.lifecycle for s in read(world, "list_scopes", model)] == ["active", "retired"]  # type: ignore[attr-defined]
    world.call("ada", "RetireModel", model_id=model, reason="Superseded")
    assert {s.id: s.lifecycle for s in read(world, "list_scopes", model)} == {  # type: ignore[attr-defined]
        kept: "retired",
        gone: "retired",
    }
    assert world.scalar("SELECT lifecycle FROM cur_models_scope WHERE id = :i", i=kept) == "active"
    with pytest.raises(ModelsStateError, match=MSG_RETIRED):
        world.call("ada", "RetireScope", scope_id=kept, reason="late")


def test_a_scope_may_name_the_record_it_stands_for(world: World) -> None:
    model = world.register()
    iwp = world.document("DOC-0009")  # any record of the project the actor reads
    made = world.call("dora", "AddScope", model_id=model, title="IWP slice", storage="external",
                      locator=LOCATOR, link_id=iwp)  # fmt: skip
    assert world.scalar("SELECT link_id FROM cur_models_scope WHERE id = :i",
                        i=str(made.stream_id)) == iwp  # fmt: skip
    for hidden in (world.secret_doc, "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"):
        with pytest.raises(RecordNotFoundError, match="no record with that id"):
            world.call("uma", "AddScope", model_id=model, title="X", storage="external",
                       locator=LOCATOR, link_id=hidden)  # fmt: skip


def test_a_command_in_another_project_finds_nothing(world: World) -> None:
    model = world.register()
    with pytest.raises(RecordNotFoundError, match="no model with that id"):
        world.call("ada", "RetireModel", scope=OTHER_SCOPE, model_id=model, reason="x")


def test_a_title_is_at_most_120_characters_and_not_blank(world: World) -> None:
    assert world.register(title="t" * 120)
    for bad in ("t" * 121, "   ", ""):
        with pytest.raises(ValidationError):
            world.register(title=bad)


def test_events_are_only_ever_added(world: World) -> None:
    model = world.register()
    first = world.rows("SELECT seq, event_type, hash, payload FROM events ORDER BY seq")
    world.call("dora", "AddModelRevision", model_id=model, locator=ELSEWHERE)
    world.call("dora", "AddScope", model_id=model, title="S", storage="external", locator=LOCATOR)
    world.call("ada", "RetireModel", model_id=model, reason="done")
    later = world.rows("SELECT seq, event_type, hash, payload FROM events ORDER BY seq")
    assert later[: len(first)] == first
    assert len(later) > len(first)
    kinds = {r["event_type"] for r in later}
    assert {"Model.Registered", "ModelRevision.Added", "Scope.Added", "Model.Retired"} <= kinds
