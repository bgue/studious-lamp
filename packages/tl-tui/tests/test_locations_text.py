"""The Locations section: pure text (``rows_for``, ``browser_address``) and the client read
(``location_rows``, ``place_rows``). No app is started here; see ``test_record_locations.py``."""

from __future__ import annotations

from typing import Any

import pytest
from tl_api.routes.locations import LocationHitBody, LocationsBody, OpenLinkBody
from tl_core.auth.errors import ForbiddenError
from tl_core.locators.contract import LocatorConfigError, LocatorUnavailable
from tl_core.services.errors import RecordNotFoundError
from tl_testkit.tui.fakes import FakeClient
from tl_tui.details import RECORD_SECTION, TECHNICAL_SECTION, DetailRow
from tl_tui.locations_text import (
    MORE_TEXT,
    SETTING_KEY,
    UNAVAILABLE_TEXT,
    browser_address,
    location_rows,
    place_rows,
    rows_for,
)

RECORD = "FV-1001"
PDF_PATH = "/web/p/P1/files/F1/view?page=2&box=0.1,0.2,0.3,0.4"


def _hit(
    kind: str = "model",
    label: str = "Plant A",
    *,
    confidence: float | None = None,
    matched_on: str = "tag",
    notice: str | None = None,
    open_kind: str = "pane",
    url: str | None = None,
) -> LocationHitBody:
    return LocationHitBody(
        kind=kind,  # type: ignore[arg-type]
        fragment=f"frag-{label}",
        label=label,
        confidence=confidence,
        matched_on=matched_on,
        notice=notice,
        open=OpenLinkBody(kind=open_kind, url=url),  # type: ignore[arg-type]
    )


def _body(*hits: LocationHitBody, next_cursor: str | None = None) -> LocationsBody:
    return LocationsBody(hits=list(hits), next_cursor=next_cursor, index_as_of=None, offered=True)


class _SettingClient(FakeClient):
    """The fake's settings are keyed by scope, and ``api.public_base_url`` is platform-only, so
    the fake answers its default. This test client answers the value it is given instead."""

    def __init__(self, public_base: str = "https://tl.example.com") -> None:
        super().__init__()
        self.public_base = public_base

    def get_setting(self, key: str, *, project: str | None = None, user: str | None = None) -> Any:
        view = super().get_setting(key, project=project, user=user)
        if key != SETTING_KEY:
            return view
        return view.model_copy(
            update={"effective": view.effective.model_copy(update={"value": self.public_base})}
        )


def _cells(rows: list[DetailRow]) -> list[tuple[str, ...]]:
    # the table cells here are plain strings (no style), so they compare as text
    return [tuple(str(c) for c in r.cells) for r in rows if r.cells]


def _prose(rows: list[DetailRow]) -> list[str]:
    return [r.value for r in rows if not r.cells]


# --- browser_address ---------------------------------------------------------------------------


def test_the_address_joins_a_safe_base_and_path() -> None:
    assert browser_address("https://h", PDF_PATH) == f"https://h{PDF_PATH}"
    assert browser_address("https://h/", PDF_PATH) == f"https://h{PDF_PATH}"


@pytest.mark.parametrize(
    ("base", "path"),
    [
        ("", PDF_PATH),
        ("ftp://x", PDF_PATH),
        ("https://x y", PDF_PATH),
        ("https://x", "//evil/x"),
        ("https://x", "https://evil/x"),
        ("https://x", "/web/p/P1/x\ny"),
        ("https://x", "/web/p/P1/x y"),
        ("https://x", "/web/q/P1"),
    ],
)
def test_an_unsafe_base_or_path_gives_no_address(base: str, path: str) -> None:
    assert browser_address(base, path) is None


# --- rows_for ----------------------------------------------------------------------------------


def test_the_table_and_the_lines_of_three_hits() -> None:
    body = _body(
        _hit("model", "Plant A", matched_on="tag"),
        _hit(
            "model",
            "Ext B",
            matched_on="name",
            notice="external, access not enforced by the platform",
        ),
        _hit("drawing", "Sheet 7", matched_on="sheet", open_kind="pdf", url=PDF_PATH),
    )
    rows = rows_for(body, "https://h")
    assert [r.section for r in rows] == ["Locations (3)"] * len(rows)
    assert _cells(rows) == [
        ("Model", "Plant A", "tag"),
        ("Model", "Ext B", "name"),
        ("Drawing", "Sheet 7", "sheet"),
    ]
    assert _prose(rows) == [
        "Ext B: external, access not enforced by the platform",
        f"Open Sheet 7: https://h{PDF_PATH}",
    ]


def test_the_address_line_has_no_double_slash_with_a_trailing_slash_base() -> None:
    body = _body(_hit("drawing", "Sheet 7", open_kind="pdf", url=PDF_PATH))
    assert _prose(rows_for(body, "https://h/")) == [f"Open Sheet 7: https://h{PDF_PATH}"]


def test_a_pane_hit_and_a_none_hit_have_no_address_line() -> None:
    body = _body(
        _hit("drawing", "Pane sheet", open_kind="pane"),
        _hit("drawing", "None sheet", open_kind="none"),
    )
    rows = rows_for(body, "https://h")
    assert len(_cells(rows)) == 2
    assert _prose(rows) == []


def test_no_base_leaves_out_the_address_line() -> None:
    body = _body(_hit("drawing", "Sheet 7", open_kind="pdf", url=PDF_PATH))
    assert _prose(rows_for(body, "")) == []


def test_the_confidence_column_only_when_a_hit_carries_one() -> None:
    plain = rows_for(_body(_hit("model", "A")), "")
    assert plain[0].columns == ("Kind", "Name", "Matched on")
    scored = rows_for(_body(_hit("model", "A"), _hit("model", "B", confidence=0.8)), "")
    assert scored[0].columns == ("Kind", "Name", "Matched on", "Confidence")
    assert _cells(scored)[0][-1] == "—"
    assert _cells(scored)[1][-1] == "0.80"


def test_a_next_cursor_gives_the_more_line() -> None:
    rows = rows_for(_body(_hit("model", "A"), next_cursor="c1"), "")
    assert _prose(rows) == [MORE_TEXT]


def test_no_hit_gives_no_section() -> None:
    assert rows_for(_body(), "https://h") == []
    assert (
        rows_for(LocationsBody(hits=[], next_cursor=None, index_as_of=None, offered=False), "")
        == []
    )


# --- location_rows -----------------------------------------------------------------------------


def test_a_loaded_body_gives_the_section_and_reads_the_setting_for_a_pdf_hit() -> None:
    client = _SettingClient()
    client.load_locations(RECORD, _body(_hit("drawing", "Sheet 7", open_kind="pdf", url=PDF_PATH)))
    rows = location_rows(client, "P1", RECORD)
    assert _prose(rows) == [f"Open Sheet 7: https://tl.example.com{PDF_PATH}"]
    assert [c for c in client.setting_calls if c[0] == "get_setting"] == [
        ("get_setting", {"key": SETTING_KEY, "project": "P1"})
    ]


def test_the_setting_is_not_read_without_a_pdf_hit() -> None:
    client = _SettingClient()
    client.load_locations(RECORD, _body(_hit("model", "Plant A")))
    assert location_rows(client, "P1", RECORD)
    assert client.setting_calls == []


def test_a_hidden_record_gives_no_section() -> None:
    client = FakeClient.with_valve_example()
    client.load_locations(RECORD, _body(_hit("model", "Plant A")))
    client.hide_locations(RECORD)
    assert location_rows(client, "P1", RECORD) == []


def test_an_unknown_record_and_an_unoffered_body_give_no_section() -> None:
    client = FakeClient.with_valve_example()
    assert location_rows(client, "P1", "NOPE-1") == []
    assert location_rows(client, "P1", RECORD) == []  # known, nothing loaded: not offered


class _Raising(FakeClient):
    def __init__(self, exc: BaseException) -> None:
        super().__init__()
        self.exc = exc

    def locations(self, record_id: str, **_: Any) -> LocationsBody:
        raise self.exc


def test_a_client_without_the_call_gives_no_section() -> None:
    assert location_rows(_Raising(NotImplementedError()), "P1", RECORD) == []


@pytest.mark.parametrize("exc", [ForbiddenError("no"), RecordNotFoundError("no"), ValueError("x")])
def test_a_refusal_or_a_bad_value_gives_no_section(exc: BaseException) -> None:
    assert location_rows(_Raising(exc), "P1", RECORD) == []


@pytest.mark.parametrize("exc", [LocatorUnavailable(30), LocatorConfigError("x")])
def test_a_locator_that_cannot_answer_gives_the_try_again_line(exc: BaseException) -> None:
    rows = location_rows(_Raising(exc), "P1", RECORD)
    assert [(r.section, r.value) for r in rows] == [("Locations", UNAVAILABLE_TEXT)]


# --- place_rows --------------------------------------------------------------------------------


def test_the_section_goes_before_the_first_record_or_technical_row() -> None:
    extra = [DetailRow("", "x", section="Locations (1)")]
    rows = [
        DetailRow("Name", "n", section="Core"),
        DetailRow("Status", "s", section=RECORD_SECTION),
        DetailRow("Id", "i", technical=True, section=TECHNICAL_SECTION),
    ]
    placed = place_rows(rows, extra)
    assert [r.section for r in placed] == [
        "Core",
        "Locations (1)",
        RECORD_SECTION,
        TECHNICAL_SECTION,
    ]
    tech_first = [
        DetailRow("Name", "n", section="Core"),
        DetailRow("Id", "i", section=TECHNICAL_SECTION),
    ]
    assert [r.section for r in place_rows(tech_first, extra)][1] == "Locations (1)"


def test_the_section_goes_at_the_end_otherwise_and_nothing_extra_changes_nothing() -> None:
    rows = [DetailRow("Name", "n", section="Core")]
    extra = [DetailRow("", "x", section="Locations (1)")]
    assert [r.section for r in place_rows(rows, extra)] == ["Core", "Locations (1)"]
    assert place_rows(rows, []) == rows
