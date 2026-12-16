"""A ledger, the people and the helpers the route and assign tests share (P2-RT1 S3).

The tests of both modules import this one (a flow crosses them; the assign module reads the route
module, so the world lives here).

People (every row is made by a real account command, grants by ``grant_module_role``):

* ``ada`` admin; ``uma`` user (creates travelers, offers work); ``rob`` and ``ria`` users (record);
* ``con`` and ``con2`` controllers: superuser of route, assign and quality;
* ``rco`` holds ``route.step.confirm`` only (route superuser, assign user);
* ``aco`` holds ``assign.confirm`` only (assign superuser, route user);
* ``walt`` creates travelers but only views quality, so the plan word is missing.

Commands run as the dispatcher runs them: the access word first, the intent, then the handler as
that person's viewer, one unit of work each. The route package is a copy of the fixture package in
a temporary schema directory, installed with ``use_provider``.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.module_roles import require_command_access
from tl_core.auth.password import prepare_password
from tl_core.auth.queries import find_account
from tl_core.intent import check_intent, intent_scope
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_awp.commands import AWP_COMMANDS
from tl_mod_engineering.document import load_standards_file
from tl_mod_engineering.loader import load_standards
from tl_mod_quality.module import QUALITY_COMMANDS
from tl_mod_route.module import ROUTE_COMMANDS
from tl_testkit.quality.insp_world import QUESTIONS, answers
from tl_testkit.quality.punch_world import SCOPE, World

from tl_mod_assign.module import ASSIGN_COMMANDS

REPO = Path(__file__).resolve().parents[5]
FIXTURES = REPO / "schema" / "fixtures"
STANDARDS = FIXTURES / "standards"
PACKAGE = "co.acme.routes@1.0.0"
PASSWORD = "correct horse battery"
SPEC = {
    c.model.__name__: c
    for c in (*QUALITY_COMMANDS, *ROUTE_COMMANDS, *ASSIGN_COMMANDS, *AWP_COMMANDS)
}
#: ``person(name, roles, grants)``: module -> role. The account role ``user`` derives ``user``.
PEOPLE: dict[str, dict[str, str]] = {
    "uma": {},
    "rob": {},
    "ria": {},
    "con": {"route": "superuser", "assign": "superuser", "quality": "superuser"},
    "con2": {"route": "superuser", "assign": "superuser", "quality": "superuser"},
    "rco": {"route": "superuser", "assign": "user", "quality": "user"},
    "aco": {"route": "user", "assign": "superuser", "quality": "user"},
    "walt": {"route": "user", "assign": "user", "quality": "viewer"},
    "ian": {},
}
POUR_STEPS = (
    "formwork",
    "rebar",
    "embeds",
    "client-hold",
    "pour",
    "cure",
    "cold-weather-protection",
)


def now() -> datetime:
    return datetime.now(UTC)


def write_package(directory: Path, evidence: dict[str, Any] | None = None) -> None:
    """The fixture package in ``directory``; the ``pour`` step takes ``evidence`` (none by
    default, as the quantity is what most tests need)."""
    data = yaml.safe_load((FIXTURES / "packages" / f"{PACKAGE}.yaml").read_text(encoding="utf-8"))
    for step in data["routes"][0]["steps"]:
        if step["key"] == "pour":
            step.pop("evidence", None)
            if evidence is not None:
                step["evidence"] = evidence
    (directory / f"{PACKAGE}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), "utf-8")


@contextmanager
def provider(tmp: Path) -> Iterator[Path]:
    """The route package in a schema directory of its own, as the process-wide provider."""
    directory = tmp / "schema"
    directory.mkdir()
    for path in FIXTURES.glob("*.yaml"):
        shutil.copy(path, directory / path.name)
    write_package(directory)
    with use_provider(DirectorySchemaProvider(directory)):
        yield directory


class RtWorld(World):
    """The people of ``PEOPLE`` and the calls of the route, assign, quality and awp commands."""

    def people(self) -> None:
        self.person("ada", ("admin",))
        self.person("vera", ("user",))
        self.grant("vera", "*", "viewer")
        for name, grants in PEOPLE.items():
            self.person(name, ("user",))
            for module, role in grants.items():
                self.grant(name, module, role)

    def editions(self) -> None:
        """The standards editions the code lists come from (commodity, units)."""
        with use_provider(DirectorySchemaProvider(FIXTURES)):
            for name in ("co.acme.standards@1.0.0.yaml", "co.acme.awp@1.0.0.yaml"):
                doc = load_standards_file(STANDARDS / name)
                with open_uow(self.db) as uow:
                    load_standards(uow, doc, actor="user:seed", source="test")

    def grant(self, name: str, module: str, role: str) -> None:
        with open_uow(self.db) as uow:
            account = find_account(uow.conn(), username=name)
            assert account is not None
        with open_uow(self.db) as uow:
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:ada",
                    source="test",
                    account_id=account.account_id,
                    project=SCOPE,
                    module=module,
                    role=role,
                    reason="test",
                ),
            )

    def person(self, name: str, roles: tuple[str, ...], grant: str | None = None) -> None:
        with open_uow(self.db) as uow:
            accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind="person",
                roles=list(roles),
                password=prepare_password(PASSWORD, username=name),
                by="svc:test",
            )

    # --- commands ----------------------------------------------------------------------------

    def call(self, who: str, name: str, **fields: Any) -> Any:
        spec = SPEC[name]
        cmd = spec.model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
        with open_uow(self.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            viewer = cf.viewer_for_actor(conn, cmd.actor)
            cmd = check_intent(cmd, conn, viewer)
            with cf.use_viewer(viewer), intent_scope(cmd.intent):
                return spec.handler(uow, cmd)

    # --- the data of a pour ------------------------------------------------------------------

    def scope_item(self, commodity: str = "concrete", qty: str = "12", cold: bool = False) -> str:
        made = self.call(
            "uma",
            "CreateScopeItem",
            commodity=commodity,
            description="Slab pour",
            qty=qty,
            uom="m3",
            est_hours="8.0",
        )
        item = str(made.stream_id)
        if cold:
            self.set_psets(item, {"site": {"cold_weather": True}})
        return item

    def set_psets(self, record: str, psets: dict[str, Any]) -> None:
        """A projection write of the property values (the tests of a route need the value, not the
        pset schema)."""
        import json

        with open_uow(self.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_core_record SET psets_json = :v WHERE id = :i"),
                {"v": json.dumps(psets), "i": record},
            )

    def traveler(self, who: str = "uma", item: str | None = None, **more: Any) -> str:
        item = item or self.scope_item()
        fields: dict[str, Any] = {
            "route_package": PACKAGE,
            "route_id": "concrete-pour",
            "route_version": 1,
            **more,
        }
        return str(self.call(who, "CreateTraveler", subject_id=item, **fields).stream_id)

    def traveler_row(self, traveler: str) -> dict[str, Any]:
        return self.rows("SELECT * FROM cur_route_traveler WHERE id = :i", i=traveler)[0]

    def step_rows(self, traveler: str) -> dict[tuple[str, int], dict[str, Any]]:
        found = self.rows(
            "SELECT * FROM cur_route_traveler_step WHERE traveler_id = :i", i=traveler
        )
        return {(r["step_key"], r["attempt"]): r for r in found}

    def views(self, traveler: str, who: str = "uma") -> dict[str, Any]:
        """The effective step views by key, as ``who`` reads them."""
        from tl_mod_route.readiness import read_effective

        with open_uow(self.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{who}")):
                return {v.key: v for v in read_effective(conn, traveler)}

    def step_state(self, traveler: str, key: str) -> str:
        return str(self.views(traveler)[key].state)

    def state_of(self, record: str, initial: str) -> str:
        found = self.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=record)
        return initial if found is None else str(found)

    def step(self, who: str, traveler: str, key: str, **more: Any) -> Any:
        return self.call(who, "RecordStep", traveler_id=traveler, step_key=key, **more)

    def gate_inspection(self, traveler: str) -> str:
        return str(self.traveler_gates(traveler)["client-hold"])

    def traveler_gates(self, traveler: str) -> dict[str, str]:
        import json

        raw = self.traveler_row(traveler)["gate_inspections_json"]
        return dict(json.loads(raw) if isinstance(raw, str) else raw)

    def verify_gate(self, traveler: str, result: str = "yes") -> None:
        """Schedule, record and verify the pre-pour hold inspection of a traveler."""
        inspection = self.gate_inspection(traveler)
        checklist = str(
            self.call(
                "uma", "CreateChecklist", title="Pre-pour hold", questions=QUESTIONS
            ).stream_id
        )
        self.call("con", "PublishChecklist", checklist=checklist)
        self.call(
            "uma",
            "ScheduleInspection",
            inspection=inspection,
            checklist=checklist,
            scheduled_for="2026-12-01",
            inspector="M. Okafor",
        )
        self.call(
            "rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1=result)
        )
        self.call("con", "VerifyInspection", inspection=inspection)

    def ready_pour(self) -> str:
        """A traveler whose gate is verified, so ``pour`` is ready."""
        traveler = self.traveler()
        self.verify_gate(traveler)
        return traveler

    def fact_ids(self, traveler: str, key: str, attempt: int = 1) -> list[str]:
        """The ids of the ``Step.Recorded`` events of one attempt, oldest first."""
        from tl_mod_route.handlers.common import attempt_facts, facts_of

        with open_uow(self.db, readonly=True) as uow:
            return [f.event_id for f in attempt_facts(facts_of(uow.conn(), traveler), key, attempt)]

    def block(self, traveler: str, who: str = "con") -> str:
        """A blocking constraint of phase ``start`` on the traveler (its id)."""
        from tl_core.constraints.commands import RaiseConstraint

        made = self.core_call(
            who,
            RaiseConstraint(
                actor=f"user:{who}",
                source="test",
                scope=SCOPE,
                subject=traveler,
                phase="start",
                severity="blocking",
                category="other",
                description="Wait for the survey",
                owner=f"user:{who}",
            ),
        )
        return str(made.stream_id)

    def rename(self, record: str, key: str) -> None:
        """Set the key of a record by hand (a projection write; a test needs a lower case code)."""
        with open_uow(self.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_core_record SET key = :k WHERE id = :i"), {"k": key, "i": record}
            )

    def pour_values(self) -> dict[str, Any]:
        return {"quantity": "12", "done_at": now()}


__all__ = ["PACKAGE", "POUR_STEPS", "RtWorld", "now", "provider", "write_package"]
