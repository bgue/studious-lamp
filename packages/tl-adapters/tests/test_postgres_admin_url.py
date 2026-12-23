"""``admin`` reads ``sslmode`` the way ``make_engine`` does (P2-CI-SP1; no database needed)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.engine import URL
from tl_adapters.postgres import admin

BASE = "postgresql://u:p@db.example.com:5432/db"


class _Stop(Exception):
    pass


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[tuple[URL, dict[str, Any]]]:
    """Every ``create_engine`` call of ``admin``: the URL and the driver arguments."""
    calls: list[tuple[URL, dict[str, Any]]] = []

    def fake(url: URL, **kwargs: Any) -> Any:
        calls.append((url, kwargs.get("connect_args", {})))
        raise _Stop

    monkeypatch.setattr(admin, "create_engine", fake)
    return calls


CALLS: list[tuple[str, Callable[[str], object]]] = [
    ("reachable", admin.reachable),
    ("run", lambda url: admin.drop_schema_namespace(url, "s")),
    ("sweep", admin.sweep_stale_databases),
]


def _call(function: Callable[[str], object], url: str) -> None:
    try:
        function(url)
    except _Stop:
        pass


@pytest.mark.parametrize(("name", "function"), CALLS)
def test_sslmode_reaches_the_driver_and_leaves_the_url(
    name: str, function: Callable[[str], object], seen: list[tuple[URL, dict[str, Any]]]
) -> None:
    _call(function, BASE + "?sslmode=disable&options=-csearch_path%3Ds1")
    ((url, args),) = seen
    assert args["ssl_context"] is False
    assert args["startup_params"] == {"search_path": "s1"}
    assert not url.query


@pytest.mark.parametrize(("name", "function"), CALLS)
def test_without_sslmode_the_driver_default_stays(
    name: str, function: Callable[[str], object], seen: list[tuple[URL, dict[str, Any]]]
) -> None:
    _call(function, BASE)
    ((_url, args),) = seen
    assert "ssl_context" not in args


def test_reachable_keeps_its_time_limit(seen: list[tuple[URL, dict[str, Any]]]) -> None:
    _call(lambda url: admin.reachable(url, timeout_s=7), BASE + "?sslmode=disable")
    assert seen[0][1] == {"ssl_context": False, "timeout": 7}


def test_an_unsupported_sslmode_is_unreachable_not_an_error() -> None:
    assert admin.reachable(BASE + "?sslmode=prefer") is False


def test_the_url_helpers_keep_sslmode() -> None:
    url = BASE + "?sslmode=disable"
    assert "sslmode=disable" in admin.database_url(url, "other")
    scoped = admin.schema_url(url, "s1")
    assert "sslmode=disable" in scoped and "options=" in scoped
