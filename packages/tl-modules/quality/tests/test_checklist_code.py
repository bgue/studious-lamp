"""A checklist has a code (P2-QUAL G3): set and kept, edited in Draft only, one live lineage of a
project per code, and read back from a ledger whose events carry none."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from tl_adapters.db import open_uow, rebuild_projections
from tl_mod_quality import insp_views
from tl_mod_quality.commands import CreateChecklist, EditChecklist
from tl_mod_quality.errors import ChecklistRuleError, ChecklistStateError
from tl_mod_quality.handlers import checklist as handlers
from tl_testkit.quality.insp_world import InspWorld

SCOPE = "project:P123"
TAKEN = handlers.MSG_CODE_TAKEN + "hold"


def code_of(world: InspWorld, item: str) -> Any:
    return world.checklist_row(item)["code"]


def make(world: InspWorld, *, publish: bool = True, **more: Any) -> str:
    return world.checklist(publish=publish, **more)


def revise(world: InspWorld, item: str) -> str:
    return str(world.call("sue", "ReviseChecklist", checklist=item).stream_id)


def refused(world: InspWorld, who: str, name: str, **fields: Any) -> None:
    events = world.scalar("SELECT COUNT(*) FROM events")
    with pytest.raises(ChecklistRuleError) as caught:
        world.call(who, name, **fields)
    assert str(caught.value) == TAKEN
    assert world.scalar("SELECT COUNT(*) FROM events") == events


def unchecked(world: InspWorld, monkeypatch: pytest.MonkeyPatch, **more: Any) -> str:
    """A Draft whose code was never compared, as when two writers race."""
    with monkeypatch.context() as patch:
        patch.setattr(handlers, "require_free_code", lambda *a, **k: None)
        return make(world, publish=False, **more)


@pytest.mark.parametrize("bad", ["", "Hold", "1hold", "a b", "=a", "a" * 41, "hold\n"])
def test_the_command_takes_only_a_route_code(bad: str) -> None:
    base: dict[str, Any] = {"actor": "user:uma", "source": "t", "scope": SCOPE}
    with pytest.raises(ValidationError):
        CreateChecklist(**base, title="x", code=bad)
    with pytest.raises(ValidationError):
        EditChecklist(**base, checklist="x", code=bad)


def test_a_code_is_set_read_back_and_kept_by_a_revision(insp: InspWorld) -> None:
    item = make(insp, code="hold")
    newer = revise(insp, item)
    assert (code_of(insp, item), code_of(insp, newer)) == ("hold", "hold")
    with open_uow(insp.db, readonly=True) as uow:
        page = insp_views.checklist_list(uow.conn(), SCOPE)
        key = page.rows[0].key
        found = insp_views.checklist_detail(uow.conn(), SCOPE, key)
    assert [r.code for r in page.rows] == ["hold", "hold"]
    assert found is not None and found.row.code == "hold"


def test_a_draft_sets_changes_and_clears_its_code(insp: InspWorld) -> None:
    item = make(insp, publish=False)
    assert code_of(insp, item) is None
    for wanted in ("hold", "other", None):
        insp.call("uma", "EditChecklist", checklist=item, code=wanted)
        assert code_of(insp, item) == wanted


def test_a_published_checklist_keeps_its_code(insp: InspWorld) -> None:
    item = make(insp, code="hold")
    with pytest.raises(ChecklistStateError):
        insp.call("uma", "EditChecklist", checklist=item, code="other")
    assert code_of(insp, item) == "hold"


def test_a_revision_may_change_its_code_and_frees_the_old_one_on_publish(
    insp: InspWorld,
) -> None:
    item = make(insp, code="hold")
    newer = revise(insp, item)
    insp.call("uma", "EditChecklist", checklist=newer, code="other")
    refused(insp, "uma", "CreateChecklist", title="x", code="hold")
    insp.call("sue", "PublishChecklist", checklist=newer)
    assert code_of(insp, make(insp, code="hold")) == "hold"


def test_a_revision_of_a_revision_keeps_the_code_along_the_whole_chain(insp: InspWorld) -> None:
    item = make(insp, code="hold")
    second = revise(insp, item)
    insp.call("sue", "PublishChecklist", checklist=second)
    third = revise(insp, second)
    insp.call("uma", "EditChecklist", checklist=third, title="Third")
    insp.call("sue", "PublishChecklist", checklist=third)
    assert code_of(insp, third) == "hold"


def test_create_and_edit_refuse_a_code_another_lineage_holds(insp: InspWorld) -> None:
    make(insp, publish=False, code="hold")  # a Draft holds its code too
    refused(insp, "uma", "CreateChecklist", title="x", code="hold")
    other = make(insp, publish=False)
    refused(insp, "uma", "EditChecklist", checklist=other, code="hold")


def test_publish_checks_again(insp: InspWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    make(insp, publish=False, code="hold")
    second = unchecked(insp, monkeypatch, code="hold")
    refused(insp, "sue", "PublishChecklist", checklist=second)


def test_revise_checks(insp: InspWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    item = make(insp, code="hold")
    with monkeypatch.context() as patch:
        patch.setattr(handlers, "require_free_code", lambda *a, **k: None)
        make(insp, code="hold")
    refused(insp, "sue", "ReviseChecklist", checklist=item)


def test_retiring_frees_the_code(insp: InspWorld) -> None:
    item = make(insp, code="hold")
    insp.call("sue", "RetireChecklist", checklist=item)
    assert code_of(insp, make(insp, code="hold")) == "hold"


def test_events_without_a_code_replay_and_rebuild_as_live(
    insp: InspWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    whole = handlers._created

    def without(*args: Any) -> dict[str, object]:
        return {k: v for k, v in whole(*args).items() if k != "code"}

    with monkeypatch.context() as patch:
        patch.setattr(handlers, "_created", without)
        old = make(insp, publish=False)
    coded = make(insp, code="hold")
    edited = make(insp, publish=False)
    insp.call("uma", "EditChecklist", checklist=edited, code="other")
    stored = insp.scalar(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Checklist.Created'",
        i=old,
    )
    assert '"code"' not in str(stored) and "'code'" not in str(stored)
    before = [insp.checklist_row(i) for i in (old, coded, edited)]
    assert [r["code"] for r in before] == [None, "hold", "other"]
    rebuild_projections(insp.db)
    assert [insp.checklist_row(i) for i in (old, coded, edited)] == before


def test_the_code_is_free_in_another_project(insp: InspWorld) -> None:
    make(insp, code="hold")
    with open_uow(insp.db, readonly=True) as uow:
        handlers.require_free_code(uow, "project:P999", "hold")
        with pytest.raises(ChecklistRuleError):
            handlers.require_free_code(uow, SCOPE, "hold")
