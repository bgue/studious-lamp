"""Security row Q9: whatever hangs on an issue or on its traveler is hidden with the issue's root,
and whatever would be a third hop from it is refused at its command (P2-QUAL U1a; ADR-0050 d4,
ADR-0051 d5 to d7).

The world is ``test_subject_depth``'s: ``dora`` (cleared) writes, ``zed`` holds every module word
and no clearance. The root is a correspondence item that is restricted once the chain exists.
``test_every_link_type_is_tried`` fails when a module adds a link type that no case here tries.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from test_subject_depth import CARD_TYPES, Chains
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.queries import find_account
from tl_core.qr import registry
from tl_core.settings import resolver
from tl_core.util import new_ulid
from tl_mod_assign.module import ASSIGN_COMMANDS
from tl_mod_models.module import COMMANDS as MODEL_COMMANDS
from tl_mod_qr import service
from tl_mod_quality.module import QUALITY_COMMANDS
from tl_mod_quality.testing import PACKAGE, provider
from tl_mod_requisitions.module import REQUISITIONS_COMMANDS
from tl_mod_route.module import ROUTE_COMMANDS
from tl_mod_scaffold.module import COMMANDS as SCAFFOLD_COMMANDS
from tl_testkit.models.world import write_viewpoint
from tl_testkit.qr.qr_world import BASE, FakeProvider, providers_of
from tl_testkit.quality.insp_world import SCOPE

SPECS = {
    c.model.__name__: c
    for c in (
        *QUALITY_COMMANDS,
        *ROUTE_COMMANDS,
        *ASSIGN_COMMANDS,
        *REQUISITIONS_COMMANDS,
        *SCAFFOLD_COMMANDS,
        *MODEL_COMMANDS,
    )
}
ISSUE, TRAVELER, GATE = "issue", "traveler", "gate"
TARGETS = (ISSUE, TRAVELER)


def call(c: Chains, who: str, name: str, **fields: Any) -> str:
    spec = SPECS[name]
    return str(c._run(who, spec.model, spec.handler, **fields).stream_id)  # pyright: ignore[reportPrivateUsage]


class Issues:
    """An issue over a root, its traveler and its gate inspection."""

    def __init__(self, c: Chains) -> None:
        self.c = c
        with open_uow(c.db) as uow:
            for who in ("dora", "zed"):
                account = find_account(uow.conn(), username=who)
                assert account is not None
                for module in ("route", "assign", "requisitions", "scaffold", "quality"):
                    if module == "quality":
                        continue  # the world granted it
                    grant_module_role(
                        uow,
                        GrantModuleRole(
                            actor="user:ada",
                            source="test",
                            account_id=account.account_id,
                            project=SCOPE,
                            module=module,
                            role="superuser",
                            reason="test",
                        ),
                    )
        self.root = c.root()
        self.issue = self.raise_on(self.root)
        self.traveler = self.scalar(
            "SELECT traveler_id FROM cur_quality_issue WHERE id = :i", self.issue
        )
        self.gate = self.scalar(
            "SELECT id FROM cur_quality_inspection WHERE for_iwp_id = :i", self.traveler
        )

    def scalar(self, sql: str, record: str) -> str:
        with open_uow(self.c.db, readonly=True) as uow:
            return str(uow.conn().execute(text(sql), {"i": record}).scalar_one())

    def raise_on(self, about: str, who: str = "dora") -> str:
        return call(
            self.c,
            who,
            "RaiseIssue",
            issue_type="ncr",
            title="Cracked weld",
            severity="minor",
            about_id=about,
        )

    def id_of(self, target: str) -> str:
        return {ISSUE: self.issue, TRAVELER: self.traveler, GATE: self.gate}[target]


Writer = Callable[[Issues, str, str], str]


def _by(name: str) -> Writer:
    return lambda w, about, who: w.c.writer(name)(about, who=who)


def _command(name: str, field: str, **more: Any) -> Writer:
    return lambda w, about, who: call(w.c, who, name, **{field: about}, **more)


def _assignment(w: Issues, about: str, who: str) -> str:
    return call(
        w.c,
        who,
        "OfferAssignment",
        assignee_id="user:dora",
        window_start="2026-12-01",
        window_end="2026-12-02",
        lines=[{"kind": "step", "traveler_id": about, "step_key": "fix"}],
    )


LABOR = {
    "kind": "labor",
    "subject": "Two welders",
    "craft": "Welder",
    "headcount": 2,
    "start_date": "2026-12-01",
    "end_date": "2026-12-02",
}
_REQUISITION = _command("RaiseRequisition", "for_record_id", requisition=LABOR)

#: record type that names a subject -> how to hang one on a record.
WRITERS: dict[str, Writer] = {
    "quality.Inspection": _by("inspection"),
    "quality.Issue": lambda w, about, who: w.raise_on(about, who),
    "quality.PunchItem": lambda w, about, who: w.c.w.raise_item(
        who, subject="Rail loose", from_record_id=about
    ),
    "forms.Submission": _by("submit"),
    "forms.IntakeCode": _by("intake"),
    "permits.Permit": _by("permit"),
    "permits.Isolation": _by("isolation"),
    "permits.GasTest": _by("gas"),
    "qr.ScanCode": _by("scan"),
    "assign.Assignment": _assignment,
    "core.Constraint": _by("constraint"),
    "route.Traveler": _command(
        "CreateTraveler",
        "subject_id",
        route_package=PACKAGE,
        route_id="issue-ncr",
        route_version=1,
    ),
    "requisitions.LaborRequisition": _REQUISITION,
    "requisitions.MaterialRequisition": _REQUISITION,  # one command, one subject check
    "requisitions.GeneralRequisition": _REQUISITION,
    "requisitions.ScaffoldRequest": _REQUISITION,
    "requisitions.WorkOrder": _command("ApproveRequisition", "requisition", expected_version=1),
    "scaffold.Scaffold": _command("RegisterScaffold", "request_id", title="Tower"),
    "scaffold.ScaffoldInspection": _command("InspectScaffold", "scaffold", result="fail"),
    "models.ModelRevision": _command(
        "AddModelRevision", "model_id", locator="https://example.org/b.ifc"
    ),
    "models.Scope": _command(
        "AddScope",
        "model_id",
        title="Mini",
        storage="external",
        locator="https://example.org/m.ifc",
    ),
    "models.Viewpoint": lambda w, about, who: str(
        write_viewpoint(w.c.models, who, about).stream_id
    ),
    "models.Model": _command("RegisterModel", "document_id", title="Model", storage="stored"),
}
#: Types with no command of their own here: what names them is refused above.
BEHIND = {"forms.IntakeItem": "forms.IntakeCode"}

#: (type, target) a cleared writer may make; every other pair is refused.
ALLOWED = {
    ("quality.Inspection", ISSUE),
    ("quality.Inspection", GATE),
    ("quality.Issue", ISSUE),
    ("quality.Issue", TRAVELER),
    ("forms.Submission", ISSUE),
    ("permits.Isolation", ISSUE),
    ("qr.ScanCode", ISSUE),
    ("qr.ScanCode", GATE),
    ("core.Constraint", ISSUE),
    ("core.Constraint", TRAVELER),
}


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Issues]:
    real = resolver.value_of

    def value_of(conn: Any, key: str, **kwargs: Any) -> Any:
        return BASE if key == service.BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr(service, "value_of", value_of)
    types = (*CARD_TYPES, "quality.Issue", "route.Traveler")
    cards = providers_of(*(FakeProvider(t) for t in types))
    monkeypatch.setattr(registry, "load_scan_cards", lambda *a, **k: cards)
    target = new_db()
    create_schema(target)
    with provider(tmp_path):
        yield Issues(Chains(target))


def test_every_link_type_is_tried() -> None:
    linked = {link.record_type for link in cf.subject_links()} | {"core.Constraint"}
    assert linked - set(BEHIND) == set(WRITERS)
    assert set(BEHIND.values()) <= set(WRITERS)


def answer(w: Issues, write: Writer, about: str) -> tuple[type[Exception], str]:
    before = w.c.w.count()
    with pytest.raises(Exception) as caught:  # noqa: PT011 - the two answers are compared
        write(w, about, "zed")
    assert w.c.w.count() == before
    return type(caught.value), str(caught.value).replace(about, "<id>")


@pytest.mark.parametrize("kind", list(WRITERS))
def test_a_record_hung_on_an_issue_is_hidden_with_its_root_or_refused(
    world: Issues, kind: str
) -> None:
    targets = (*TARGETS, GATE) if kind in ("quality.Inspection", "qr.ScanCode") else TARGETS
    made: list[str] = []
    for target in targets:
        before = world.c.w.count()
        try:
            record = WRITERS[kind](world, world.id_of(target), "dora")
        except Exception as caught:
            assert (kind, target) not in ALLOWED, f"{kind} on the {target}: {caught}"
            assert world.c.w.count() == before
        else:
            assert (kind, target) in ALLOWED, f"{kind} on the {target} was taken"
            made.append(record)
    world.c.restrict(world.root)
    for record in (*made, world.issue, world.traveler, world.gate):
        assert world.c.hidden(record, "zed"), record
        assert not world.c.hidden(record, "dora"), record
    for target in (*targets, GATE):
        assert answer(world, WRITERS[kind], world.id_of(target)) == answer(
            world, WRITERS[kind], new_ulid()
        ), target


def _act(name: str, **fields: Any) -> Writer:
    return lambda w, traveler, who: call(w.c, who, name, traveler_id=traveler, **fields)


def test_step_evidence_and_an_added_cause_answer_a_restricted_traveler_as_missing(
    world: Issues,
) -> None:
    good = world.c.submit(world.issue)
    other = world.c.submit(world.root)
    step = _act("RecordStep", step_key="fix")
    with pytest.raises(Exception, match="evidence"):
        _act("RecordStep", step_key="fix", evidence={"submission_id": other})(
            world, world.traveler, "dora"
        )
    _act("RecordStep", step_key="fix", evidence={"submission_id": good})(
        world, world.traveler, "dora"
    )
    cause = _act("AddStep", step_key="concur", cause_ref=world.root)
    world.c.restrict(world.root)
    assert world.c.hidden(good, "zed")
    for write in (step, cause, _act("VoidTraveler", reason="x")):
        assert answer(world, write, world.traveler) == answer(world, write, new_ulid())


def test_a_restricted_root_answers_a_raise_as_a_missing_record(world: Issues) -> None:
    world.c.restrict(world.root)
    write = WRITERS["quality.Issue"]
    for about in (world.root, world.issue, world.traveler, world.gate):
        assert answer(world, write, about) == answer(world, write, new_ulid())


def test_no_event_of_the_issue_reaches_the_lowest_reader(world: Issues) -> None:
    car = call(
        world.c,
        "dora",
        "RaiseIssue",
        issue_type="car",
        title="Weld procedure",
        severity="major",
        about_id=world.issue,
    )
    world.c.restrict(world.root)
    hidden = {car, world.issue, world.traveler, world.gate}
    assert all(world.c.hidden(record, "zed") for record in hidden)
    with open_uow(world.c.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:zed")
        found = uow.conn().execute(text("SELECT stream_id FROM events")).scalars()
        streams = {str(r) for r in found}
        events = [e for s in streams for e in uow.ledger.read_stream(s)]
        assert hidden <= {e.stream_id for e in events}
        seen = cf.filter_events(uow.conn(), events, viewer)
    told = str([(e.stream_id, e.payload) for e in seen])
    for word in (*hidden, "Cracked weld", "Weld procedure"):
        assert word not in told, word
