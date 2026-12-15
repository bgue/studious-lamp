"""``CreateFromFragment`` and ``AttachView`` (P2-MOD3 S1): one unit of work, all or nothing.

The door is played as ``World.call`` plays it: the wrapper's access word first, then the handler as
that person's viewer, one unit of work. A refusal leaves no record, no viewpoint and no event.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.module_roles import holder_for_actor, require_command_access
from tl_core.auth.queries import find_account
from tl_core.modules import load_modules, use_modules
from tl_core.offline import capture_allowed
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services import proposals
from tl_core.services.commands import Command
from tl_core.services.errors import ProposalAccessError, RecordNotFoundError
from tl_core.services.records import create_module_record
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_engineering.document import load_standards_file
from tl_mod_engineering.loader import load_standards
from tl_mod_models import service
from tl_mod_models.create_from_fragment import (
    MSG_RESERVED_ARG,
    MSG_SNAPSHOT_NEEDS_VIEWPOINT,
    MSG_TARGET,
    MSG_TARGET_ARGS,
    AttachView,
    CreateFromFragment,
    ViewpointInput,
)
from tl_mod_models.errors import MSG_UNKNOWN_RECORD, ModelsRuleError
from tl_mod_models.handlers import handle_attach_view, handle_create_from_fragment
from tl_mod_models.resolve import REFUSAL_TEXT
from tl_mod_models.snapshot_attach import SNAPSHOT_NOT_AVAILABLE, configure
from tl_mod_models.xref_guard import MSG_XREF_STRICTER
from tl_testkit.models.world import (
    FIXTURES,
    LOCATOR,
    OTHER_SCOPE,
    SCOPE,
    World,
    viewpoint_body,
)

LABOR = {
    "kind": "labor",
    "subject": "Six pipefitters",
    "craft": "Pipefitter",
    "headcount": 6,
    "start_date": "2026-11-02",
    "end_date": "2026-11-13",
}
MARKER = "ZZ-MARKER-9183"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
READERS = {"user": "uma", "controller": "dora", "agent": "bot", "admin": "ada", "system": "dora"}


@pytest.fixture(autouse=True)
def fixture_schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture(autouse=True)
def snapshot_unwired() -> Iterator[None]:
    """The snapshot wiring is process-wide (an app built earlier in the process sets it): these
    tests are about a process that has none."""
    configure(None, None)
    yield
    configure(None, None)


@pytest.fixture
def world(db: DbTarget) -> World:
    return World(db)


def frag(model: str, rev: str = "~", *, kind: str = "m", query: str = "") -> str:
    return f"tlf:1/{kind}/{model}@{rev}{query}"


def project_item(world: World) -> str:
    cmd = Command(actor="user:uma", source="test", scope=SCOPE)
    with open_uow(world.db) as uow:
        return create_module_record(
            uow, cmd, record_type="materials.ProjectItem", title="Pipe", key="ITEM-1"
        ).stream_id


def targets(world: World) -> dict[str, tuple[str, dict[str, Any], str]]:
    """Every target of the closed list: ``(command, args, record type)``."""
    item = project_item(world)
    load_editions(world)
    return {
        "labor": ("RaiseRequisition", {"requisition": LABOR}, "requisitions.LaborRequisition"),
        "material": (
            "RaiseRequisition",
            {
                "requisition": {
                    "kind": "material",
                    "subject": "Pipe",
                    "lines": [{"item_id": item, "qty": "4", "uom": "EA"}],
                }
            },
            "requisitions.MaterialRequisition",
        ),
        "general": (
            "RaiseRequisition",
            {"requisition": {"kind": "general", "subject": "Crane", "general_type": "crane_lift"}},
            "requisitions.GeneralRequisition",
        ),
        "punch": ("RaisePunchItem", {"subject": "Crack in slab"}, "quality.PunchItem"),
        "rfi": (
            "RaiseTechnical",
            {"subtype": "rfi", "subject": "Beam B12 clashes", "question": "Confirm the routing."},
            "correspondence.TechnicalItem",
        ),
        "inspection": (
            "PlanInspection",
            {"title": "Slab hold point", "subject_id": world.open_doc, "point": "hold"},
            "quality.Inspection",
        ),
    }


def viewpoint(**more: Any) -> ViewpointInput:
    return ViewpointInput.model_validate({"body": viewpoint_body(), **more})


def play(world: World, cmd: Any, handler: Any) -> Any:
    with open_uow(world.db) as uow:
        require_command_access(uow.conn(), cmd)
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            return handler(uow, cmd)


def create(world: World, who: str = "uma", **fields: Any) -> Any:
    cmd = CreateFromFragment(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
    return play(world, cmd, handle_create_from_fragment)


def attach(world: World, who: str = "uma", **fields: Any) -> Any:
    cmd = AttachView(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
    return play(world, cmd, handle_attach_view)


def state(world: World) -> tuple[int, int, int]:
    """The ledger length, the records and the viewpoints: a refusal changes none of them."""
    return (world.count(), world.count("cur_core_record"), world.count("cur_models_viewpoint"))


def refused(world: World, call: Any, error: type[Exception], **fields: Any) -> Exception:
    before = state(world)
    with pytest.raises(error) as caught:
        call(world, **fields)
    assert state(world) == before
    return caught.value


def xref_of(world: World, record_id: str) -> dict[str, Any]:
    text = world.scalar("SELECT psets_json FROM cur_core_record WHERE id = :i", i=record_id)
    return dict(json.loads(text).get("xref", {}))


def place(world: World) -> tuple[str, str, str]:
    """An external model, a scope of it and its first revision."""
    model = world.register()
    scope = str(
        world.call(
            "dora",
            "AddScope",
            model_id=model,
            title="Pump hall",
            storage="external",
            locator=LOCATOR,
        ).stream_id
    )
    return model, scope, world.revision_of(model)


def with_revision(world: World, tmp_path: Path, number: str) -> None:
    """An issued revision A of the document, so that a stored model of it names something."""
    documents = DocumentsWorld(world.db, tmp_path / "objects")
    with cf.system_view():
        documents.create_revision(number)
        documents.attach(number, "A")
        documents.issue(number, "A")


def secret_place(world: World, tmp_path: Path) -> str:
    """A stored model of the restricted document: a user and an agent cannot read it."""
    with_revision(world, tmp_path, "DOC-0002")
    return world.stored(doc=world.secret_doc, title="Secret stored")


def grant(world: World, name: str, module: str, role: str) -> None:
    with open_uow(world.db) as uow:
        account = find_account(uow.conn(), username=name)
        assert account is not None
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada",
                source="test",
                account_id=account.account_id,
                project=SCOPE,
                module=module,
                role=role,
                reason="test",
            ),
        )


def person_without_requisitions(world: World, name: str = "vic") -> None:
    """Holds ``models.annotate`` (a derived ``user``) and only ``read`` of the requisitions."""
    world.person(name, ("user",))
    grant(world, name, "requisitions", "viewer")


def load_editions(world: World) -> None:
    """The standards editions the general requisition type comes from."""
    for name in ("co.acme.standards@1.0.0.yaml", "co.acme.awp@1.0.0.yaml"):
        document = load_standards_file(FIXTURES / "standards" / name)
        with open_uow(world.db) as uow:
            load_standards(uow, document, actor="user:seed", source="test")


# --- the happy path: every target of the closed list ----------------------------------------


@pytest.mark.parametrize("target", ["labor", "material", "general", "punch", "rfi", "inspection"])
def test_a_target_makes_the_record_the_xref_and_the_viewpoint_in_one_unit(
    world: World, target: str
) -> None:
    model, scope, revision = place(world)
    command, args, record_type = targets(world)[target]
    last = world.scalar("SELECT MAX(seq) FROM events")
    made = create(
        world,
        target_command=command,
        target_args=args,
        fragment=frag(model, query=f"?s={scope}"),
        viewpoint=viewpoint(guid="vp-1"),
    )
    record = str(made.stream_id)
    assert world.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=record) == record_type
    viewpoints = world.rows("SELECT * FROM cur_models_viewpoint")
    assert len(viewpoints) == 1
    saved = viewpoints[0]
    assert (saved["model_id"], saved["model_scope_id"], saved["revision_id"]) == (
        model,
        scope,
        revision,
    )
    assert saved["guid"] == "vp-1" and saved["created_by"] == "user:uma"
    title = world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=saved["id"])
    assert title == "Unit 1, Pump hall"  # the title defaults to the resolved label
    assert xref_of(world, record) == {
        "kind": "model",
        "document_id": model,
        "scope_id": scope,
        "viewpoint_id": saved["id"],
        "fragment": frag(model, query=f"?s={scope}"),
        "location_text": "Unit 1, Pump hall",
    }
    columns = world.rows(
        "SELECT pset__xref__kind AS k, pset__xref__document_id AS d, pset__xref__revision_id AS r,"
        " pset__xref__scope_id AS s, pset__xref__viewpoint_id AS v, pset__xref__page AS p,"
        " version FROM cur_core_record WHERE id = :i",
        i=record,
    )[0]
    assert columns == {
        "k": "model",
        "d": model,
        "r": None,
        "s": scope,
        "v": saved["id"],
        "p": None,
        "version": made.version,
    }
    assert made.events[-1].event_type == "Pset.ValuesSet"
    one_unit = world.rows("SELECT DISTINCT correlation_id FROM events WHERE seq > :n", n=last)
    assert len(one_unit) == 1  # the record, the viewpoint and the xref share one correlation


def test_a_pinned_revision_is_kept_and_the_title_may_be_the_viewers(world: World) -> None:
    model, _, revision = place(world)
    made = create(
        world,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model, revision),
        viewpoint=viewpoint(title="North face"),
    )
    assert xref_of(world, str(made.stream_id))["revision_id"] == revision
    titles = world.rows("SELECT title FROM cur_core_record WHERE type = 'models.Viewpoint'")
    assert titles == [{"title": "North face"}]


def test_a_stored_model_is_a_place_too(world: World, tmp_path: Path) -> None:
    with_revision(world, tmp_path, "DOC-0001")
    model = world.stored()
    made = create(
        world,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
        viewpoint=viewpoint(),
    )
    assert xref_of(world, str(made.stream_id))["document_id"] == model
    assert world.count("cur_models_viewpoint") == 1


def test_no_viewpoint_is_fine_and_the_xref_has_none(world: World) -> None:
    model, _, _ = place(world)
    made = create(
        world,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
    )
    assert "viewpoint_id" not in xref_of(world, str(made.stream_id))
    assert world.count("cur_models_viewpoint") == 0


def test_a_drawing_fragment_writes_kind_drawing_and_page_and_records_no_viewpoint(
    world: World,
) -> None:
    model, _, _ = place(world)
    made = create(
        world,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model, kind="d", query="?p=3"),
        viewpoint=viewpoint(),
    )
    values = xref_of(world, str(made.stream_id))
    assert (values["kind"], values["document_id"], values["page"]) == ("drawing", model, 3)
    assert "viewpoint_id" not in values
    assert world.count("cur_models_viewpoint") == 0


# --- all or nothing --------------------------------------------------------------------------


def test_a_refused_resolve_writes_nothing_and_the_target_never_runs(world: World) -> None:
    error = refused(
        world,
        create,
        ModelsRuleError,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(MISSING),
        viewpoint=viewpoint(),
    )
    assert str(error) == REFUSAL_TEXT


def test_a_refused_target_word_writes_nothing(world: World) -> None:
    model, _, _ = place(world)
    person_without_requisitions(world)
    error = refused(
        world,
        create,
        ProposalAccessError,
        who="vic",
        target_command="RaiseRequisition",
        target_args={"requisition": LABOR},
        fragment=frag(model),
        viewpoint=viewpoint(),
    )
    assert "requisitions" in str(error)


def test_a_target_that_refuses_after_it_validates_writes_nothing(world: World) -> None:
    model, _, _ = place(world)
    refused(
        world,
        create,
        RecordNotFoundError,
        target_command="PlanInspection",
        target_args={"title": "Hold", "subject_id": MISSING, "point": "hold"},
        fragment=frag(model),
        viewpoint=viewpoint(),
    )


def test_a_target_that_does_not_validate_is_refused_with_the_fixed_text(world: World) -> None:
    model, _, _ = place(world)
    error = refused(
        world,
        create,
        ModelsRuleError,
        target_command="RaisePunchItem",
        target_args={"subject": ""},
        fragment=frag(model),
    )
    assert str(error) == MSG_TARGET_ARGS


def test_an_unknown_argument_of_the_target_is_refused(world: World) -> None:
    model, _, _ = place(world)
    error = refused(
        world,
        create,
        ModelsRuleError,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack", MARKER: 1},
        fragment=frag(model),
    )
    assert str(error) == MSG_TARGET_ARGS and MARKER not in str(error)


def test_a_viewpoint_over_the_cap_leaves_no_record(world: World, monkeypatch: Any) -> None:
    model, _, _ = place(world)
    monkeypatch.setattr(service, "MAX_VIEWPOINT_BYTES", 40)
    error = refused(
        world,
        create,
        ModelsRuleError,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
        viewpoint=viewpoint(),
    )
    assert "16 KiB" in str(error)


def test_an_xref_the_guard_refuses_leaves_no_record_and_no_viewpoint(
    world: World, tmp_path: Path
) -> None:
    model = secret_place(world, tmp_path)
    error = refused(
        world,
        create,
        ModelsRuleError,
        who="dora",  # a controller reads the restricted model; the new record is internal
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
        viewpoint=viewpoint(),
    )
    assert str(error) == MSG_XREF_STRICTER


# --- the twin (Sec1) -------------------------------------------------------------------------


def test_a_hidden_model_and_a_missing_one_are_refused_alike(world: World, tmp_path: Path) -> None:
    hidden = secret_place(world, tmp_path)
    foreign = world.register(scope=OTHER_SCOPE)
    retired = world.register(title="Old")
    world.call("ada", "RetireModel", model_id=retired, reason="gone")
    live, scope, _ = place(world)
    world.call("ada", "RetireScope", scope_id=scope, reason="gone")
    fields = {"target_command": "RaisePunchItem", "target_args": {"subject": "Crack"}}
    seen: set[tuple[type, str]] = set()
    for fragment in (
        frag(hidden),
        frag(MISSING),
        frag(foreign),
        frag(retired),
        frag(live, query=f"?s={scope}"),
        f"tlf:1/m/not-an-id@~{MARKER}",
    ):
        error = refused(world, create, ModelsRuleError, fragment=fragment, **fields)
        seen.add((type(error), str(error)))
    assert seen == {(ModelsRuleError, REFUSAL_TEXT)}


# --- reserved and closed ---------------------------------------------------------------------


def test_a_target_outside_the_list_is_refused() -> None:
    with pytest.raises(ValidationError) as caught:
        CreateFromFragment(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            target_command="ApproveRequisition",
            fragment="tlf:1/m/x@~",
        )
    assert MSG_TARGET in str(caught.value) and "ApproveRequisition" not in str(caught.value)


@pytest.mark.parametrize(
    "name", ["actor", "scope", "source", "intent", "psets", "actor_roles", "correlation_id"]
)
def test_a_server_field_in_the_target_arguments_is_refused(name: str) -> None:
    with pytest.raises(ValidationError) as caught:
        CreateFromFragment(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            target_command="RaisePunchItem",
            target_args={"subject": "Crack", name: MARKER},
            fragment="tlf:1/m/x@~",
        )
    assert MSG_RESERVED_ARG in str(caught.value) and MARKER not in str(caught.value)


def test_the_command_takes_no_upload_ids() -> None:
    with pytest.raises(ValidationError):
        CreateFromFragment(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            target_command="RaisePunchItem",
            fragment="tlf:1/m/x@~",
            upload_ids=["a"],  # type: ignore[call-arg]
        )


def test_no_agent_word_and_a_proposal_runs_as_the_accepting_person(world: World) -> None:
    from tl_core.auth.provider import AGENT_ACTIONS
    from tl_mcp.identity import MCP_ACTIONS

    held = {*AGENT_ACTIONS, *MCP_ACTIONS}
    for name in ("CreateFromFragment", "AttachView"):
        assert f"command.{name}" not in held and f"control.command.{name}" not in held
    model, _, _ = place(world)
    grant(
        world, "bot", "models", "user"
    )  # the filing check: an explicit grant, never a derived role
    modules = load_modules()
    row = next(m for m in modules if m.name == "models").proposable[0]
    assert (row.tool, row.access, row.agent_tool) == ("propose_create_from_fragment", "user", True)
    # the agent files and a person accepts (T6 wrote the tool)
    flipped = [
        replace(m, proposable=tuple(replace(p, agent_tool=True) for p in m.proposable))
        if m.name == "models"
        else m
        for m in modules
    ]
    command = CreateFromFragment(
        actor="agent:bot",
        source="mcp:bot",
        scope=SCOPE,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
        viewpoint=viewpoint(),
    )
    records = world.count("cur_core_record")
    with use_modules(flipped):
        with open_uow(world.db) as uow:
            filed = proposals.propose(
                uow,
                tool="propose_create_from_fragment",
                agent="agent:bot",
                command=command,
                summary="Crack at the pump hall",
            )
        assert world.count("cur_core_record") == records  # filed: the command holds, nothing runs
        assert world.count("cur_models_viewpoint") == 0
        with open_uow(world.db) as uow:
            accepted = proposals.accept_proposal(
                uow,
                proposal_id=filed.proposal_id,
                by="user:uma",
                holder=holder_for_actor(uow.conn(), "user:uma"),
            )
    assert accepted.status == "accepted"
    record = str(accepted.result_stream_id)
    assert world.rows("SELECT created_by FROM cur_models_viewpoint") == [{"created_by": "user:uma"}]
    assert xref_of(world, record)["document_id"] == model
    actors = world.rows("SELECT DISTINCT actor FROM events WHERE stream_id = :i", i=record)
    assert actors == [{"actor": "user:uma"}]  # the person who accepted, never the agent


# --- the five readers ------------------------------------------------------------------------


@pytest.mark.parametrize("reader", ["user", "controller", "agent", "admin", "system"])
def test_the_five_readers_get_what_they_read_of_a_restricted_model(
    world: World, reader: str, tmp_path: Path
) -> None:
    """The matrix is a function of what the reader reads (same word, same read): a controller, an
    admin and the system read the model and meet the guard; a user and an agent meet the one
    refusal of a model that is not there."""
    model = secret_place(world, tmp_path)
    actor = f"agent:{READERS[reader]}" if reader == "agent" else f"user:{READERS[reader]}"
    cmd = CreateFromFragment(
        actor=actor,
        source="test",
        scope=SCOPE,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
    )
    before = state(world)
    with pytest.raises(ModelsRuleError) as caught, open_uow(world.db) as uow:
        viewer = (
            cf.system_view()
            if reader == "system"
            else cf.use_viewer(cf.viewer_for_actor(uow.conn(), actor))
        )
        with viewer:
            handle_create_from_fragment(uow, cmd)
    wanted = MSG_XREF_STRICTER if reader in {"controller", "admin", "system"} else REFUSAL_TEXT
    assert str(caught.value) == wanted
    assert state(world) == before


# --- AttachView ------------------------------------------------------------------------------


def a_punch_item(world: World, model: str, **more: Any) -> str:
    made = create(
        world,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
        **more,
    )
    return str(made.stream_id)


def test_attach_view_replaces_the_xref_of_the_record(world: World) -> None:
    first, scope, _ = place(world)
    second = world.register(title="Unit 2")
    record = a_punch_item(world, first, viewpoint=viewpoint())
    assert "viewpoint_id" in xref_of(world, record)
    made = attach(world, record_id=record, fragment=frag(second, kind="d", query="?p=2"))
    values = xref_of(world, record)
    assert (values["document_id"], values["kind"], values["page"]) == (second, "drawing", 2)
    assert "viewpoint_id" not in values and "scope_id" not in values  # nothing of the old place
    assert made.stream_id == record and world.count("cur_models_viewpoint") == 1
    again = attach(
        world,
        record_id=record,
        fragment=frag(first, query=f"?s={scope}"),
        viewpoint=viewpoint(),
    )
    after = xref_of(world, record)
    assert after["scope_id"] == scope and "page" not in after
    assert again.version == made.version + 1 and world.count("cur_models_viewpoint") == 2


def test_attach_view_of_a_record_the_writer_cannot_read_answers_as_unknown(world: World) -> None:
    model, _, _ = place(world)
    foreign = world.register(scope=OTHER_SCOPE)
    for record_id in (world.secret_doc, foreign, MISSING, world.open_doc):  # hidden, foreign,
        error = refused(  # missing, and a type the xref does not apply to
            world, attach, RecordNotFoundError, record_id=record_id, fragment=frag(model)
        )
        assert str(error) == MSG_UNKNOWN_RECORD


def test_attach_view_of_a_restricted_record_of_the_six_types_answers_as_unknown(
    world: World,
) -> None:
    model, _, _ = place(world)
    item = str(CorrWorld(world.db).raise_technical().stream_id)
    with open_uow(world.db) as uow:  # the stand-in of the class rule, as in test_resolve
        uow.conn().execute(
            text(
                "UPDATE cur_correspondence_correspondence SET confidentiality = 'restricted'"
                " WHERE id = :i"
            ),
            {"i": item},
        )
    error = refused(world, attach, RecordNotFoundError, record_id=item, fragment=frag(model))
    assert str(error) == MSG_UNKNOWN_RECORD
    assert xref_of(world, item) == {}


def test_attach_view_of_a_record_of_another_project_is_refused(world: World) -> None:
    model, _, _ = place(world)
    record = a_punch_item(world, model)
    cmd = AttachView(
        actor="user:uma", source="test", scope=OTHER_SCOPE, record_id=record, fragment=frag(model)
    )
    before = state(world)
    with pytest.raises(RecordNotFoundError, match=MSG_UNKNOWN_RECORD):
        play(world, cmd, handle_attach_view)
    assert state(world) == before


def test_attach_view_of_a_place_the_writer_cannot_read_is_the_one_refusal(
    world: World, tmp_path: Path
) -> None:
    model, _, _ = place(world)
    hidden = secret_place(world, tmp_path)
    record = a_punch_item(world, model)
    error = refused(world, attach, ModelsRuleError, record_id=record, fragment=frag(hidden))
    assert str(error) == REFUSAL_TEXT
    assert xref_of(world, record)["document_id"] == model


# --- a scope stricter than the record (security finding F1) ------------------------------------

SCOPE_TITLE = "ZZ-SCOPE-TITLE-4417"


def strict_scope(world: World) -> tuple[str, str]:
    """An internal external model and a scope of it on the restricted document: the scope is
    stricter than its model (it is hidden with its own document), the model is readable by all."""
    model = world.register(title="Plant")
    scope = str(
        world.call(
            "dora", "AddScope", model_id=model, title=SCOPE_TITLE,
            storage="stored", document_id=world.secret_doc,
        ).stream_id
    )  # fmt: skip
    return model, scope


def play_as(world: World, reader: str, cmd: Any, handler: Any) -> None:
    with open_uow(world.db) as uow:
        actor = cmd.actor
        viewer = (
            cf.system_view()
            if reader == "system"
            else cf.use_viewer(cf.viewer_for_actor(uow.conn(), actor))
        )
        with viewer:
            handler(uow, cmd)


@pytest.mark.parametrize("reader", ["user", "controller", "agent", "admin", "system"])
def test_create_is_refused_when_the_scope_is_stricter_than_the_record(
    world: World, reader: str
) -> None:
    """The scope title is part of the stored location text: a scope stricter than the new (internal)
    record is the same fixed refusal as a stricter model, whatever the model's own class."""
    model, scope = strict_scope(world)
    actor = f"agent:{READERS[reader]}" if reader == "agent" else f"user:{READERS[reader]}"
    cmd = CreateFromFragment(
        actor=actor,
        source="test",
        scope=SCOPE,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model, query=f"?s={scope}"),
        viewpoint=viewpoint(),
    )
    before = state(world)
    with pytest.raises(ModelsRuleError) as caught:
        play_as(world, reader, cmd, handle_create_from_fragment)
    # a reader who cannot read the scope meets the one refusal of a place that is not there
    wanted = MSG_XREF_STRICTER if reader in {"controller", "admin", "system"} else REFUSAL_TEXT
    assert str(caught.value) == wanted
    assert SCOPE_TITLE not in str(caught.value) and scope not in str(caught.value)
    assert state(world) == before  # no record, no viewpoint, same ledger length
    assert world.count("cur_core_record") == before[1]


@pytest.mark.parametrize("reader", ["user", "controller", "agent", "admin", "system"])
def test_attach_view_is_refused_when_the_scope_is_stricter_than_the_record(
    world: World, reader: str
) -> None:
    model, scope = strict_scope(world)
    record = a_punch_item(world, model)
    old = xref_of(world, record)
    actor = f"agent:{READERS[reader]}" if reader == "agent" else f"user:{READERS[reader]}"
    cmd = AttachView(
        actor=actor,
        source="test",
        scope=SCOPE,
        record_id=record,
        fragment=frag(model, query=f"?s={scope}"),
        viewpoint=viewpoint(),
    )
    before = state(world)
    with pytest.raises((ModelsRuleError, RecordNotFoundError)) as caught:
        play_as(world, reader, cmd, handle_attach_view)
    wanted = MSG_XREF_STRICTER if reader in {"controller", "admin", "system"} else REFUSAL_TEXT
    assert str(caught.value) == wanted
    assert state(world) == before
    assert xref_of(world, record) == old
    assert SCOPE_TITLE not in str(xref_of(world, record))


def test_a_scope_stricter_than_its_model_is_fine_for_a_record_as_strict_as_it(
    world: World, tmp_path: Path
) -> None:
    """The refusal compares with the record: a restricted record may sit at a restricted scope of
    an internal model (and its text then names the scope, read by the controllers who read both)."""
    with_revision(world, tmp_path, "DOC-0001")
    model = world.stored(title="Plant")  # an external model is for internal records only
    scope = str(
        world.call(
            "dora", "AddScope", model_id=model, title=SCOPE_TITLE,
            storage="stored", document_id=world.secret_doc,
        ).stream_id
    )  # fmt: skip
    corr = CorrWorld(world.db)
    raised = corr.raise_technical()
    corr.set_class(raised.stream_id, "restricted")
    item = str(raised.stream_id)
    attach(world, who="dora", record_id=item, fragment=frag(model, query=f"?s={scope}"))
    values = xref_of(world, item)
    assert values["scope_id"] == scope and SCOPE_TITLE in values["location_text"]
    # the same scope for an internal record is the refusal
    record = a_punch_item(world, model)
    refused(world, attach, ModelsRuleError, who="dora", record_id=record,
            fragment=frag(model, query=f"?s={scope}"))  # fmt: skip


# --- offline and the snapshot seam -----------------------------------------------------------


def test_only_create_from_fragment_may_be_drafted_on_a_site_node() -> None:
    drafted = capture_allowed("models.Viewpoint", "CreateFromFragment", node="site")
    assert (drafted.allowed, drafted.reason) == (True, "draft")
    edit = capture_allowed("models.Viewpoint", "AttachView", node="site")
    assert (edit.allowed, edit.reason) == (False, "not_drafting")


def test_a_snapshot_is_refused_whole_on_create_until_the_slot_exists(world: World) -> None:
    model, _, _ = place(world)
    error = refused(
        world,
        create,
        ModelsRuleError,
        target_command="RaisePunchItem",
        target_args={"subject": "Crack"},
        fragment=frag(model),
        viewpoint=viewpoint(),
        snapshot_upload_id=MISSING,
    )
    assert str(error) == SNAPSHOT_NOT_AVAILABLE


def test_a_snapshot_is_refused_whole_on_attach_until_the_slot_exists(world: World) -> None:
    model, _, _ = place(world)
    record = a_punch_item(world, model)
    error = refused(
        world,
        attach,
        ModelsRuleError,
        record_id=record,
        fragment=frag(model),
        viewpoint=viewpoint(),
        snapshot_upload_id=MISSING,
    )
    assert str(error) == SNAPSHOT_NOT_AVAILABLE
    assert xref_of(world, record)["document_id"] == model


def test_a_snapshot_without_a_viewpoint_is_refused_by_validation() -> None:
    for build in (
        lambda: CreateFromFragment(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            target_command="RaisePunchItem",
            fragment="tlf:1/m/x@~",
            snapshot_upload_id="u1",
        ),
        lambda: AttachView(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            record_id="r1",
            fragment="tlf:1/m/x@~",
            snapshot_upload_id="u1",
        ),
    ):
        with pytest.raises(ValidationError) as caught:
            build()
        assert MSG_SNAPSHOT_NEEDS_VIEWPOINT in str(caught.value)
