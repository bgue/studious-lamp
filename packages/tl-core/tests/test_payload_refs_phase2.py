"""Payload ids of Phase 2 events are null (or dropped from a list) for a reader without access.

One case per ``PAYLOAD_REFS`` entry added for the awp, materials and requisitions events (P2-I6-S1,
ADR-0016): the hidden id is gone for the lowest viewer, present for one who may read the record, and
a visible id beside a hidden one is kept. Which ids are hidden is stubbed; the lookup itself is
covered by ``constraints/test_constraint_payload_twin.py``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

import pytest
from pydantic import BaseModel
from tl_core import confidentiality as cf
from tl_core.intent import PAYLOAD_REFS, payload_ref_ids, redact_for_viewer

if TYPE_CHECKING:
    from sqlalchemy import Connection

HIDDEN = "01HIDDEN0000000000000000AA"
SHOWN = "01SHOWN00000000000000000BB"
CONTROLLER = cf.Viewer("user:controller", 1, "user:controller")


class Seen(BaseModel):
    stream_type: str
    event_type: str
    payload: dict[str, Any]


def _ref(record_id: str) -> dict[str, Any]:
    return {"record_id": record_id, "record_type": "t", "key": f"KEY-{record_id[:6]}"}


def _check(via: list[str]) -> dict[str, Any]:
    return {"name": "n", "state": "blocked", "resolve_via": [_ref(i) for i in via]}


def _payload(field: str, value: str) -> dict[str, Any]:
    return {field: value, "other": "x"}


def _pick(**ids: str) -> dict[str, Any]:
    return {"lot_id": SHOWN, "location_id": SHOWN, "mto_line_id": SHOWN, "qty": "1.000", **ids}


def _fulfilled(*picks: dict[str, Any]) -> dict[str, Any]:
    """A ``Requisition.Fulfilled`` payload: a hidden pick goes whole, the quantities stay."""
    line = {"line": 1, "item_id": SHOWN, "issued_qty": "2.000", "picks": list(picks)}
    return {"lines": [line], "short_lines": 0}


#: Every record id a movement carries; each is judged on its own.
MOVED_REFS = (
    "iwp_id",
    "requisition_id",
    "cost_code_id",
    "mto_line_id",
    "from_location_id",
    "to_location_id",
)


def _moved() -> dict[str, Any]:
    return {"kind": "issue", **{field: SHOWN for field in MOVED_REFS}}


MATERIAL = "requisitions.MaterialRequisition"


def _line(**values: str | None) -> dict[str, Any]:
    return {"item_id": SHOWN, "cost_code_id": SHOWN, "qty": "1", "uom": "EA", **values}


def _raised(location: str | None = SHOWN, **values: str | None) -> dict[str, Any]:
    return {
        "for_record_id": SHOWN,
        "from_location_id": location,
        "lines": [_line(**values), _line()],
    }


def _revised(side: int, location: str | None = SHOWN, **values: str | None) -> dict[str, Any]:
    """A ``Requisition.Revised`` payload; ``location`` and ``values`` are on side ``side``."""
    locations: list[str | None] = [SHOWN, SHOWN]
    locations[side] = location
    lines = [[_line()], [_line()]]
    lines[side] = [_line(**values), _line()]
    return {"changes": {"from_location_id": locations, "lines": lines, "subject": ["a", "b"]}}


def _issued(item: str | None) -> dict[str, Any]:
    """A ``Requisition.Fulfilled`` line with item ``item``: the line, quantities and picks stay."""
    payload = _fulfilled(_pick())
    payload["lines"][0]["item_id"] = item
    return payload


#: The ids of the material rows that read null where they stand (the line stays).
MATERIAL_NULLED: list[tuple[str, str, dict[str, Any], dict[str, Any], dict[str, Any]]] = [
    (MATERIAL, "Requisition.Raised", _raised(HIDDEN), _raised(), _raised(None)),
    *[
        (
            MATERIAL,
            "Requisition.Raised",
            _raised(**{field: HIDDEN}),
            _raised(),
            _raised(**{field: None}),
        )
        for field in ("item_id", "cost_code_id")
    ],
    *[
        (
            MATERIAL,
            "Requisition.Revised",
            _revised(side, HIDDEN),
            _revised(side),
            _revised(side, None),
        )
        for side in (0, 1)
    ],
    *[
        (
            MATERIAL,
            "Requisition.Revised",
            _revised(side, **{field: HIDDEN}),
            _revised(side),
            _revised(side, **{field: None}),
        )
        for side in (0, 1)
        for field in ("item_id", "cost_code_id")
    ],
    (MATERIAL, "Requisition.Fulfilled", _issued(HIDDEN), _issued(SHOWN), _issued(None)),
]

#: (stream type, event type, payload with the hidden id, payload with only the shown id, expected)
ADDED: list[tuple[str, str, dict[str, Any], dict[str, Any], dict[str, Any]]] = [
    (
        "awp.IWP",
        "IWP.ReadinessEvaluated",
        {"iwp_id": SHOWN, "checks": [_check([SHOWN, HIDDEN]), _check([HIDDEN])]},
        {"iwp_id": SHOWN, "checks": [_check([SHOWN])]},
        {"iwp_id": SHOWN, "checks": [_check([SHOWN]), _check([])]},
    ),
    (
        "awp.IWP",
        "IWP.DocumentPinned",
        {"document_id": HIDDEN, "revision_id": SHOWN},
        {"document_id": SHOWN, "revision_id": SHOWN},
        {"document_id": None, "revision_id": SHOWN},
    ),
    (
        "awp.IWP",
        "IWP.ScopeAdded",
        _payload("record_id", HIDDEN),
        _payload("record_id", SHOWN),
        _payload("record_id", None),  # type: ignore[arg-type]
    ),
    (
        "awp.IWP",
        "IWP.ScopeRemoved",
        _payload("record_id", HIDDEN),
        _payload("record_id", SHOWN),
        _payload("record_id", None),  # type: ignore[arg-type]
    ),
    *[
        (
            "materials.StockLot",
            "StockLot.Moved",
            {**_moved(), field: HIDDEN},
            _moved(),
            {**_moved(), field: None},
        )
        for field in MOVED_REFS
    ],
    (
        "materials.MTO",
        "MTO.Defined",
        {"derived_document_id": HIDDEN, "revision_id": HIDDEN},
        {"derived_document_id": SHOWN, "revision_id": SHOWN},
        {"derived_document_id": None, "revision_id": None},
    ),
    (
        "materials.MTOLine",
        "MTOLine.Assigned",
        _payload("work_package_id", HIDDEN),
        _payload("work_package_id", SHOWN),
        _payload("work_package_id", None),  # type: ignore[arg-type]
    ),
    *[
        (
            stream,
            "Requisition.Raised",
            _payload("for_record_id", HIDDEN),
            _payload("for_record_id", SHOWN),
            _payload("for_record_id", None),  # type: ignore[arg-type]
        )
        for stream in (
            "requisitions.LaborRequisition",
            "requisitions.MaterialRequisition",
            "requisitions.GeneralRequisition",
            "requisitions.ScaffoldRequest",
        )
    ],
    *[
        (
            stream,
            "Requisition.Approved",
            _payload("work_order_id", HIDDEN),
            _payload("work_order_id", SHOWN),
            _payload("work_order_id", None),  # type: ignore[arg-type]
        )
        for stream in (
            "requisitions.LaborRequisition",
            "requisitions.MaterialRequisition",
            "requisitions.GeneralRequisition",
            "requisitions.ScaffoldRequest",
        )
    ],
    *[
        (
            "requisitions.MaterialRequisition",
            "Requisition.Fulfilled",
            _fulfilled(_pick(**{field: HIDDEN}), _pick()),
            _fulfilled(_pick(), _pick()),
            _fulfilled(_pick()),
        )
        for field in ("lot_id", "location_id", "mto_line_id")
    ],
    *[
        (
            "requisitions.WorkOrder",
            event,
            _payload("requisition_id", HIDDEN),
            _payload("requisition_id", SHOWN),
            _payload("requisition_id", None),  # type: ignore[arg-type]
        )
        for event in (
            "WorkOrder.Opened",
            "WorkOrder.Scheduled",
            "WorkOrder.Assigned",
            "WorkOrder.Started",
            "WorkOrder.Completed",
            "WorkOrder.Closed",
        )
    ],
    *MATERIAL_NULLED,
]


@pytest.fixture(autouse=True)
def hidden_from_the_lowest(monkeypatch: pytest.MonkeyPatch) -> None:
    def hidden_among(_conn: object, ids: list[str], viewer: cf.Viewer) -> set[str]:
        return {HIDDEN} & set(ids) if viewer == cf.LOWEST else set()

    monkeypatch.setattr(cf, "hidden_among", hidden_among)


def _read(stream: str, event: str, payload: dict[str, Any], viewer: cf.Viewer) -> dict[str, Any]:
    seen = [Seen(stream_type=stream, event_type=event, payload=payload)]
    out = redact_for_viewer(cast("Connection", None), seen, viewer)
    return out[0].payload


@pytest.mark.parametrize(("stream", "event", "named", "visible", "expected"), ADDED)
def test_a_hidden_id_is_null_for_a_reader_without_access_and_present_for_one_with(
    stream: str,
    event: str,
    named: dict[str, Any],
    visible: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    assert HIDDEN in str(payload_ref_ids(stream, event, named))
    assert _read(stream, event, named, cf.LOWEST) == expected
    assert HIDDEN not in str(_read(stream, event, named, cf.LOWEST))
    assert _read(stream, event, named, CONTROLLER) == named
    assert _read(stream, event, visible, cf.LOWEST) == visible


def test_every_added_entry_has_a_case() -> None:
    cases = {(s, e) for s, e, *_ in ADDED}
    entries = {
        (s, e) for s, events in PAYLOAD_REFS.items() if not s.startswith("core.") for e in events
    }
    assert entries == cases


def test_a_real_check_result_loses_the_hidden_item_whole_and_keeps_the_rest() -> None:
    from tl_core.readiness.types import CheckResult, RecordRef

    result = CheckResult(
        name="n",
        version="1",
        state="blocked",
        detail="d",
        resolve_via=[
            RecordRef(record_id=HIDDEN, record_type="t", key="SECRET-KEY"),
            RecordRef(record_id=SHOWN, record_type="t", key="OPEN-KEY"),
        ],
    )
    payload = {"iwp_id": SHOWN, "checks": [result.model_dump(mode="json")]}
    read = _read("awp.IWP", "IWP.ReadinessEvaluated", payload, cf.LOWEST)
    assert HIDDEN not in str(read) and "SECRET-KEY" not in str(read)
    assert [r["key"] for r in read["checks"][0]["resolve_via"]] == ["OPEN-KEY"]
    assert read["checks"][0]["name"] == "n"
    assert _read("awp.IWP", "IWP.ReadinessEvaluated", payload, CONTROLLER) == payload


def test_a_field_revised_from_or_to_nothing_stays_readable() -> None:
    changes = {"from_location_id": [None, HIDDEN], "lines": [None, [_line(item_id=HIDDEN)]]}
    read = _read(MATERIAL, "Requisition.Revised", {"changes": changes}, cf.LOWEST)
    assert read == {
        "changes": {"from_location_id": [None, None], "lines": [None, [_line(item_id=None)]]}
    }
