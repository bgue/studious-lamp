"""The issue register (P2-QUAL Q2): what an open issue takes, what it offers, its lists, and what
the lowest reader learns of a restricted record. The world and the walk of a traveler are those of
``test_issue_commands``."""

from __future__ import annotations

import hashlib
import io
import json
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from test_issue_commands import finish, raise_issue, row, schema_dir
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_adapters.objectstore import FsObjectStore
from tl_api.routes import registers as register_routes
from tl_core import confidentiality as cf
from tl_core.actions import allowed_actions
from tl_core.auth.module_roles import holder_for_actor
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.kit import reads, registry
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError, UnsupportedRecordTypeError
from tl_core.services.link_queries import links_of
from tl_core.services.links import AddLink, handle_add_link
from tl_core.util import new_ulid
from tl_mod_assign.testing import RtWorld
from tl_mod_quality.guards import MSG_ISSUE_NOT_OPEN
from tl_mod_quality.module import spec
from tl_schema.kit.ir import RecordIR
from tl_testkit.quality.punch_world import SCOPE

__all__ = ["schema_dir"]  # the fixture of the test routes, used by ``world``

LOWEST_READER, CLEARED = "uma", "dora"


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    made.person(CLEARED, ("user", "document_controller"))
    made.grant(CLEARED, "quality", "superuser")
    return made


def issues() -> RecordIR:
    register = registry.find_register("issues")
    assert register is not None
    return register.record


def link(world: RtWorld, who: str, from_id: str, to_id: str) -> Any:
    cmd = AddLink(
        actor=f"user:{who}",
        source="test",
        scope=SCOPE,
        from_id=from_id,
        to_id=to_id,
        relation="requires",
    )
    with open_uow(world.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            return handle_add_link(uow, cmd)


class Files:
    """An upload onto a record, in its two halves, as one person."""

    def __init__(self, world: RtWorld, tmp_path: Path) -> None:
        self.world = world
        self.service = FileService(
            FsObjectStore(tmp_path / "objects", secret=b"s"), secret=b"test-secret"
        )

    def register(self, record_id: str, body: bytes) -> Any:
        cmd = RegisterUpload(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            record_id=record_id,
            filename="note.txt",
            content_type="text/plain",
            size=len(body),
            sha256=hashlib.sha256(body).hexdigest(),
        )
        with open_uow(self.world.db) as uow:
            return self.service.register_upload(uow, cmd)

    def complete(self, ticket: Any, body: bytes) -> Any:
        cmd = CompleteUpload(
            actor="user:uma", source="test", scope=SCOPE, upload_id=ticket.upload_id
        )
        with open_uow(self.world.db) as uow:
            return self.service.complete_upload(uow, cmd, io.BytesIO(body))


def test_an_open_issue_takes_a_link_and_a_file_and_a_closed_one_neither(
    world: RtWorld, tmp_path: Path
) -> None:
    files = Files(world, tmp_path)
    issue = raise_issue(world)
    other = world.record("awp.IWP", "I-1")
    link(world, "uma", issue, other)
    files.complete(files.register(issue, b"first"), b"first")
    assert [r["to_id"] for r in world.links_from(issue)] == [other]
    assert world.count("cur_files") == 1
    announced = files.register(issue, b"second")  # announced while the issue is Open

    finish(world, issue)
    assert row(world, issue)["issue_status"] == "Closed"
    later = world.record("awp.IWP", "I-2")
    before = (world.count(), world.count("cur_links"), world.count("cur_files"))
    for run in (
        lambda: link(world, "uma", issue, later),
        lambda: files.register(issue, b"third"),
        lambda: files.complete(announced, b"second"),
    ):
        with pytest.raises(UnsupportedRecordTypeError) as caught:
            run()
        assert str(caught.value) == MSG_ISSUE_NOT_OPEN
    assert (world.count(), world.count("cur_links"), world.count("cur_files")) == before


def test_an_issue_takes_no_property_value_and_no_void_record(world: RtWorld) -> None:
    allowed = spec().generic_commands["quality.Issue"]
    assert {"AddLink", "AttachFile", "RetractLink"} <= allowed
    assert not {"SetPsetValues", "VoidRecord", "UpdateRecord", "TransitionWorkflow"} & allowed
    assert {key for key in spec().generic_guards if key[0] == "quality.Issue"} == {
        ("quality.Issue", command) for command in allowed
    }


def test_a_link_to_a_hidden_record_answers_as_one_to_a_missing_id(world: RtWorld) -> None:
    issue = raise_issue(world)
    secret = world.hidden_record()
    before = world.count()
    said: list[str] = []
    for target in (secret, new_ulid()):
        with pytest.raises(RecordNotFoundError) as caught:
            link(world, LOWEST_READER, issue, target)
        said.append(str(caught.value).replace(target, "X"))
    assert said[0] == said[1]
    assert world.count() == before


def test_a_hidden_record_off_the_picker_list_is_raised_against_as_a_missing_id(
    world: RtWorld,
) -> None:
    """The handler takes types off the list, so the suite's wrong-type leg is exempt: what holds
    for them is that a hidden one says nothing."""
    secret = world.hidden_record()  # a correspondence item, not on the list
    punch = str(world.call(CLEARED, "RaisePunchItem", subject="x", from_record_id=secret).stream_id)
    before = world.count()
    for hidden in (secret, punch):
        said: list[str] = []
        for target in (hidden, new_ulid()):
            with pytest.raises(RecordNotFoundError) as caught:
                raise_issue(world, who=LOWEST_READER, about_id=target)
            said.append(str(caught.value).replace(target, "X"))
        assert said[0] == said[1]
    assert world.count() == before


# --- what the lowest reader reads ---------------------------------------------------------------


def surfaces(world: RtWorld, who: str, issue: str | None = None) -> dict[str, str]:
    """Every read of the register (and of ``issue``) as ``who``, each as one text."""
    record = issues()
    today = date.today().isoformat()
    found: dict[str, str] = {}
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{who}")
        holder = holder_for_actor(conn, f"user:{who}")
        with cf.use_viewer(viewer):
            for name in ("all", "open"):
                page = reads.list_register(
                    conn, record, SCOPE, today=today, list_name=name, limit=500, viewer=viewer
                )
                found[f"list {name}"] = json.dumps([page.total, page.rows], default=str)
                found[f"export {name}"] = register_routes.export_text(
                    conn,
                    holder,
                    SCOPE,
                    "issues",
                    fmt="csv",
                    list_name=name,
                    filters=(),
                    viewer=viewer,
                )
            picker = next(c for c in spec().kit.commands if c.name == "RaiseIssue")  # type: ignore[union-attr]
            about = next(i for i in picker.inputs if i.name == "about_id")
            options = reads.record_options(
                conn, about, SCOPE, types=about.record_types, limit=500, viewer=viewer
            )
            found["picker"] = json.dumps(sorted((o.id, o.key, o.title) for o in options))
            if issue is not None:
                key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=issue))
                detail = reads.read_register(
                    conn,
                    spec().kit,  # type: ignore[arg-type]
                    record,
                    SCOPE,
                    key,
                    viewer=viewer,
                )
                assert detail is not None
                found["detail"] = json.dumps([detail.row, detail.children], default=str)
                found["links"] = json.dumps(
                    [view.model_dump(mode="json") for view in links_of(uow, issue)]
                )
                found["history"] = json.dumps(
                    [
                        [e.event_type, e.payload, e.intent]
                        for e in queries.record_history(uow, issue)
                    ],
                    default=str,
                )
    return found


def test_a_link_to_a_restricted_record_says_nothing_of_it_to_the_lowest_reader(
    world: RtWorld,
) -> None:
    issue = raise_issue(world, about_id=world.record("awp.IWP", "I-1"))
    secret = world.hidden_record()
    values = world.rows(
        "SELECT key, title, description FROM cur_core_record WHERE id = :i", i=secret
    )[0]
    hidden = [secret, *(str(v) for v in values.values() if v), "Someone"]
    link(world, CLEARED, issue, secret)

    cleared = surfaces(world, CLEARED, issue)
    assert values["key"] in cleared["links"] and "Secret" in cleared["links"]
    for name, said in surfaces(world, LOWEST_READER, issue).items():
        assert not [v for v in hidden if v in said], name


def test_under_a_restricted_root_the_register_reads_as_if_the_issue_never_was(
    world: RtWorld,
) -> None:
    shown = raise_issue(world, about_id=world.record("awp.IWP", "I-1"))
    before = surfaces(world, LOWEST_READER, shown)
    secret = world.hidden_record()
    secret_key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=secret))
    unseen = raise_issue(world, who=CLEARED, about_id=secret, title="Unseen", due_on="2026-01-01")
    assert surfaces(world, LOWEST_READER, shown) == before
    cleared = surfaces(world, CLEARED)
    assert "Unseen" in cleared["list all"] and unseen in cleared["picker"]

    record = issues()
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{LOWEST_READER}")
        with cf.use_viewer(viewer):
            for filters in ({"about_key": secret_key}, {"overdue": "true"}):
                page = reads.list_register(
                    uow.conn(),
                    record,
                    SCOPE,
                    today=date.today().isoformat(),
                    filters=filters,
                    viewer=viewer,
                )
                assert (page.total, page.rows) == (0, []), filters


# --- offers, lists ------------------------------------------------------------------------------


def offered(world: RtWorld, who: str, issue: str) -> list[tuple[str, str]]:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{who}")):
            found = allowed_actions(
                uow,
                issue,
                actor=f"user:{who}",
                holds=lambda level: False,
                holder=holder_for_actor(conn, f"user:{who}"),
            )
    return [(o.command, o.label) for o in found.actions]


def test_an_open_issue_offers_edit_to_a_user_and_a_closed_one_nothing(world: RtWorld) -> None:
    issue = raise_issue(world)
    assert offered(world, "uma", issue) == [
        ("EditIssue", "Edit"),
        ("RecordIssueStep", "Record step"),
    ]
    assert offered(world, "vera", issue) == []
    world.call("uma", "EditIssue", issue=issue, area="A1")  # what is offered is taken
    finish(world, issue)
    assert offered(world, "uma", issue) == []
    assert offered(world, "con", issue) == []


def keys(world: RtWorld, list_name: str = "all", **filters: str) -> list[str]:
    record = issues()
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:uma")
        with cf.use_viewer(viewer):
            page = reads.list_register(
                uow.conn(),
                record,
                SCOPE,
                today=date.today().isoformat(),
                list_name=list_name,
                filters=filters,
                viewer=viewer,
            )
    return [str(r["id"]) for r in page.rows]


def test_overdue_is_an_open_issue_due_before_today_and_open_omits_closed(world: RtWorld) -> None:
    today = date.today()
    day = {n: (today + timedelta(days=n)).isoformat() for n in (-1, 0, 1)}
    late = raise_issue(world, due_on=day[-1])
    due = raise_issue(world, due_on=day[0])
    soon = raise_issue(world, due_on=day[1])
    closed = raise_issue(world, due_on=day[-1])
    undated = raise_issue(world)
    finish(world, closed)
    assert keys(world, overdue="true") == [late]
    assert set(keys(world)) == {late, due, soon, closed, undated}
    found = keys(world, "open")
    assert closed not in found
    # by due date, then by key; where no date is, the database's place for it is not the rule
    assert [i for i in found if i != undated] == [late, due, soon]
    assert undated in found
