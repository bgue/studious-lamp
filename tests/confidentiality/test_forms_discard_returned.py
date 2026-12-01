"""V3-FD (owner D49): the author discards the working draft of a returned form.

uma submits FINAL, bea returns it, uma saves SECRET-DRAFT. Five readers (the author and four others)
try DiscardFormDraft: only the author's takes, and it clears the working draft, never the sent
answers or the state. Everyone else is refused as for a form that is not there. The server also
says who the author is (``is_author``) on the read the form runner uses.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.services.errors import RecordNotFoundError
from tl_mod_forms import views
from tl_mod_forms.errors import FormStateError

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
OTHERS = {
    "rob": cf.Viewer(actor="user:rob", level=0, account="user:rob"),
    "dora": cf.Viewer(actor="user:dora", level=1, account="user:dora"),
    "ada": cf.Viewer(actor="user:ada", level=1, account="user:ada"),
    "agent": cf.Viewer(actor="agent:bot", level=0, account=""),
    "nobody": cf.LOWEST,
}
SYSTEM = cf.Viewer(actor="system", level=1, system=True)


def returned(world: World, *, draft: bool = True) -> tuple[str, str]:
    tpl = world.template()
    made = world.submit("uma", tpl, answers=[answer("topic", "FINAL")])
    sub = str(made.stream_id)
    world.call("bea", "ReturnFormSubmission", submission_id=sub, note="Redo it")
    if draft:
        world.save("uma", draft_id=sub, answers=[answer("topic", "SECRET-DRAFT")])
    return sub, str(made.key)


def detail(world: World, ref: str, viewer: cf.Viewer) -> views.SubmissionDetail:
    with open_uow(world.db, readonly=True) as uow:
        got = views.submission_detail(uow.conn(), SCOPE, ref, viewer=viewer)
    assert got is not None
    return got


def values(got: views.SubmissionDetail) -> list[Any]:
    return [a["value"] for a in got.answers]


def refusal(world: World, who: str, sub: str) -> str:
    with pytest.raises((RecordNotFoundError, FormStateError)) as caught:
        world.call(who, "DiscardFormDraft", submission_id=sub)
    return f"{type(caught.value).__name__}: {caught.value}"


def test_the_author_discards_the_working_draft_and_reads_the_sent_answers(world: World) -> None:
    sub, key = returned(world)
    assert values(detail(world, key, AUTHOR)) == ["SECRET-DRAFT"]
    version = world.version(sub)
    result = world.call("uma", "DiscardFormDraft", submission_id=sub)
    assert result.version == version + 1 == world.version(sub)
    assert world.state(sub) == "Returned"
    got = detail(world, key, AUTHOR)
    assert values(got) == ["FINAL"] and got.row.state == "Returned"
    assert world.submission(sub)["draft_answers_json"] is None
    for viewer in OTHERS.values():
        assert values(detail(world, key, viewer)) == ["FINAL"]


def test_after_a_discard_the_author_can_save_again_and_submit(world: World) -> None:
    sub, key = returned(world)
    world.call("uma", "DiscardFormDraft", submission_id=sub)
    world.save("uma", draft_id=sub, answers=[answer("topic", "AGAIN")])
    assert values(detail(world, key, AUTHOR)) == ["AGAIN"]
    world.submit("uma", draft_id=sub, answers=[answer("topic", "AGAIN")])
    assert world.state(sub) == "Submitted"


@pytest.mark.parametrize("who", ["rob", "dora", "ada", "bea"])
def test_only_the_author_can_discard(world: World, who: str) -> None:
    sub, key = returned(world)
    before = world.version(sub)
    refusal(world, who, sub)
    assert world.version(sub) == before
    assert values(detail(world, key, AUTHOR)) == ["SECRET-DRAFT"]


@pytest.mark.parametrize("who", ["rob", "dora", "ada", "bea"])
def test_a_non_author_is_refused_as_for_a_form_that_is_not_there(world: World, who: str) -> None:
    sub, _ = returned(world)
    plain, _ = returned(world, draft=False)
    missing = refusal(world, who, "01J000000000000000000000")
    assert refusal(world, who, sub) == missing
    assert refusal(world, who, plain) == missing
    assert "SECRET" not in missing


def test_a_returned_form_with_no_working_draft_refuses_as_today(world: World) -> None:
    sub, _ = returned(world, draft=False)
    with pytest.raises(FormStateError, match="Returned does not take DiscardFormDraft"):
        world.call("uma", "DiscardFormDraft", submission_id=sub)
    assert world.state(sub) == "Returned"


def test_a_discard_twice_refuses_the_second(world: World) -> None:
    sub, _ = returned(world)
    world.call("uma", "DiscardFormDraft", submission_id=sub)
    with pytest.raises(FormStateError):
        world.call("uma", "DiscardFormDraft", submission_id=sub)


def test_a_submitted_form_with_a_working_draft_is_not_taken(world: World) -> None:
    """Only Draft and Returned take it; a Submitted form does not."""
    tpl = world.template()
    sub = str(world.submit("uma", tpl, answers=[answer("topic", "FINAL")]).stream_id)
    with pytest.raises(FormStateError):
        world.call("uma", "DiscardFormDraft", submission_id=sub)


def test_a_draft_state_form_is_discarded_as_before(world: World) -> None:
    sub = str(world.save("uma", world.template(), answers=[answer("topic", "X")]).stream_id)
    world.call("uma", "DiscardFormDraft", submission_id=sub)
    assert world.state(sub) == "Discarded"


def test_is_author_is_true_for_the_author_alone(world: World) -> None:
    sub, key = returned(world)
    for ref in (sub, key):
        assert detail(world, ref, AUTHOR).is_author is True
        for name, viewer in OTHERS.items():
            assert detail(world, ref, viewer).is_author is False, name
        assert detail(world, ref, SYSTEM).is_author is False


def test_has_working_draft_is_true_for_the_author_alone_and_only_while_one_is_kept(
    world: World,
) -> None:
    sub, key = returned(world)
    assert detail(world, key, AUTHOR).has_working_draft is True
    for viewer in (*OTHERS.values(), SYSTEM):
        assert detail(world, key, viewer).has_working_draft is False
    world.call("uma", "DiscardFormDraft", submission_id=sub)
    assert detail(world, key, AUTHOR).has_working_draft is False
    plain, plain_key = returned(world, draft=False)
    assert detail(world, plain_key, AUTHOR).has_working_draft is False
