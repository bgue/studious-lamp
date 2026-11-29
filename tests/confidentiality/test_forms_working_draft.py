"""V3-FH2 (owner D46, D47): a returned form's working draft stays with its author.

The FH review probe: uma submits FINAL, bea returns it, uma saves SECRET-DRAFT. Before the fix the
draft went into the row's answers and every reader of the Returned form (rob, level 0) read it. Now
the author reads and resumes the working draft; everyone else reads the last submitted answers and
sees ``draft_saves == 0``, as for a form that was submitted once and never redrafted.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.ledger.types import NewEvent
from tl_mod_forms import views

_FORMS_TESTS = str(Path(__file__).resolve().parents[2] / "packages/tl-modules/forms/tests")
if _FORMS_TESTS not in sys.path:
    sys.path.insert(0, _FORMS_TESTS)

from forms_world import SCOPE, World, answer  # noqa: E402


@pytest.fixture
def world(db: Any) -> World:
    w = World(db)
    w.people()
    return w


AUTHOR = cf.Viewer(actor="user:uma", level=0, account="user:uma")
SYSTEM = cf.Viewer(actor="system", level=1, system=True)
STRANGERS = {
    "level-0 person": cf.Viewer(actor="user:rob", level=0, account="user:rob"),
    "higher class": cf.Viewer(actor="user:dora", level=1, account="user:dora"),
    "admin": cf.Viewer(actor="user:ada", level=1, account="user:ada"),
    "agent": cf.Viewer(actor="agent:bot", level=0, account=""),
    "nobody": cf.LOWEST,
}


def returned(world: World) -> tuple[str, str, str]:
    """uma submits FINAL, bea returns it, uma saves SECRET-DRAFT: (id, key, template)."""
    tpl = world.template()
    made = world.submit("uma", tpl, answers=[answer("topic", "FINAL")])
    sub = str(made.stream_id)
    world.call("bea", "ReturnFormSubmission", submission_id=sub, note="Redo it")
    world.save("uma", draft_id=sub, answers=[answer("topic", "SECRET-DRAFT")])
    return sub, str(made.key), tpl


def detail(world: World, ref: str, viewer: cf.Viewer) -> views.SubmissionDetail:
    with open_uow(world.db, readonly=True) as uow:
        got = views.submission_detail(uow.conn(), SCOPE, ref, viewer=viewer)
    assert got is not None
    return got


def listed(world: World, viewer: cf.Viewer) -> list[views.SubmissionRow]:
    with open_uow(world.db, readonly=True) as uow:
        return views.submission_list(uow.conn(), SCOPE, viewer=viewer).rows


def shown(got: views.SubmissionDetail) -> str:
    """What a reader is told of the answers and the draft count, as bytes."""
    return json.dumps([got.answers, got.row.draft_saves], sort_keys=True)


@pytest.mark.parametrize("name", list(STRANGERS))
def test_a_stranger_reads_the_sent_answers_and_no_draft_count(world: World, name: str) -> None:
    sub, key, _ = returned(world)
    control = str(world.submit("uma", world.template(), answers=[answer("topic", "FINAL")]).key)
    for ref in (sub, key):
        got = detail(world, ref, STRANGERS[name])
        assert got.row.state == "Returned"
        assert "SECRET" not in json.dumps(got.answers)
        assert shown(got) == shown(detail(world, control, STRANGERS[name]))
        assert got.row.draft_saves == 0
    row = next(r for r in listed(world, STRANGERS[name]) if r.id == sub)
    assert row.draft_saves == 0
    assert "SECRET" not in json.dumps([r.__dict__ for r in listed(world, STRANGERS[name])])


def test_the_author_resumes_the_working_draft(world: World) -> None:
    sub, key, _ = returned(world)
    got = detail(world, key, AUTHOR)
    assert [a["value"] for a in got.answers] == ["SECRET-DRAFT"]
    assert got.row.draft_saves == 1
    assert next(r for r in listed(world, AUTHOR) if r.id == sub).draft_saves == 1


def test_a_form_never_redrafted_reads_the_same_for_its_author(world: World) -> None:
    key = str(world.submit("uma", world.template(), answers=[answer("topic", "FINAL")]).key)
    got = detail(world, key, AUTHOR)
    assert [a["value"] for a in got.answers] == ["FINAL"]
    assert got.row.draft_saves == 0


def test_the_system_viewer_is_not_the_author(world: World) -> None:
    _, key, _ = returned(world)
    got = detail(world, key, SYSTEM)
    assert [a["value"] for a in got.answers] == ["FINAL"]
    assert got.row.draft_saves == 0


def test_a_second_save_replaces_the_working_draft_only(world: World) -> None:
    sub, key, _ = returned(world)
    world.save("uma", draft_id=sub, answers=[answer("topic", "SECRET-TWO")])
    assert [a["value"] for a in detail(world, key, AUTHOR).answers] == ["SECRET-TWO"]
    assert detail(world, key, AUTHOR).row.draft_saves == 2
    for viewer in STRANGERS.values():
        got = detail(world, key, viewer)
        assert [a["value"] for a in got.answers] == ["FINAL"] and got.row.draft_saves == 0


@pytest.mark.parametrize("who", ["author", *STRANGERS])
def test_resubmit_makes_the_draft_the_sent_answers_for_all(world: World, who: str) -> None:
    sub, key, _ = returned(world)
    world.submit("uma", draft_id=sub, answers=[answer("topic", "SECRET-DRAFT")])
    viewer = AUTHOR if who == "author" else STRANGERS[who]
    got = detail(world, key, viewer)
    assert [a["value"] for a in got.answers] == ["SECRET-DRAFT"]
    assert got.row.state == "Submitted"
    with open_uow(world.db, readonly=True) as uow:
        cell = (
            uow.conn()
            .execute(
                text("SELECT draft_answers_json FROM cur_forms_submission WHERE id = :i"),
                {"i": sub},
            )
            .scalar_one()
        )
    assert cell is None


def test_a_discard_event_restores_the_sent_answers_for_the_author_too(world: World) -> None:
    """The command takes a Draft-state form only; the projector rule is pinned by appending the
    event itself (the ledger keeps the earlier events)."""
    sub, key, _ = returned(world)
    with open_uow(world.db) as uow:
        uow.append(
            stream_id=sub,
            stream_type="forms.Submission",
            scope=SCOPE,
            expected_version=uow.ledger.read_stream(sub)[-1].stream_version,
            events=[NewEvent(event_type="Submission.DraftDiscarded", payload={})],
            actor="user:uma",
            source="test",
            correlation_id="01HZZZZZZZZZZZZZZZZZZZZZZZ",
            causation_id=None,
        )
    for viewer in (AUTHOR, *STRANGERS.values()):
        got = detail(world, key, viewer)
        assert [a["value"] for a in got.answers] == ["FINAL"]


def test_a_never_submitted_draft_is_unchanged(world: World) -> None:
    sub = str(world.save("uma", world.template(), answers=[answer("topic", "FIRST")]).stream_id)
    world.save("uma", draft_id=sub, answers=[answer("topic", "SECOND")])
    got = detail(world, sub, AUTHOR)
    assert [a["value"] for a in got.answers] == ["SECOND"] and got.row.draft_saves == 2
    with open_uow(world.db, readonly=True) as uow:
        for viewer in STRANGERS.values():
            assert views.submission_detail(uow.conn(), SCOPE, sub, viewer=viewer) is None
