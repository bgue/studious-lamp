"""The ``xref`` property set of ``tl.spatial@1.0.0`` on a real ledger (P2-MOD2 S1).

Binds to six record types, promotes six columns, writes and clears with ``SetPsetValues``, and
changes no event type, ledger column or hash input. The core-only counterpart: the Models module is
not installed here (``without_models``), so no guard runs and a value out of range is stored and
shows as non-conformance, like any other pset value. Where the module is installed its guard
(``xref_guard``, P2-MOD2 S6) refuses those values: ``packages/tl-modules/models/tests/
test_xref_guard.py`` holds that side.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.archive.verifier import verify_ledger
from tl_core.ledger import Event
from tl_core.ledger.hashing import event_hash
from tl_core.modules import load_modules, use_modules
from tl_core.projection.promoted import table_columns
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command, CreateRecord
from tl_core.services.errors import UnknownPsetError
from tl_core.services.psets import SetPsetValues, conformance, handle_set_pset_values
from tl_core.services.records import create_module_record, handle_create_record
from tl_mod_correspondence.testing import CorrWorld
from tl_testkit.subjects import fill_subjects

FIXTURES = Path(__file__).resolve().parents[2] / "schema" / "fixtures"
SCOPE = "project:P123"
BASE: dict[str, Any] = {"actor": "user:u", "source": "test", "scope": SCOPE}
SIX = (
    "requisitions.LaborRequisition",
    "requisitions.MaterialRequisition",
    "requisitions.GeneralRequisition",
    "quality.PunchItem",
    "correspondence.TechnicalItem",
    "quality.Inspection",
)
PROMOTED = {
    "pset__xref__kind": "kind",
    "pset__xref__document_id": "document_id",
    "pset__xref__revision_id": "revision_id",
    "pset__xref__scope_id": "scope_id",
    "pset__xref__viewpoint_id": "viewpoint_id",
    "pset__xref__page": "page",
}
GOOD: dict[str, Any] = {
    "kind": "drawing",
    "document_id": "DOC-1",
    "revision_id": "REV-A",
    "scope_id": "SC-1",
    "viewpoint_id": "VP-1",
    "page": 3,
    "fragment": "page=3&x=10",
    "location_text": "North wall",
}


@pytest.fixture(autouse=True)
def fixture_schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture(autouse=True)
def without_models() -> Iterator[None]:
    """The core-only reading: every installed module but Models (its guard is not installed)."""
    with use_modules([spec for spec in load_modules() if spec.name != "models"]):
        yield


@pytest.fixture
def db(new_db: Callable[[], DbTarget], seed_actor: Callable[..., None]) -> DbTarget:
    target = new_db()
    create_schema(target)
    seed_actor(target)
    return target


def make(db: DbTarget, record_type: str, key: str = "K-1") -> tuple[str, int]:
    if record_type == "correspondence.TechnicalItem":  # a real RFI: it carries its class
        raised = CorrWorld(db).raise_technical()
        return raised.stream_id, raised.version
    with open_uow(db) as uow:
        made = create_module_record(
            uow, Command(**BASE), record_type=record_type, title=key, key=key
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id, made.version


def write(db: DbTarget, stream_id: str, version: int, values: dict[str, Any]) -> tuple[int, Event]:
    with open_uow(db) as uow:
        result = handle_set_pset_values(
            uow,
            SetPsetValues(
                **BASE,
                stream_id=stream_id,
                expected_version=version,
                pset="xref",
                layer="standard",
                values=values,
            ),
        )
    return result.version, result.events[-1]


def columns(db: DbTarget, stream_id: str) -> dict[str, Any]:
    names = ", ".join(PROMOTED)
    with open_uow(db, readonly=True) as uow:
        row = (
            uow.conn()
            .execute(text(f"SELECT {names} FROM cur_core_record WHERE id = :i"), {"i": stream_id})
            .one()
        )
    return {PROMOTED[name]: value for name, value in row._mapping.items()}


@pytest.mark.parametrize("record_type", SIX)
def test_write_change_and_clear_on_each_of_the_six_types(db: DbTarget, record_type: str) -> None:
    stream_id, version = make(db, record_type)
    version, event = write(db, stream_id, version, GOOD)
    assert event.event_type == "Pset.ValuesSet"
    assert event.payload["conformance"] == "ok"
    assert columns(db, stream_id) == {k: GOOD[k] for k in PROMOTED.values()}

    version, _ = write(db, stream_id, version, {"page": 4})
    assert columns(db, stream_id)["page"] == 4

    version, cleared = write(db, stream_id, version, {"viewpoint_id": None})
    assert cleared.payload["values"] == {"viewpoint_id": None}
    now = columns(db, stream_id)
    assert now["viewpoint_id"] is None
    assert now["document_id"] == "DOC-1"


def test_a_model_may_carry_a_page_in_the_package(db: DbTarget) -> None:
    stream_id, version = make(db, "quality.PunchItem")
    _, event = write(db, stream_id, version, {**GOOD, "kind": "model"})
    assert event.payload["conformance"] == "ok"  # the model-without-page rule is the Models guard's
    assert columns(db, stream_id)["kind"] == "model"
    assert columns(db, stream_id)["page"] == 3


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "sphere"},
        {"page": 0},
        {"page": 10000},
        {"fragment": "x" * 6001},
        {"location_text": "y" * 201},
    ],
)
def test_a_value_out_of_bounds_is_stored_and_not_conformant(
    db: DbTarget, bad: dict[str, Any]
) -> None:
    """The package bounds are conformance, not a refusal; the guard that refuses them is the Models
    module's, tested in ``test_xref_guard.py``."""
    stream_id, version = make(db, "quality.PunchItem")
    _, event = write(db, stream_id, version, {**GOOD, **bad})
    assert event.payload["conformance"] == "nonconformant"
    with open_uow(db, readonly=True) as uow:
        report = conformance(uow, stream_id)
    assert report.status == "nonconformant"
    assert [i.path for i in report.issues] == [f"psets.xref.{next(iter(bad))}"]


@pytest.mark.parametrize(
    "edge", [{"fragment": "x" * 6000}, {"location_text": "y" * 200}, {"page": 1}, {"page": 9999}]
)
def test_the_bounds_themselves_conform(db: DbTarget, edge: dict[str, Any]) -> None:
    stream_id, version = make(db, "quality.PunchItem")
    _, event = write(db, stream_id, version, {**GOOD, **edge})
    assert event.payload["conformance"] == "ok"


def test_a_seventh_type_does_not_take_xref(db: DbTarget) -> None:
    # quality.Checklist takes SetPsetValues but is not one of the six; WorkOrder refuses the
    # command outright, and the schema test shows it is not in applies_to
    stream_id, version = make(db, "quality.Checklist")
    with pytest.raises(UnknownPsetError):
        write(db, stream_id, version, GOOD)
    with open_uow(db) as uow:
        plain = handle_create_record(
            uow, CreateRecord(**BASE, record_type="core.Record", title="p", key="P-1")
        )
    with pytest.raises(UnknownPsetError):
        write(db, plain.stream_id, plain.version, GOOD)


def test_the_columns_exist_after_a_write_and_the_text_fields_are_not_promoted(db: DbTarget) -> None:
    stream_id, version = make(db, "quality.Inspection")
    write(db, stream_id, version, {"kind": "model", "document_id": "DOC-1"})
    with open_uow(db, readonly=True) as uow:
        present = set(table_columns(uow.conn(), "cur_core_record"))
    assert set(PROMOTED) <= present
    assert not {c for c in present if c.startswith("pset__xref__")} - set(PROMOTED)


LEDGER_COLUMNS = [
    "seq", "event_id", "stream_id", "stream_type", "stream_version", "event_type",
    "schema_version", "scope", "payload", "actor", "recorded_at", "effective_at",
    "correlation_id", "causation_id", "source", "prev_hash", "hash", "intent",
]  # fmt: skip
HASH_INPUTS = [
    "prev_hash", "event_id", "stream_id", "stream_version", "event_type",
    "payload_canonical_json", "recorded_at_iso", "intent_canonical_json",
]  # fmt: skip


def test_no_new_event_type_ledger_column_or_hash_input(db: DbTarget) -> None:
    stream_id, version = make(db, "quality.Inspection")
    write(db, stream_id, version, GOOD)
    with open_uow(db, readonly=True) as uow:
        columns_now = list(uow.conn().execute(text("SELECT * FROM events WHERE 1 = 0")).keys())
        types = {
            r[0]
            for r in uow.conn().execute(
                text("SELECT DISTINCT event_type FROM events WHERE stream_id = :s"),
                {"s": stream_id},
            )
        }
        issues = verify_ledger(uow.conn())
    assert columns_now == LEDGER_COLUMNS
    assert list(inspect.signature(event_hash).parameters) == HASH_INPUTS
    assert types == {"Record.Created", "Pset.ValuesSet"}
    assert issues == []  # the chain, with the xref event in it, still verifies
