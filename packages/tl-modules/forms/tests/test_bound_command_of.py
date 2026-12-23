"""``bound.command_of``: the typed command a form sends and the checks before it, run by nobody
(P2-SITEFORMS S7). A channel runs the command through its own gated door; the checks and their
order are those of ``record`` (the word, availability, the answers)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_mod_forms import bound
from tl_mod_forms.errors import FormAnswersError, FormStateError
from tl_testkit.permits.permit_world import SCOPE, World

sys.path.insert(0, str(Path(__file__).parent))

from test_bound_stages import NOTE, events, pw, send  # noqa: E402

__all__ = ["pw"]


# --- command_of (P2-SITEFORMS S7): the command and its checks, run by nobody ---


def built(pw: World, who: str, permit: str, answers: list[dict[str, Any]], stage: str) -> Any:
    with open_uow(pw.db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
        binding = bound.binding_of(uow.conn(), permit, now=pw.at, viewer=viewer, stage=stage)
        assert binding is not None
        return bound.command_of(
            uow.conn(),
            binding,
            answers,
            actor=f"user:{who}",
            scope=SCOPE,
            source="chan",
            viewer=viewer,
        )


def test_command_of_builds_the_command_record_would_run_and_writes_nothing(pw: World) -> None:
    permit = pw.active()
    before = pw.count()
    command = built(pw, "uma", permit, NOTE, "sign_on")
    assert type(command).__name__ == "SignOnPermit" and command.actor == "user:uma"
    assert command.source == "chan" and command.answers == NOTE  # type: ignore[attr-defined]
    assert pw.count() == before and events(pw, permit, "Permit.SignedOn") == []
    send(pw, "uma", permit, NOTE, stage="sign_on")
    [event] = events(pw, permit, "Permit.SignedOn")  # record sent the same answers and pin
    assert event["answers"] == command.answers and event["form_pin"] == command.form_pin  # type: ignore[attr-defined]


def test_command_of_refuses_in_the_order_record_does(pw: World) -> None:
    active = pw.active()
    with open_uow(pw.db) as uow:  # the word first, whatever the permit or the answers
        viewer = cf.viewer_for_actor(uow.conn(), "user:vera")
        binding = bound.binding_of(uow.conn(), active, now=pw.at, viewer=viewer, stage="sign_on")
        assert binding is not None
        with pytest.raises(ForbiddenError):
            bound.command_of(
                uow.conn(), binding, [], actor="user:vera", scope=SCOPE, source="c", viewer=viewer
            )
    with pytest.raises(FormAnswersError):  # then the answers (the hand-back needs its note)
        built(pw, "rob", active, [], "hand_back")
    send(pw, "uma", active, NOTE, stage="sign_on")
    with open_uow(pw.db) as uow:  # availability comes before the answers
        viewer = cf.viewer_for_actor(uow.conn(), "user:uma")
        binding = bound.binding_of(uow.conn(), active, now=pw.at, viewer=viewer, stage="sign_on")
        assert binding is not None and not binding.available
        with pytest.raises(FormStateError):
            bound.command_of(
                uow.conn(), binding, NOTE, actor="user:uma", scope=SCOPE, source="c", viewer=viewer
            )
