"""The world of the S4b tests: a project on the piping pack 1.1.0 (its fit-up recorded without a
form, so a step can be recorded and confirmed), the calls on it, and welds copied by SQL for the
tests that need many."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, cast

from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.util import new_ulid
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DeprecateSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    RetireSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld
from tl_mod_techreg.views import Rollup, TypeRow, rollup
from tl_testkit.kit.world import LEAD, READER, SCOPE
from tl_testkit.quality.insp_world import QUESTIONS, answers
from tl_testkit.subjects import fill_subjects

from .test_travelers import (  # pyright: ignore[reportPrivateUsage]
    NAME,
    Register,
    _adopt,
    _project,
    _text,
)

PACK = f"{NAME}@1.1.0"
NO_FORM = "        evidence: {form: weld-fitup-record, version: 1}\n"
#: A person with the class clearance, one without, and an agent.
CONTROLLER, AGENT = "user:dora", "agent:helper"
INTERNAL_READER = f"user:{READER}"


def pack_text(**changes: str) -> str:
    """The pack 1.1.0 with the fit-up form taken off; ``changes``: old text to new text."""
    content = _text("1.1.0").replace(NO_FORM, "")
    for old, new in changes.items():
        assert old in content, old
        content = content.replace(old, new)
    return content


def publish(registry: RegistryWorld, content: str) -> str:
    """The id of the published package."""
    package_id = registry.do(DraftSchemaPackage, content=content).stream_id
    registry.do(AnalyseSchemaPackage, package_id=package_id)
    registry.do(SubmitSchemaPackage, package_id=package_id)
    registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    registry.do(PublishSchemaPackage, ADMIN, package_id=package_id, auto_adopt=False)
    return str(package_id)


class Views(Register):
    registry: RegistryWorld
    package_id: str  # of the pack the project started on

    def upgrade(self, content: str, version: str = "1.2.0") -> None:
        """Publish ``content`` (a 1.1.0 text) as ``version``, adopt it, retire 1.1.0."""
        publish(self.registry, content.replace("version: 1.1.0\n", f"version: {version}\n"))
        _adopt(self.registry, version)
        old = self.package_id
        self.registry.do(DeprecateSchemaPackage, ADMIN, package_id=old, reason="Replaced.")
        self.registry.do(RetireSchemaPackage, ADMIN, package_id=old, reason="Gone.")

    def line_of(self, spool_welds: int = 0, welds: int = 0) -> tuple[str, str, list[str]]:
        """``(line, iso, welds)``: welds under a new iso and under a spool of it."""
        line = self.line()
        iso = self.item("piping.iso", key=f"I-{new_ulid()[-12:]}", parent_id=line)
        found = [self.weld(iso) for _ in range(welds)]
        if spool_welds:
            spool = self.item("piping.spool", parent_id=iso, key=f"S-{new_ulid()[-12:]}")
            found += [self.weld(spool) for _ in range(spool_welds)]
        return line, iso, found

    def record_step(self, traveler: str, key: str = "fitup") -> str:
        done = self.call("RecordStep", traveler_id=traveler, step_key=key)
        return str(done.events[0].event_id)

    def confirm_step(self, traveler: str, key: str = "fitup") -> None:
        fact = self.record_step(traveler, key)
        self.call(
            "ConfirmStep",
            who="ada",
            traveler_id=traveler,
            step_key=key,
            attempt=1,
            seen_fact_event_ids=[fact],
        )

    def coded_checklist(self, code: str) -> str:
        """The Published checklist with ``code`` (what a route gate takes), made on first use."""
        found = self.scalar(
            "SELECT c.id FROM cur_quality_checklist c JOIN cur_core_record r ON r.id = c.id "
            "WHERE c.code = :c AND r.status = 'Published'",
            c=code,
        )
        if found is not None:
            return str(found)
        made = self.call("CreateChecklist", title="Visual", code=code, questions=QUESTIONS)
        self.call("PublishChecklist", who="ada", checklist=str(made.stream_id))
        return str(made.stream_id)

    def verify_hold(self, traveler: str) -> None:
        (inspection,) = self.inspections(traveler)
        checklist = self.coded_checklist("weld-visual")
        self.call(
            "ScheduleInspection",
            inspection=inspection["id"],
            checklist=checklist,
            scheduled_for="2026-12-01",
            inspector="M. Okafor",
        )
        self.call("RecordInspectionResult", inspection=inspection["id"], answers=answers(q1="yes"))
        self.call("VerifyInspection", who="ada", inspection=inspection["id"])

    def restrict(self, item: str) -> None:
        self.call("SetItemClass", who="ada", item=item, item_class="restricted", reason="why")

    def roll(self, parent: str, actor: str = INTERNAL_READER) -> Rollup:
        with open_uow(self.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, actor)):
                return rollup(conn, SCOPE, parent)

    def welds_row(self, parent: str, actor: str = INTERNAL_READER) -> TypeRow:
        (row,) = [r for r in self.roll(parent, actor).rows if r.item_type == "piping.weld"]
        return row

    # --- many welds -------------------------------------------------------------------------------

    def copy_weld(self, weld: str, times: int) -> None:
        """``times`` copies of ``weld``, its traveler, the steps and the hold inspection, written
        to the projections only (a read needs no ledger)."""
        traveler = str(
            self.scalar("SELECT id FROM cur_route_traveler WHERE subject_id = :i", i=weld)
        )
        records = [weld, traveler, *[r["id"] for r in self.inspections(traveler)]]
        tables = (
            ("cur_core_record", "id"),
            ("cur_techreg_item", "id"),
            ("cur_route_traveler", "id"),
            ("cur_route_traveler_step", "traveler_id"),
            ("cur_route_traveler_class", "id"),
            ("cur_quality_inspection", "id"),
        )
        found: list[tuple[str, dict[str, Any]]] = []
        for table, column in tables:
            for record in records:
                sql = f"SELECT * FROM {table} WHERE {column} = :i"
                found += [(table, row) for row in self.rows(sql, i=record)]
        assert {table for table, _ in found} >= {"cur_core_record", "cur_route_traveler"}
        copies: dict[str, list[dict[str, Any]]] = {}
        for _ in range(times):
            ids = {old: new_ulid() for old in records}
            for table, row in found:
                copy = {name: _renamed(value, ids) for name, value in row.items()}
                if table == "cur_core_record":
                    copy["key"] = f"{row['key']}-{ids[weld if row['id'] == weld else row['id']]}"
                if table == "cur_techreg_item":
                    copy["item_key"] = f"{row['item_key']}-{ids[weld]}"
                copies.setdefault(table, []).append(copy)
        with open_uow(self.db) as uow:
            for table, rows in copies.items():
                columns = list(rows[0])
                uow.conn().execute(
                    text(
                        f"INSERT INTO {table} ({', '.join(columns)}) "
                        f"VALUES ({', '.join(':' + c for c in columns)})"
                    ),
                    rows,
                )
            fill_subjects(uow.conn(), [row["id"] for row in copies["cur_core_record"]])


def _renamed(value: Any, ids: dict[str, str]) -> Any:
    if isinstance(value, dict | list):  # a JSON column of Postgres
        value = json.dumps(value)
    if isinstance(value, str):
        for old, new in ids.items():
            value = value.replace(old, new)
    return value


@contextmanager
def views_world(target: DbTarget, content: str | None = None) -> Iterator[Views]:
    with _project(target) as (registry, base):
        package_id = publish(registry, content or pack_text())
        _adopt(registry, "1.1.0")
        base.__class__ = Views
        made = cast(Views, base)
        made.registry, made.package_id = registry, package_id
        yield made


Target = Callable[[], DbTarget]
__all__ = ["AGENT", "CONTROLLER", "INTERNAL_READER", "LEAD", "PACK", "Views", "views_world"]
