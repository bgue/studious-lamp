"""A ledger, a clock and the people who act on it, for the permits module tests and the S2 script.

``uma`` (user: any person on the job), ``rob`` (user: the foreman who requests; holder "Rob"),
``sue`` and ``pam`` (permits superusers, so controllers: sue approves, pam issues), ``vera`` (a
viewer) and ``dora`` (reads restricted records; a controller too). Commands run as a person would
run them: the access word is checked first (``require_command_access``), then the intent, then
the handler as that person's viewer, one unit of work each, as the API dispatcher does. The clock
is ``world.at``; a test moves it. Gas tests and isolations are seeded through ledger events (S3 owns
their commands); a restricted record is made through the correspondence module's own commands.

The permit kinds come from schema packages (ADR-0081): ``World.call`` runs every command under
``world.provider``, a schema provider over a directory that holds the shipped pack
``co.throughline.permits@1.0.0`` (a directory package is in force for every project). A test that
needs another set of packs passes its own provider (``kinds_provider``) or installs it with
``use_provider`` for the whole test.
"""

from __future__ import annotations

import atexit
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.module_roles import require_command_access
from tl_core.auth.password import prepare_password
from tl_core.intent import check_intent, intent_scope
from tl_core.ledger import NewEvent, iso_utc
from tl_core.schema_provider import DirectorySchemaProvider, RegistryState, use_provider
from tl_core.services.commands import Command
from tl_core.services.records import create_module_record
from tl_mod_correspondence.handlers.confidentiality import (
    SetCorrespondenceConfidentiality,
    handle_set_confidentiality,
)
from tl_mod_correspondence.handlers.create import create_item
from tl_mod_correspondence.handlers.models import Recipient
from tl_mod_correspondence.testing import frozen_today
from tl_mod_permits.handlers.common import move
from tl_mod_permits.kinds import stage_form
from tl_mod_permits.module import COMMANDS
from tl_mod_permits.names import GAS_TEST, ISOLATION, PERMIT, PERMIT_TABLE
from tl_mod_permits.stage_pin import pin_of
from tl_schema.packages import PackageDoc
from tl_schema.registry import parse_package

from tl_testkit.subjects import fill_subjects

SCOPE = "project:P123"
PASSWORD = "correct horse battery"
SPEC = {c.model.__name__: c for c in COMMANDS}
IWP = "awp.IWP"
#: 07:00 UTC on a day whose shifts run 06:00-18:00 and 18:00-06:00 (the defaults).
START = datetime(2026, 12, 1, 7, 0, tzinfo=UTC)
#: The default first day of a window. On the default site zone ``START`` is 02:00 on 1 December, in
#: the night shift of 30 November, and a permit is not issued before its first day's shifts start.
FIRST_DAY = "2026-11-30"
#: The default last day. Some users of this world run on the real clock, so the window has no near
#: end: with a date of this year their permits stopped being issued on the day after it.
LAST_DAY = "2099-12-31"
ALL_TICKS = {
    "hot_work": ["fire_watch", "extinguisher", "combustibles_cleared", "spark_containment"],
    "general": ["jha_attached"],
    "confined_space": ["attendant", "rescue_plan", "ventilation", "entry_log"],
    "work_at_height": ["fall_protection", "exclusion_zone", "tool_lanyards", "scaffold_tag"],
    "excavation": ["services_located", "shoring", "barriers", "spoil_set_back"],
    "loto": ["points_listed", "locks_tags_applied", "zero_energy_proven"],
    "roof_access": ["edge_protection", "anchor_points", "roof_load_checked"],
}
PACKS = Path(__file__).resolve().parents[5] / "schema" / "fixtures" / "packages"
SHIPPED = "co.throughline.permits@1.0.0"
ACME = "co.acme.permits@1.1.0"


def pack_text(name: str = SHIPPED) -> str:
    """The text of a pack of ``schema/fixtures/packages`` (``name@version``)."""
    return (PACKS / f"{name}.yaml").read_text(encoding="utf-8")


def pack(name: str = SHIPPED) -> PackageDoc:
    """A pack of ``schema/fixtures/packages``, parsed."""
    return parse_package(pack_text(name), source=name)


def variant(
    name: str = SHIPPED, *, version: str, kinds: Mapping[str, Mapping[str, Any]] | None = None
) -> PackageDoc:
    """The pack ``name`` as another version, with ``kinds`` (code to the keys to replace on that
    kind, a flag say) changed: what a later edition of a pack looks like."""
    body: dict[str, Any] = yaml.safe_load(pack_text(name))
    body["version"] = version
    for kind in body["permits.kinds"]:
        kind.update((kinds or {}).get(kind["code"], {}))
    return parse_package(yaml.safe_dump(body, sort_keys=False), source=f"{name} as {version}")


PACKAGE = "co.throughline.permits"
PACKAGE_VERSION = "1.0.0"


def stage_pin(
    provider: DirectorySchemaProvider,
    stage: str,
    kind: str = "general",
    package: str = PACKAGE,
    version: str = PACKAGE_VERSION,
) -> dict[str, Any]:
    """The pin of the form ``kind`` names for ``stage`` (``request``, ``sign_on``, ``hand_back``),
    read from ``provider``: what a command that carries answers to that form sends."""
    with use_provider(provider):
        form = stage_form(package, version, kind, stage)
    assert form is not None, f"{kind} names no {stage} form"
    return pin_of(form)


def kinds_provider(*packs: str, extra: Mapping[str, str] | None = None) -> DirectorySchemaProvider:
    """A schema provider whose directory holds the named packs (``name@version`` of the fixture
    directory, the shipped pack when none) and the files of ``extra`` (file name to text). A
    directory package is in force for every project."""
    folder = Path(tempfile.mkdtemp(prefix="tl-kinds-"))
    atexit.register(shutil.rmtree, folder, True)
    for name in packs or (SHIPPED,):
        (folder / f"{name}.yaml").write_text(pack_text(name), encoding="utf-8")
    for file, body in (extra or {}).items():
        (folder / file).write_text(body, encoding="utf-8")
    return DirectorySchemaProvider(folder)


@lru_cache(maxsize=1)
def shared_provider() -> DirectorySchemaProvider:
    """The provider of a world that names none: the shipped pack, built once per process."""
    return kinds_provider()


class FixedRegistry:
    """A ``RegistrySource`` that answers a fixed set of ledger packages and pins: what a
    published package and a project's pin look like to the provider, with no ledger."""

    def __init__(
        self,
        documents: Sequence[PackageDoc] = (),
        pins: Mapping[str, Mapping[str, str]] | None = None,
    ) -> None:
        self._state = RegistryState(documents=tuple(documents), pins=dict(pins or {}))

    def token(self) -> str:
        return "fixed"

    def snapshot(self) -> RegistryState:
        return self._state


def roof_provider() -> DirectorySchemaProvider:
    """The shipped pack plus the company pack ``co.acme.permits@1.1.0`` pinned for the project: the
    kind ``roof_access`` is in force, and it names no sign-on or hand-back form."""
    provider = kinds_provider(SHIPPED)
    provider.attach_registry(
        FixedRegistry([variant(ACME, version="1.1.0")], {SCOPE: {"co.acme.permits": "1.1.0"}})
    )
    return provider


class World:
    def __init__(self, db: DbTarget, provider: DirectorySchemaProvider | None = None) -> None:
        self.db = db
        self.at = START
        self.provider = provider if provider is not None else shared_provider()

    # --- people and data -------------------------------------------------------------------

    def person(self, name: str, roles: tuple[str, ...], grant: str | None = None) -> None:
        with open_uow(self.db) as uow:
            view = accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind="person",
                roles=list(roles),
                password=prepare_password(PASSWORD, username=name),
                by="svc:test",
            )
        if grant is not None:
            with open_uow(self.db) as uow:
                grant_module_role(
                    uow,
                    GrantModuleRole(
                        actor="user:ada",
                        source="test",
                        account_id=view.account_id,
                        project=SCOPE,
                        module="permits",
                        role=grant,
                        reason="test",
                    ),
                )

    def people(self) -> None:
        self.person("ada", ("admin",))
        self.person("uma", ("user",))
        self.person("rob", ("user",))
        self.person("sue", ("user",), grant="superuser")
        self.person("pam", ("user",), grant="superuser")
        self.person("dora", ("user", "document_controller"), grant="superuser")
        self.person("vera", ("user",), grant="viewer")

    def record(self, record_type: str, key: str, scope: str = SCOPE) -> str:
        """An envelope-only record of another module's type (an IWP, say): its id."""
        cmd = Command(actor="user:uma", source="test", scope=scope)
        with open_uow(self.db) as uow:
            made = create_module_record(uow, cmd, record_type=record_type, title=key, key=key)
            fill_subjects(uow.conn(), [made.stream_id])  # a linked type gets no row by itself
            return made.stream_id

    def hidden_record(self) -> str:
        """The id of a restricted correspondence item (the lowest viewer cannot read it)."""
        cmd = Command(actor="user:dora", source="test", scope=SCOPE)
        with cf.system_view(), frozen_today("2026-10-19"), open_uow(self.db) as uow:
            made = create_item(
                uow,
                cmd,
                subject="Secret",
                direction="in",
                medium="letter",
                received_via="manual",
                to=[Recipient(name="Someone")],
                body="Body",
                received_on="2026-10-19",
                received=True,
            )
        with cf.system_view(), frozen_today("2026-10-19"), open_uow(self.db) as uow:
            handle_set_confidentiality(
                uow,
                SetCorrespondenceConfidentiality(
                    actor="user:dora",
                    source="test",
                    scope=SCOPE,
                    stream_id=made.stream_id,
                    to_class="restricted",
                    reason="test",
                ),
            )
        return str(made.stream_id)

    # --- commands and reads ----------------------------------------------------------------

    def call(self, who: str, name: str, **fields: Any) -> Any:
        """Run command ``name`` as ``who`` the way the dispatcher does: access, intent, handler,
        reading as that person's viewer."""
        spec = SPEC[name]
        cmd = spec.model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
        with use_provider(self.provider), open_uow(self.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            viewer = cf.viewer_for_actor(conn, cmd.actor)
            cmd = check_intent(cmd, conn, viewer)
            with cf.use_viewer(viewer), intent_scope(cmd.intent):
                return spec.handler(uow, cmd)

    def request(self, who: str = "rob", permit_kind: str = "general", **more: Any) -> str:
        """A new permit (its id)."""
        fields: dict[str, Any] = {
            "permit_kind": permit_kind,
            "area": "A1",
            "location_text": "Pump room",
            "work_description": "Weld repair, rack 12",
            "holder": "Rob",
            "needed_from": FIRST_DAY,
            "needed_until": LAST_DAY,
        }
        return str(self.call(who, "RequestPermit", **{**fields, **more}).stream_id)

    def approved(self, permit_kind: str = "general", **more: Any) -> str:
        permit = self.request(permit_kind=permit_kind, **more)
        self.call("sue", "ApprovePermit", permit=permit)
        return permit

    def issue(self, permit: str, who: str = "pam", **more: Any) -> Any:
        fields: dict[str, Any] = {"precautions": ALL_TICKS[self.row(permit)["permit_kind"]]}
        return self.call(who, "IssuePermit", permit=permit, **{**fields, **more})

    def active(self, permit_kind: str = "general", **more: Any) -> str:
        """A permit made Active (general and the kinds that need nothing else)."""
        permit = self.approved(permit_kind, **more)
        self.issue(permit)
        return permit

    # --- seeded facts (the commands of S3 are not here yet) ---------------------------------

    def _make(self, record_type: str, key: str, first: NewEvent) -> str:
        cmd = Command(actor="user:pam", source="test", scope=SCOPE)
        with open_uow(self.db) as uow:
            probe = create_module_record(uow, cmd, record_type=record_type, title=key, key=key)
            payload = {"record_id": probe.stream_id, "feed_policy": "none", **first.payload}
            uow.append(
                stream_id=probe.stream_id,
                stream_type=record_type,
                scope=SCOPE,
                expected_version=probe.version,
                events=[NewEvent(event_type=first.event_type, payload=payload)],
                actor="user:pam",
                source="test",
                correlation_id="corr-seed",
            )
            return str(probe.stream_id)

    def gas_test(self, permit: str, *, result: str = "pass", at: datetime | None = None) -> str:
        """A gas test of ``permit`` taken at ``at`` (the clock by default)."""
        self._gas = getattr(self, "_gas", 0) + 1
        taken = self.at if at is None else at
        return self._make(
            GAS_TEST,
            f"P123-GAS-{self._gas:04d}",
            NewEvent(
                event_type="GasTest.Recorded",
                payload={
                    "permit_id": permit,
                    "taken_at": iso_utc(taken),
                    "tester": "user:uma",
                    "o2_pct": "20.9",
                    "result": result,
                },
            ),
        )

    def isolation(self, permit: str | None = None, *, verified: bool = False) -> str:
        """An isolation, linked to ``permit`` when given, Verified when asked."""
        self._isl = getattr(self, "_isl", 0) + 1
        made = self._make(
            ISOLATION,
            f"P123-ISL-{self._isl:04d}",
            NewEvent(
                event_type="Isolation.Applied",
                payload={
                    "point_text": "Pump P-101 breaker",
                    "energy": "electrical",
                    "applied_at": iso_utc(self.at),
                },
            ),
        )
        if verified:
            self.verify_isolation(made)
        if permit is not None:
            self.link(permit, made)
        return made

    def verify_isolation(self, isolation: str) -> None:
        cmd = Command(actor="user:sue", source="test", scope=SCOPE)
        with open_uow(self.db) as uow:
            version = int(
                uow.conn()
                .execute(
                    text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": isolation}
                )
                .scalar_one()
            )
            uow.append(
                stream_id=isolation,
                stream_type=ISOLATION,
                scope=SCOPE,
                expected_version=version,
                events=[
                    NewEvent(
                        event_type="Isolation.Verified",
                        payload={
                            "record_id": isolation,
                            "feed_policy": "none",
                            "verified_at": iso_utc(self.at),
                        },
                    )
                ],
                actor="user:sue",
                source="test",
                correlation_id="corr-seed",
            )
            move(uow, cmd, isolation, "verify")

    def link(self, permit: str, isolation: str, *, unlink: bool = False) -> None:
        kind = "Permit.IsolationUnlinked" if unlink else "Permit.IsolationLinked"
        with open_uow(self.db) as uow:
            version = int(
                uow.conn()
                .execute(text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": permit})
                .scalar_one()
            )
            uow.append(
                stream_id=permit,
                stream_type=PERMIT,
                scope=SCOPE,
                expected_version=version,
                events=[
                    NewEvent(
                        event_type=kind,
                        payload={
                            "record_id": permit,
                            "isolation_id": isolation,
                            "feed_policy": "none",
                        },
                    )
                ],
                actor="user:pam",
                source="test",
                correlation_id="corr-seed",
            )

    def active_many(self, n: int, valid_until: datetime) -> list[str]:
        """``n`` Active permits made through ledger events in one unit of work (S5: the lapse job's
        limit), each valid until ``valid_until``; their ids in key order."""
        cmd = Command(actor="user:pam", source="test", scope=SCOPE)
        made: list[str] = []
        with open_uow(self.db) as uow:
            for i in range(n):
                probe = create_module_record(
                    uow, cmd, record_type=PERMIT, title=f"Bulk {i}", key=None
                )
                requested = {
                    "record_id": probe.stream_id,
                    "feed_policy": "none",
                    "permit_kind": "general",
                    "kind_package": "co.throughline.permits",
                    "kind_version": "1.0.0",
                    "for_record_id": None,
                    "area": "A1",
                    "location_text": "Yard",
                    "holder": "Rob",
                    "needed_from": FIRST_DAY,
                    "needed_until": LAST_DAY,
                }
                issued = {
                    "record_id": probe.stream_id,
                    "feed_policy": "none",
                    "issued_at": iso_utc(self.at),
                    "valid_until": iso_utc(valid_until),
                    "precautions": [],
                }
                for kind, payload in (("Permit.Requested", requested), ("Permit.Issued", issued)):
                    uow.append(
                        stream_id=probe.stream_id,
                        stream_type=PERMIT,
                        scope=SCOPE,
                        expected_version=self._version(uow, probe.stream_id),
                        events=[NewEvent(event_type=kind, payload=payload)],
                        actor="user:rob" if kind.endswith("Requested") else "user:pam",
                        source="test",
                        correlation_id="corr-seed",
                    )
                    if kind.endswith("Requested"):
                        move(uow, cmd, probe.stream_id, "approve")
                move(uow, cmd, probe.stream_id, "issue")
                made.append(str(probe.stream_id))
        return made

    @staticmethod
    def _version(uow: Any, record: str) -> int:
        return int(
            uow.conn()
            .execute(text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": record})
            .scalar_one()
        )

    # --- reads -----------------------------------------------------------------------------

    def scalar(self, sql: str, **params: Any) -> Any:
        with open_uow(self.db, readonly=True) as uow:
            return uow.conn().execute(text(sql), params).scalar_one()

    def rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        with open_uow(self.db, readonly=True) as uow:
            return [dict(r) for r in uow.conn().execute(text(sql), params).mappings()]

    def state(self, record: str) -> str:
        """The workflow state (the initial one while no transition has run: Applied for an
        isolation, Requested for a permit)."""
        row = self.rows("SELECT status, type FROM cur_core_record WHERE id = :i", i=record)[0]
        if row["status"] is not None:
            return str(row["status"])
        return "Applied" if row["type"] == ISOLATION else "Requested"

    def version(self, record: str) -> int:
        return int(self.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=record))

    def row(self, record: str) -> dict[str, Any]:
        return self.rows(f"SELECT * FROM {PERMIT_TABLE} WHERE id = :i", i=record)[0]

    def count(self, table: str = "events") -> int:
        return int(self.scalar(f"SELECT count(*) FROM {table}"))


__all__ = [
    "ACME",
    "ALL_TICKS",
    "IWP",
    "PACKS",
    "SCOPE",
    "SHIPPED",
    "START",
    "PACKAGE",
    "PACKAGE_VERSION",
    "FixedRegistry",
    "World",
    "kinds_provider",
    "pack",
    "pack_text",
    "roof_provider",
    "shared_provider",
    "stage_pin",
    "variant",
]
