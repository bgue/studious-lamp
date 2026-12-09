"""``pane_visible`` and ``navigation_visible`` over the real setting tables (P2-VP2-S2).

Run on both adapters (``just gate-pg``): the pane decision reads settings through the resolver.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core.services.errors import (
    InvalidSettingValueError,
    SettingLockedError,
    SettingScopeError,
)
from tl_core.settings import lock_setting, permission, reset_setting, resolver, service, set_setting
from tl_core.settings.registry import get_definition
from tl_core.settings.resolver import value_of
from tl_core.viewer import pane
from tl_core.viewer.pane import (
    PreferenceLockedError,
    PreferenceView,
    configured_entry_path,
    configured_origin,
    navigation_visible,
    origin_status,
    pane_visible,
    preference_view,
    set_preferences,
)

ALICE = "user:alice"
BOB = "user:bob"
VIEWER = "https://viewer.example.org"
PRODUCT = "https://app.example.com"


def put(db: str | Path, key: str, value: Any, layer: str) -> None:
    with open_uow(db) as uow:
        set_setting(
            uow,
            key=key,
            layer=layer,
            value=value,
            actor="system:test",
            source="test",
            reason="test",
            accept_risk=True,
        )


def read(db: str | Path, fn: Any, *args: Any) -> Any:
    with open_uow(db, readonly=True) as uow:
        return fn(uow.conn(), *args)


def everything_on(db: str | Path, project: str = "P1") -> None:
    put(db, "viewer.origin", VIEWER, "company")
    put(db, "viewer.pane.allowed", True, "company")
    put(db, "viewer.pane.enabled", True, f"project:{project}")


@pytest.fixture(autouse=True)
def _product(monkeypatch: pytest.MonkeyPatch) -> None:
    """``api.public_base_url`` is a platform default only (no layer takes it): stand in for it."""
    real = value_of
    monkeypatch.setattr(
        pane,
        "value_of",
        lambda conn, key, **kw: PRODUCT if key == pane.KEY_PRODUCT else real(conn, key, **kw),
    )
    resolve = resolver.resolve  # the write check reads the web address through the service
    monkeypatch.setattr(
        service,
        "resolve",
        lambda conn, key, **kw: (
            SimpleNamespace(value=PRODUCT) if key == pane.KEY_PRODUCT else resolve(conn, key, **kw)
        ),
    )


def test_by_default_there_is_no_pane(db: str | Path) -> None:
    assert read(db, pane_visible, "P1", ALICE) is False
    assert read(db, configured_origin) == ""
    assert read(db, origin_status) == ("", None)


def test_the_pane_exists_only_with_origin_company_allowance_and_the_project_switch(
    db: str | Path,
) -> None:
    put(db, "viewer.pane.allowed", True, "company")
    put(db, "viewer.pane.enabled", True, "project:P1")
    assert read(db, pane_visible, "P1", ALICE) is False  # no origin
    put(db, "viewer.origin", VIEWER, "company")
    assert read(db, pane_visible, "P1", ALICE) is True
    assert read(db, pane_visible, "P2", ALICE) is False  # another project's switch is its own
    put(db, "viewer.pane.allowed", False, "company")
    assert (
        read(db, pane_visible, "P1", ALICE) is False
    )  # turning `allowed` off turns every project off
    put(db, "viewer.pane.allowed", True, "company")
    put(db, "viewer.pane.enabled", False, "project:P1")
    assert read(db, pane_visible, "P1", ALICE) is False
    put(db, "viewer.pane.enabled", True, "project:P1")
    put(db, "viewer.origin", "", "company")
    assert read(db, pane_visible, "P1", ALICE) is False


def test_each_condition_alone_is_not_enough(db: str | Path) -> None:
    put(db, "viewer.origin", VIEWER, "company")
    assert read(db, pane_visible, "P1", ALICE) is False
    put(db, "viewer.pane.allowed", True, "company")
    assert (
        read(db, pane_visible, "P1", ALICE) is False
    )  # allowed, but the project has not switched on
    put(db, "viewer.pane.enabled", True, "project:P1")
    assert read(db, pane_visible, "P1", ALICE) is True


def test_the_switch_cannot_be_turned_on_while_the_company_has_not_allowed_it(
    db: str | Path,
) -> None:
    with pytest.raises(InvalidSettingValueError, match="has not allowed the viewer pane"):
        put(db, "viewer.pane.enabled", True, "project:P1")
    put(db, "viewer.pane.enabled", False, "project:P1")  # off is always fine
    put(db, "viewer.pane.allowed", True, "company")
    put(db, "viewer.pane.enabled", True, "project:P1")
    put(db, "viewer.pane.allowed", False, "company")  # turning `allowed` off is not refused
    with open_uow(db) as uow:  # nor is a reset of the switch
        reset_setting(
            uow,
            key="viewer.pane.enabled",
            layer="project:P1",
            actor="system:test",
            source="test",
            reason="test",
            accept_risk=True,
        )


def test_a_bad_origin_is_refused_at_write_and_a_good_one_is_not(db: str | Path) -> None:
    for bad in (
        "http://viewer.example.org",
        "https://viewer.example.com",
        PRODUCT,
        "https://viewer",
    ):
        with pytest.raises(InvalidSettingValueError):
            put(db, "viewer.origin", bad, "company")
    assert read(db, configured_origin) == ""
    put(db, "viewer.origin", VIEWER, "company")
    assert read(db, configured_origin) == VIEWER
    with open_uow(db) as uow:  # a reset is never checked
        reset_setting(
            uow,
            key="viewer.origin",
            layer="company",
            actor="system:test",
            source="test",
            reason="test",
            accept_risk=True,
        )
    assert read(db, configured_origin) == ""


@pytest.mark.parametrize(
    "value",
    ["http://viewer.example.org", "https://viewer.example.com", PRODUCT, "https://viewer"],
)
def test_an_origin_that_fails_the_rules_is_treated_as_unset(
    db: str | Path, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    everything_on(db)
    monkeypatch.setattr(service, "WRITE_CHECKS", {})  # a value written before the check existed
    put(db, "viewer.origin", value, "company")
    assert read(db, pane_visible, "P1", ALICE) is False
    origin, refusal = read(db, origin_status)
    assert origin == "" and refusal  # and the mount logs the refusal text once


def test_the_pattern_of_the_row_refuses_a_path_at_write(db: str | Path) -> None:
    with pytest.raises(InvalidSettingValueError, match="does not match the pattern"):
        put(db, "viewer.origin", "https://viewer.example.org/x", "company")


def test_outside_dev_a_missing_web_address_fails_closed(
    db: str | Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    everything_on(db)
    assert read(db, pane_visible, "P1", ALICE) is True
    monkeypatch.setenv("TL_ENV", "production")
    real = value_of
    monkeypatch.setattr(
        pane,
        "value_of",
        lambda conn, key, **kw: "" if key == pane.KEY_PRODUCT else real(conn, key, **kw),
    )
    assert read(db, pane_visible, "P1", ALICE) is False  # "set the web address first"
    monkeypatch.delenv("TL_ENV")
    assert read(db, pane_visible, "P1", ALICE) is False  # an unset TL_ENV is not dev either


def test_in_dev_is_dev_and_test_only(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, expected in (
        ("dev", True),
        ("test", True),
        ("ci", False),
        ("production", False),
        ("", False),
    ):
        monkeypatch.setenv("TL_ENV", name)
        assert pane.in_dev() is expected, name


def test_the_project_name_must_be_a_project_name(db: str | Path) -> None:
    everything_on(db)
    for bad in ("", "a/b", "a b", "x" * 65, "P1;drop"):
        assert read(db, pane_visible, bad, ALICE) is False, bad


def test_the_entry_path_is_a_plain_path_or_the_pane_stays_off(db: str | Path) -> None:
    assert read(db, configured_entry_path) == "/"
    put(db, "viewer.entry_path", "/model/index.html", "company")
    assert read(db, configured_entry_path) == "/model/index.html"
    put(db, "viewer.entry_path", "/a/../b", "company")
    assert read(db, configured_entry_path) == ""  # a dot segment is refused by the reader


# --- S3: the two personal switches (ADR-0033 decision 10) ----------------------------------------

PANE = pane.KEY_PERSON_PANE
NAV = pane.KEY_PERSON_NAVIGATION
FLAG = "viewer.navigation.enabled"


def lock(db: str | Path, key: str, locked: bool = True) -> None:
    with open_uow(db) as uow:
        lock_setting(
            uow, key=key, locked=locked, bounds=None, actor="system:test", source="test", reason="t"
        )


def nav(db: str | Path, person: str | None = ALICE, project: str = "P1") -> Any:
    return read(db, navigation_visible, project, person)


def see(db: str | Path, person: str | None = ALICE, project: str = "P1") -> Any:
    return read(db, pane_visible, project, person)


def test_the_two_rows_and_their_defaults() -> None:
    first, second = get_definition(PANE), get_definition(NAV)
    assert (first.type, first.default, first.lockable, first.effect) == ("bool", True, True, "live")
    assert (second.type, second.default, second.lockable, second.effect) == (
        "bool",
        False,
        True,
        "live",
    )
    for row in (first, second):
        assert set(row.scopes) == {"platform", "company", "project", "user"}
        assert row.description and row.docs
    assert second.description == "Follow records in the model and find records from the model."


BOOLS = (False, True)


def test_the_decision_over_every_combination_of_the_conditions(
    db: str | Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pin T08 and MOD-2 rely on: pane = origin, allowed, project switch, person's switch;
    navigation = pane, project's navigation flag, person's navigation switch."""
    monkeypatch.setattr(service, "WRITE_CHECKS", {})  # states a write refuses are still read
    rows = 0
    for origin in BOOLS:
        for allowed in BOOLS:
            for enabled in BOOLS:
                for mine in BOOLS:
                    for flag in BOOLS:
                        for want_nav in BOOLS:
                            put(db, "viewer.origin", VIEWER if origin else "", "company")
                            put(db, "viewer.pane.allowed", allowed, "company")
                            put(db, "viewer.pane.enabled", enabled, "project:P1")
                            put(db, PANE, mine, f"user:{ALICE[5:]}")
                            put(db, FLAG, flag, "project:P1")
                            put(db, NAV, want_nav, f"user:{ALICE[5:]}")
                            shows = origin and allowed and enabled and mine
                            here = (origin, allowed, enabled, mine, flag, want_nav)
                            assert see(db) is shows, here
                            assert nav(db) is (shows and flag and want_nav), here
                            assert see(db, None) is False and nav(db, None) is False, here
                            rows += 1
    assert rows == 64


def test_a_new_person_has_the_pane_and_no_navigation(db: str | Path) -> None:
    everything_on(db)
    assert see(db) is True and nav(db) is False
    assert see(db, "user:nobody") is True and nav(db, "user:nobody") is False


def test_no_person_or_a_person_that_is_not_one_is_off(db: str | Path) -> None:
    everything_on(db)
    for who in (None, "", "agent:bot", "system:test", "bob", "user:", "user:a b"):
        assert see(db, who) is False and nav(db, who) is False, who


def test_a_person_turns_off_only_their_own_pane(db: str | Path) -> None:
    everything_on(db)
    put(db, PANE, False, "user:alice")
    assert see(db) is False and see(db, BOB) is True


@pytest.mark.parametrize("key", [PANE, NAV])
def test_a_lock_beats_the_personal_value_both_ways(db: str | Path, key: str) -> None:
    everything_on(db)
    put(db, PANE, True, "user:alice")
    put(db, NAV, True, "user:alice")
    shown = lambda: see(db) if key == PANE else nav(db)  # noqa: E731
    put(db, key, False, "company")
    assert shown() is True  # a company value is a default: the personal on stands
    lock(db, key)
    assert shown() is False  # locked off beats personal on
    with pytest.raises(SettingLockedError):
        put(db, key, True, "user:alice")  # a person cannot write below a lock
    lock(db, key, False)
    put(db, key, False, "user:alice")
    put(db, key, True, "company")
    assert shown() is False  # unlocked: the personal off stands
    lock(db, key)
    assert shown() is True  # locked on beats personal off


def test_a_project_value_is_a_default_and_never_a_force(db: str | Path) -> None:
    everything_on(db)
    put(db, PANE, False, "project:P1")
    assert see(db) is False  # the default for a member who has chosen nothing
    put(db, PANE, True, "user:alice")
    assert see(db) is True  # their own choice beats it
    put(db, PANE, True, "project:P1")
    put(db, NAV, True, "project:P1")
    assert nav(db, BOB) is True  # as a default, for a member who has chosen nothing
    put(db, NAV, False, "user:bob")
    assert nav(db, BOB) is False
    assert see(db, BOB) is True  # the navigation key never touches the pane


def test_the_project_flags_are_the_only_force_off(db: str | Path) -> None:
    everything_on(db)
    put(db, PANE, True, "user:alice")
    put(db, NAV, True, "user:alice")
    assert nav(db) is True
    put(db, FLAG, False, "project:P1")
    assert nav(db) is False and see(db) is True
    put(db, FLAG, True, "project:P1")
    put(db, "viewer.pane.enabled", False, "project:P1")
    assert see(db) is False and nav(db) is False  # pane off means navigation off


def test_locked_on_does_not_beat_the_project_flag(db: str | Path) -> None:
    everything_on(db)
    put(db, NAV, True, "company")
    lock(db, NAV)
    assert nav(db) is True
    put(db, FLAG, False, "project:P1")
    assert nav(db) is False
    put(db, FLAG, True, "project:P1")
    put(db, PANE, True, "company")
    lock(db, PANE)
    put(db, "viewer.pane.enabled", False, "project:P1")
    assert see(db) is False and nav(db) is False


def test_enabled_without_allowed_is_still_refused(db: str | Path) -> None:
    put(db, PANE, True, "company")
    with pytest.raises(InvalidSettingValueError, match="has not allowed the viewer pane"):
        put(db, "viewer.pane.enabled", True, "project:P1")
    assert see(db) is False


def test_a_change_applies_on_the_next_read_with_no_restart(db: str | Path) -> None:
    everything_on(db)
    assert see(db) is True
    put(db, PANE, False, "user:alice")
    assert see(db) is False
    with open_uow(db) as uow:
        reset_setting(uow, key=PANE, layer="user:alice", actor=ALICE, source="test", reason=None)
    assert see(db) is True


def test_set_preferences_writes_the_callers_own_layer_only(db: str | Path) -> None:
    everything_on(db)
    put(db, PANE, True, "user:bob")
    with open_uow(db) as uow:
        set_preferences(uow, ALICE, pane=False, navigation=True)
    assert see(db) is False and see(db, BOB) is True
    put(db, PANE, True, "user:alice")
    assert nav(db) is True and nav(db, BOB) is False
    with open_uow(db, readonly=True) as uow:
        company = value_of(uow.conn(), NAV)
        assert company is False  # the company layer was not written
        assert value_of(uow.conn(), PANE, user="bob") is True  # another person's value stands


def test_set_preferences_with_nothing_given_writes_nothing(db: str | Path) -> None:
    with open_uow(db) as uow:
        set_preferences(uow, ALICE)
    with open_uow(db, readonly=True) as uow:
        assert resolver.history(uow.conn(), PANE) == []


def test_a_locked_key_is_refused_and_nothing_is_written(db: str | Path) -> None:
    lock(db, NAV)
    with pytest.raises(PreferenceLockedError):
        with open_uow(db) as uow:
            set_preferences(uow, ALICE, pane=False, navigation=True)  # the pane is free
    with open_uow(db, readonly=True) as uow:
        assert resolver.history(uow.conn(), PANE) == []
        assert resolver.history(uow.conn(), NAV) == []


@pytest.mark.parametrize("who", ["agent:bot", "system:test", "bob", ""])
def test_only_a_person_has_preferences(db: str | Path, who: str) -> None:
    with pytest.raises(SettingScopeError):
        with open_uow(db) as uow:
            set_preferences(uow, who, pane=False)


def test_a_persons_own_layer_cannot_hold_a_value_for_a_key_that_is_not_theirs(
    db: str | Path,
) -> None:
    for key in (FLAG, "viewer.pane.enabled", "viewer.pane.allowed", "viewer.origin"):
        with pytest.raises(SettingScopeError):
            put(db, key, True, "user:alice")


# --- T07: the page's view, and the layer check of the write (F1) ---------------------------------


def view(db: str | Path, person: str | None = ALICE) -> Any:
    return read(db, preference_view, person)


def test_a_new_person_sees_the_pane_on_and_navigation_off_with_no_lock(db: str | Path) -> None:
    everything_on(db)
    assert view(db) == PreferenceView(
        pane=True,
        pane_locked=False,
        navigation=False,
        navigation_locked=False,
        offer_navigation=True,
    )


def test_a_personal_off_shows_off(db: str | Path) -> None:
    everything_on(db)
    put(db, PANE, False, "user:alice")
    put(db, NAV, True, "user:alice")
    got = view(db)
    assert got.pane is False and got.navigation is True and got.pane_locked is False
    assert got.offer_navigation is False  # the pane is off: navigation is not offered


@pytest.mark.parametrize("value", [True, False])
def test_a_locked_switch_shows_the_company_value_and_its_lock(db: str | Path, value: bool) -> None:
    everything_on(db)
    put(db, PANE, not value, "user:alice")
    put(db, PANE, value, "company")
    lock(db, PANE)
    got = view(db)
    assert got.pane is value and got.pane_locked is True
    assert got.navigation_locked is False


def test_offer_navigation_needs_origin_allowance_and_the_pane(db: str | Path) -> None:
    assert view(db).offer_navigation is False  # origin unset, allowed unset
    put(db, "viewer.pane.allowed", True, "company")
    assert view(db).offer_navigation is False  # no origin
    put(db, "viewer.origin", VIEWER, "company")
    assert view(db).offer_navigation is True
    put(db, "viewer.pane.allowed", False, "company")
    assert view(db).offer_navigation is False  # allowed false
    put(db, "viewer.pane.allowed", True, "company")
    put(db, PANE, False, "user:alice")
    assert view(db).offer_navigation is False  # the pane is off for this person


def test_preference_view_is_none_for_no_person_and_for_an_agent(db: str | Path) -> None:
    everything_on(db)
    for who in (None, "agent:bot", "system:test", "bob", "user:"):
        assert view(db, who) is None, who


def test_f1_the_layer_check_runs_before_any_write(
    db: str | Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str, int]] = []
    real = permission.require_layer_writer

    def spy(conn: Any, actor: str, layer: str, **kw: Any) -> Any:
        written = len(resolver.history(conn, PANE)) + len(resolver.history(conn, NAV))
        seen.append((actor, layer, written))
        return real(conn, actor, layer, **kw)

    monkeypatch.setattr(pane, "require_layer_writer", spy)
    with open_uow(db) as uow:
        set_preferences(uow, ALICE, pane=False, navigation=True)
    assert seen == [
        (ALICE, "user:alice", 0)
    ]  # checked for the person's own layer, with nothing yet
    assert read(db, lambda c: value_of(c, PANE, user="alice")) is False
    assert read(db, lambda c: value_of(c, NAV, user="alice")) is True


def test_f1_a_refused_layer_check_writes_nothing(
    db: str | Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_core.auth.errors import ForbiddenError

    def refuse(conn: Any, actor: str, layer: str, **kw: Any) -> Any:
        raise ForbiddenError("refused")

    monkeypatch.setattr(pane, "require_layer_writer", refuse)
    with pytest.raises(ForbiddenError):
        with open_uow(db) as uow:
            set_preferences(uow, ALICE, pane=False)
    with open_uow(db, readonly=True) as uow:
        assert resolver.history(uow.conn(), PANE) == []


def test_a_person_with_a_locked_key_still_gets_the_locked_refusal_with_nothing_written(
    db: str | Path,
) -> None:
    lock(db, PANE)
    with pytest.raises(PreferenceLockedError):
        with open_uow(db) as uow:
            set_preferences(uow, ALICE, pane=False)
    with open_uow(db, readonly=True) as uow:
        assert resolver.history(uow.conn(), PANE) == []
