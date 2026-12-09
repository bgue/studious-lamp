"""``pane_visible`` and ``navigation_visible`` over the real setting tables (P2-VP2-S2).

Run on both adapters (``just gate-pg``): the pane decision reads settings through the resolver.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core.services.errors import InvalidSettingValueError
from tl_core.settings import reset_setting, resolver, service, set_setting
from tl_core.settings.resolver import value_of
from tl_core.viewer import pane
from tl_core.viewer.pane import (
    configured_entry_path,
    configured_origin,
    navigation_visible,
    origin_status,
    pane_visible,
)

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
    assert read(db, pane_visible, "P1") is False
    assert read(db, configured_origin) == ""
    assert read(db, origin_status) == ("", None)


def test_the_pane_exists_only_with_origin_company_allowance_and_the_project_switch(
    db: str | Path,
) -> None:
    put(db, "viewer.pane.allowed", True, "company")
    put(db, "viewer.pane.enabled", True, "project:P1")
    assert read(db, pane_visible, "P1") is False  # no origin
    put(db, "viewer.origin", VIEWER, "company")
    assert read(db, pane_visible, "P1") is True
    assert read(db, pane_visible, "P2") is False  # another project's switch is its own
    put(db, "viewer.pane.allowed", False, "company")
    assert read(db, pane_visible, "P1") is False  # turning `allowed` off turns every project off
    put(db, "viewer.pane.allowed", True, "company")
    put(db, "viewer.pane.enabled", False, "project:P1")
    assert read(db, pane_visible, "P1") is False
    put(db, "viewer.pane.enabled", True, "project:P1")
    put(db, "viewer.origin", "", "company")
    assert read(db, pane_visible, "P1") is False


def test_each_condition_alone_is_not_enough(db: str | Path) -> None:
    put(db, "viewer.origin", VIEWER, "company")
    assert read(db, pane_visible, "P1") is False
    put(db, "viewer.pane.allowed", True, "company")
    assert read(db, pane_visible, "P1") is False  # allowed, but the project has not switched on
    put(db, "viewer.pane.enabled", True, "project:P1")
    assert read(db, pane_visible, "P1") is True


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
    assert read(db, pane_visible, "P1") is False
    origin, refusal = read(db, origin_status)
    assert origin == "" and refusal  # and the mount logs the refusal text once


def test_the_pattern_of_the_row_refuses_a_path_at_write(db: str | Path) -> None:
    with pytest.raises(InvalidSettingValueError, match="does not match the pattern"):
        put(db, "viewer.origin", "https://viewer.example.org/x", "company")


def test_outside_dev_a_missing_web_address_fails_closed(
    db: str | Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    everything_on(db)
    assert read(db, pane_visible, "P1") is True
    monkeypatch.setenv("TL_ENV", "production")
    real = value_of
    monkeypatch.setattr(
        pane,
        "value_of",
        lambda conn, key, **kw: "" if key == pane.KEY_PRODUCT else real(conn, key, **kw),
    )
    assert read(db, pane_visible, "P1") is False  # "set the web address first"
    monkeypatch.delenv("TL_ENV")
    assert read(db, pane_visible, "P1") is False  # an unset TL_ENV is not dev either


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


def test_navigation_is_always_off_in_this_release(db: str | Path) -> None:
    assert read(db, navigation_visible, "P1") is False
    everything_on(db)
    put(db, "viewer.navigation.enabled", True, "project:P1")
    assert read(db, pane_visible, "P1") is True
    assert read(db, navigation_visible, "P1") is False  # S3 replaces this function
    assert read(db, navigation_visible, "P2") is False


def test_the_project_name_must_be_a_project_name(db: str | Path) -> None:
    everything_on(db)
    for bad in ("", "a/b", "a b", "x" * 65, "P1;drop"):
        assert read(db, pane_visible, bad) is False, bad


def test_the_entry_path_is_a_plain_path_or_the_pane_stays_off(db: str | Path) -> None:
    assert read(db, configured_entry_path) == "/"
    put(db, "viewer.entry_path", "/model/index.html", "company")
    assert read(db, configured_entry_path) == "/model/index.html"
    put(db, "viewer.entry_path", "/a/../b", "company")
    assert read(db, configured_entry_path) == ""  # a dot segment is refused by the reader
