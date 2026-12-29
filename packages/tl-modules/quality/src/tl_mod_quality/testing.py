"""A route package for the issue tests (P2-QUAL U1a), the kit case of the issue (Q2) and of the
instrument (U4a). The product's quality routes are later tickets; this one is the tests' own.

``INSTRUMENT_CASE`` is the kit case of the instrument.

Each route ``issue-<kind>`` has a step to record and confirm (``fix``), a second sign-off taken
only by a major or critical issue (``concur``), a hold inspection (``verify``) and ``close``.
"""

from __future__ import annotations

import hashlib
import io
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

import yaml
from tl_adapters.db import open_uow
from tl_adapters.objectstore import FsObjectStore
from tl_core import sitetime
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.modules import ModuleSpec
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.util import new_ulid, utcnow
from tl_testkit.kit.conformance import KitCase
from tl_testkit.kit.world import LEAD, WORKER, KitWorld

from tl_mod_quality.handlers.instrument import certificates, default_certificate
from tl_mod_quality.names import ISSUE, ISSUE_KEY_KINDS, RETIRED

PACKAGE = "co.test.quality-routes@1.0.0"
_FIXTURES = Path(__file__).resolve().parents[5] / "schema" / "fixtures"


def _route(kind: str) -> dict[str, Any]:
    plain = {"instruction": "Do it."}
    return {
        "id": f"issue-{kind}",
        "version": 1,
        "title": f"Test {kind}",
        "applies_to": {"record_type": ISSUE, "subtype": kind},
        "dial": "controlled",
        "steps": [
            {"key": "fix", "name": "Fix", **plain},
            {
                "key": "concur",
                "name": "Concur",
                "when": {"q": "severity", "in": ["major", "critical"]},
                "after": ["fix"],
                **plain,
            },
            {
                "key": "verify",
                "name": "Verify",
                "gate": True,
                "inspection": {"point": "hold", "checklist": "issue-verify", "party": "client"},
                **plain,
            },
            {"key": "close", "name": "Close", "after": ["verify"], **plain},
        ],
    }


def write_routes(directory: Path, kinds: tuple[str, ...] = tuple(ISSUE_KEY_KINDS)) -> None:
    """The package with a route for each of ``kinds``, as a file of ``directory``."""
    package = {
        "package": "co.test.quality-routes",
        "version": "1.0.0",
        "kind": "company",
        "title": "Test quality routes",
        "description": "Routes of the issue tests.",
        "routes": [_route(kind) for kind in kinds],
    }
    (directory / f"{PACKAGE}.yaml").write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")


@contextmanager
def provider(tmp: Path) -> Iterator[Path]:
    """The fixtures and the test routes, as the process-wide schema provider."""
    directory = tmp / "schema"
    directory.mkdir()
    for path in _FIXTURES.glob("*.yaml"):
        shutil.copy(path, directory / path.name)
    write_routes(directory)
    with use_provider(DirectorySchemaProvider(directory)):
        yield directory


_RAISE: dict[str, Any] = {"issue_type": "ncr", "title": "Cracked weld", "severity": "minor"}


def _raise_issue(world: KitWorld) -> str:
    about = world.record("awp.IWP")
    return str(world.call("RaiseIssue", **_RAISE, about_id=about).stream_id)


def _an_inspection(world: KitWorld) -> str:
    """A record an issue is raised against that the suite can hide: it has a subject of its own
    (an IWP alone has no way to be restricted)."""
    subject = world.record("awp.IWP")
    made = world.call("PlanInspection", title="Check", subject_id=subject, point="hold")
    return str(made.stream_id)


def _spec() -> ModuleSpec:
    from tl_mod_quality.module import spec

    return spec()


def _record_fix(world: KitWorld, issue: str) -> None:
    world.call("RecordIssueStep", who=WORKER, issue=issue, step="fix")


def _finish_fix(world: KitWorld, issue: str) -> None:
    _record_fix(world, issue)
    version = _traveler_version(world)
    world.call("SignIssueStep", issue=issue, step="fix", traveler_version=version)


def _traveler_version(world: KitWorld) -> int:
    """The version of the newest issue's traveler: the record the suite is about to act on."""
    return int(
        world.scalar(
            "SELECT r.version FROM cur_quality_issue i "
            "JOIN cur_core_record r ON r.id = i.traveler_id "
            "ORDER BY r.created_at DESC, r.id DESC LIMIT 1"
        )
    )


_STEP_ACT = "the act writes the traveler's stream; the issue's record keeps its version"
_AFTER_RECORD = "offered only once a step is recorded (its own rule, the route's checks)"


#: ``kit_tests(CASE)``; a run needs ``provider`` (the test routes) installed.
CASE = KitCase(
    spec=_spec,
    make=_raise_issue,
    answers={
        "RaiseIssue": {**_RAISE, "about_id": _an_inspection},
        "EditIssue": {"area": "A2"},
        "VoidIssue": {"reason": "Raised twice"},
        "RecordIssueStep": {"step": "fix"},
        "SignIssueStep": {"step": "fix", "traveler_version": _traveler_version},
        "RefuseIssueStep": {"step": "fix", "reason": "Not done"},
        "ReopenIssueStep": {"step": "fix"},
        "WaiveIssueStep": {"step": "fix", "reason": "Not needed"},
    },
    paths={},
    before={
        "SignIssueStep": _record_fix,
        "RefuseIssueStep": _record_fix,
        "ReopenIssueStep": _finish_fix,
    },
    exempt={
        **{
            f"{name}IssueStep version": _STEP_ACT
            for name in ("Record", "Sign", "Refuse", "Reopen", "Waive")
        },
        "SignIssueStep offers": _AFTER_RECORD,
        "RefuseIssueStep offers": _AFTER_RECORD,
        "RaiseIssue.about_id wrong type": (
            "the list is a picker: the handler takes records off it (ADR-0050 d4) and refuses "
            "the types it must by its own rules"
        ),
    },
)


PDF = b"%PDF-1.4 calibration certificate"
#: The instrument a ``before`` of the case made ready, for the certificate its answers give.
_READY: WeakKeyDictionary[KitWorld, str] = WeakKeyDictionary()


def site_today(world: KitWorld) -> str:
    """Today on the site of the world's project."""
    with open_uow(world.db, readonly=True) as uow:
        return sitetime.site_day(uow.conn(), world.scope, utcnow()).isoformat()


def attach_certificate(
    world: KitWorld, record_id: str, content_type: str = "application/pdf", name: str = "cert.pdf"
) -> str:
    """Upload a file to the record as ``lead``: its id."""
    body = PDF + new_ulid().encode()
    common: dict[str, Any] = {"actor": f"user:{LEAD}", "source": "test", "scope": world.scope}
    declared = RegisterUpload(
        **common,
        record_id=record_id,
        filename=name,
        content_type=content_type,
        size=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
    )
    with tempfile.TemporaryDirectory() as objects:
        files = FileService(FsObjectStore(Path(objects), secret=b"s"), secret=b"s")
        with open_uow(world.db) as uow:
            ticket = files.register_upload(uow, declared)
        with open_uow(world.db) as uow:
            done = files.complete_upload(
                uow, CompleteUpload(**common, upload_id=ticket.upload_id), io.BytesIO(body)
            )
    return str(done.file_id)


def _register(world: KitWorld) -> str:
    made = world.call(
        "RegisterInstrument",
        title="Torque wrench",
        serial=new_ulid(),
        instrument_kind="Torque wrench",
        interval_days=365,
    )
    return str(made.stream_id)


def _certified(world: KitWorld, instrument: str) -> None:
    attach_certificate(world, instrument)
    _READY[world] = instrument


def _certificate(world: KitWorld) -> str:
    """The file the server chooses for the instrument made ready; one is attached when a step on
    the way (a failure) has passed it. A retired instrument takes none."""
    instrument = _READY[world]
    with open_uow(world.db, readonly=True) as uow:
        found = default_certificate(certificates(uow.conn(), world.scope, instrument))
    if found is not None:
        return str(found.file_id)
    state = world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=instrument)
    return new_ulid() if state == RETIRED else attach_certificate(world, instrument)


#: ``kit_tests(CASE, INSTRUMENT_CASE)``.
INSTRUMENT_CASE = KitCase(
    spec=_spec,
    make=_register,
    answers={
        "RegisterInstrument": {
            "title": "Gauge",
            "serial": lambda world: new_ulid(),
            "instrument_kind": "Pressure gauge",
            "interval_days": 180,
        },
        "EditInstrument": {"owner": "Acme"},
        "RecordCalibration": {
            "calibrated_on": site_today,
            "lab": "Metrology Ltd",
            "certificate": _certificate,
        },
        "FailCalibration": {"failed_on": site_today, "reason": "Out of tolerance"},
        "RetireInstrument": {"reason": "Broken"},
    },
    paths={"Failed": ("FailCalibration",), "Retired": ("RetireInstrument",)},
    before={"RecordCalibration": _certified},
)
