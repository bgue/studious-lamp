"""Which permits a ``HALT`` names: key or area, exact after folding, read as the sender (S6b)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.auth.module_roles import holds_word  # noqa: E402
from tl_core.channels.notify.templates import HALT_NONE, render  # noqa: E402
from tl_core.channels.stopwork import PermitRef, plan, resolve_target  # noqa: E402
from tl_core.integration.actor_access import viewer_of  # noqa: E402
from tl_testkit.channels.stopwork_world import (  # noqa: E402, I001
    AREA,
    Field,
    chat,
    clock,
    db,
    field,
    sms,
)

__all__ = ["chat", "clock", "db", "field", "sms"]


def resolved(field: Field, actor: str, typed: str) -> list[PermitRef]:
    with open_uow(field.lab.db, readonly=True) as uow:
        return resolve_target(uow.conn(), viewer_of(uow.conn(), actor), typed)


def ids(found: list[PermitRef]) -> list[str]:
    return [p.id for p in found]


def test_a_key_and_an_area_both_resolve(field: Field) -> None:
    one, two = field.permit(), field.permit()
    other = field.permit(area="north yard")
    assert ids(resolved(field, "user:uma", field.key(one))) == [one]
    assert sorted(ids(resolved(field, "user:uma", AREA))) == sorted([one, two])
    assert ids(resolved(field, "user:uma", "north yard")) == [other]
    ref = resolved(field, "user:uma", field.key(one))[0]
    assert (ref.key, ref.scope) == (field.key(one), "project:P123")


@pytest.mark.parametrize(
    "typed",
    [
        "CRANE ZONE B",  # the parse hands the target in upper case
        "crane zone b",
        "  Crane   Zone\tB ",
        "Ｃｒａｎｅ　ｚｏｎｅ　Ｂ",  # full-width spelling that folds equal
    ],
)
def test_an_area_matches_exactly_after_folding(field: Field, typed: str) -> None:
    permit = field.permit()
    assert ids(resolved(field, "user:uma", typed)) == [permit]


@pytest.mark.parametrize(
    "typed",
    [
        "crane zone",
        "crane",
        "zone b",
        "crane zone bb",
        "crane z b",
        "cranes zone b",
        "b",
        "crane zone B.",  # an edge mark is part of the words
        "cräne zone b",  # an accent is part of the words
    ],
)
def test_a_prefix_a_part_or_a_nickname_never_matches(field: Field, typed: str) -> None:
    field.permit()
    assert resolved(field, "user:uma", typed) == []


def test_an_accented_area_matches_its_own_spelling_only(field: Field) -> None:
    permit = field.permit(area="Zone sécurisée")
    assert ids(resolved(field, "user:uma", "zone sécurisée")) == [permit]
    assert ids(resolved(field, "user:uma", "ZONE SÉCURISÉE")) == [permit]
    assert resolved(field, "user:uma", "ZONE SECURISEE") == []


def test_two_areas_that_differ_only_by_an_accent_or_an_edge_mark_are_not_both_matched(
    field: Field,
) -> None:
    plain, accented = field.permit(area="Zone securisee"), field.permit(area="Zone sécurisée")
    dotted, bare = field.permit(area="Yard 2."), field.permit(area="Yard 2")
    assert ids(resolved(field, "user:uma", "zone securisee")) == [plain]
    assert ids(resolved(field, "user:uma", "zone sécurisée")) == [accented]
    assert ids(resolved(field, "user:uma", "yard 2.")) == [dotted]
    assert ids(resolved(field, "user:uma", "yard 2")) == [bare]


def test_a_blank_or_a_control_only_text_names_nothing(field: Field) -> None:
    field.permit()
    for typed in ("", "   ", "\x00\x07", "\ud800", "\u202e"):
        assert resolved(field, "user:uma", typed) == []


def test_a_lone_surrogate_is_cleaned_before_the_database_is_asked(field: Field) -> None:
    permit = field.permit()
    assert ids(resolved(field, "user:uma", "crane zone B\ud800")) == [permit]


def test_only_active_or_lapsed_permits_count(field: Field) -> None:
    active = field.permit()
    approved = field.lab.world.approved(area=AREA)  # Approved, not issued
    suspended = field.permit()
    field.lab.world.call("sue", "SuspendPermit", permit=suspended, reason="t")
    requested = field.lab.world.request(area=AREA)
    assert ids(resolved(field, "user:uma", AREA)) == [active]
    assert {field.state(approved), field.state(requested)} == {"Approved", "Requested"}


def test_a_key_of_a_permit_that_is_not_active_names_nothing(field: Field) -> None:
    suspended = field.permit()
    field.lab.world.call("sue", "SuspendPermit", permit=suspended, reason="t")
    assert resolved(field, "user:uma", field.key(suspended)) == []


def test_a_permit_that_is_not_a_permit_record_is_never_named(field: Field) -> None:
    field.permit()
    iwp = field.lab.world.record("awp.IWP", "IWP-1")
    key = field.key(iwp)
    assert resolved(field, "user:uma", key) == []


def test_an_area_is_matched_across_every_project_the_sender_may_read(field: Field) -> None:
    here = field.permit()
    with open_uow(field.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET scope = 'project:P999' WHERE id = :i"),
            {"i": here},
        )
    # P999 has no permits grant for uma's roles: the word is held per project by role level, and
    # a `user` holds `read` everywhere: the permit is still named, in its own scope
    (ref,) = resolved(field, "user:uma", AREA)
    assert ref.scope == "project:P999"


def test_a_sender_with_no_account_or_a_disabled_one_names_nothing(field: Field) -> None:
    field.permit()
    assert resolved(field, "user:ghost", AREA) == []
    assert resolved(field, "svc:test", AREA) == []
    assert resolved(field, "", AREA) == []


def test_a_sender_without_the_view_word_in_the_project_names_nothing(
    field: Field, monkeypatch: pytest.MonkeyPatch
) -> None:
    field.permit()
    seen: list[str] = []

    def holds(conn: Any, holder: Any, *, scope: str, module: str, word: str) -> bool:
        seen.append(f"{module}:{word}:{scope}")
        return False

    monkeypatch.setattr("tl_core.channels.stopwork.plan.holds_word", holds)
    assert resolved(field, "user:uma", AREA) == []
    assert seen == ["permits:read:project:P123"]


def test_too_many_permits_is_refused_not_cut(field: Field, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(plan, "MAX_PERMITS", 2)
    for _ in range(3):
        field.permit()
    with pytest.raises(plan.TooManyPermits):
        resolved(field, "user:uma", AREA)


# --- hidden equals missing -------------------------------------------------------------------


def test_a_permit_the_sender_cannot_read_is_omitted_like_a_missing_key(field: Field) -> None:
    secret = field.hidden_permit()
    key = field.key(secret)
    visible = field.permit()
    for reader in ("user:uma", "user:vera", "user:ghost"):
        assert resolved(field, reader, key) == resolved(field, reader, "P123-PTW-9999") == []
        assert resolved(field, reader, "secret area") == resolved(field, reader, "nowhere") == []
        assert ids(resolved(field, reader, AREA)) in ([visible], [])
    assert ids(resolved(field, "user:dora", "secret area")) == [secret]  # the positive control
    assert ids(resolved(field, "user:dora", key)) == [secret]


@pytest.mark.parametrize("who,sender", [("uma", "+14165550101"), ("vera", "+14165550107")])
def test_a_hidden_permit_gets_the_same_line_the_same_counts_and_no_recipient_as_a_missing_one(
    field: Field, who: str, sender: str
) -> None:
    field.hidden_permit()
    if who == "vera":
        field.lab.bind("vera", field.lab.sms, "+1 416 555 0107")
    seen: list[Any] = []
    for typed in ("secret area", "nowhere at all"):
        field.clear()
        before = (field.count("events"), field.count("ch_notice"), field.count("ch_session"))
        field.text(f"HALT {typed}", sender=sender)
        after = (field.count("events"), field.count("ch_notice"), field.count("ch_session"))
        lines = [m for m in field.bodies(field.lab.sms)]
        seen.append(
            (lines, [len(x) for x in lines], [a - b for a, b in zip(after, before, strict=True)])
        )
    assert seen[0] == seen[1]
    assert field.safety() == [] and field.lab.feed() == []


# --- a plan the sender could never confirm tells no one --------------------------------------


@pytest.mark.parametrize("path", ["area", "key"])
def test_a_sender_who_can_view_but_not_suspend_gets_the_answer_of_a_missing_key(
    field: Field, path: str
) -> None:
    permit = field.permit()
    field.lab.bind("vera", field.lab.sms, "+1 416 555 0107")  # a viewer: reads, may not suspend
    assert ids(resolved(field, "user:vera", AREA)) == []
    assert ids(resolved(field, "user:uma", AREA)) == [permit]  # the control: the same permit
    seen: list[Any] = []
    for typed in (AREA if path == "area" else field.key(permit), "north yard"):
        field.clear()
        before = (field.count("events"), field.count("ch_notice"), field.count("ch_session"))
        field.text(f"HALT {typed}", sender="+14165550107")
        after = (field.count("events"), field.count("ch_notice"), field.count("ch_session"))
        lines = field.bodies(field.lab.sms)
        seen.append((lines, [a - b for a, b in zip(after, before, strict=True)]))
    assert seen[0] == seen[1] and seen[0][0] == [render(HALT_NONE)]
    assert field.count("ch_session") == 0  # no plan row, for anyone
    assert field.safety() == [] and field.lab.chat.outbox == [] and field.lab.feed() == []


def test_the_suspend_word_is_asked_in_the_permits_project_of_each_permit(
    field: Field, monkeypatch: pytest.MonkeyPatch
) -> None:
    field.permit()
    seen: list[str] = []
    real = holds_word

    def holds(conn: Any, holder: Any, *, scope: str, module: str, word: str) -> bool:
        seen.append(f"{module}:{word}:{scope}")
        return real(conn, holder, scope=scope, module=module, word=word)

    monkeypatch.setattr("tl_core.channels.stopwork.plan.holds_word", holds)
    assert len(resolved(field, "user:uma", AREA)) == 1
    assert seen == ["permits:read:project:P123", "permits:user:project:P123"]
