"""The hop rules for a traveler whose subject names a subject (P2-QUAL U2a, ADR-0051 d5 to d7).

No record type that is a traveler subject has a ``SUBJECT_LINKS`` row yet, so ``demo`` is a module
of this test (as in ``route/tests/test_traveler_subjects.py``) with an ``about`` column, and
``subject_chain.link_rows`` returns the real rows plus its row. The hidden statement does not
follow the demo row: these are tests of write refusals, not a walk of what is visible.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterator, Mapping
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core import subject_chain
from tl_core.auth.module_roles import require_command_access
from tl_core.intent import check_intent, intent_scope
from tl_core.modules import (
    ConfidentialSource,
    ModuleSpec,
    TravelerSubject,
    load_modules,
    use_modules,
)
from tl_core.qr.codes import code_hash, new_code
from tl_core.schema_provider import use_provider
from tl_core.services.errors import RecordNotFoundError
from tl_core.settings import resolver
from tl_mod_assign.errors import AssignRuleError
from tl_mod_assign.testing import PACKAGE, RtWorld, provider
from tl_mod_forms.commands import IssueIntakeCode
from tl_mod_forms.errors import FormRuleError
from tl_mod_forms.handlers.intake import handle_issue_intake_code
from tl_mod_permits.commands import RequestPermit
from tl_mod_permits.errors import IsolationRuleError, PermitRuleError
from tl_mod_permits.handlers.isolation import handle_apply_isolation
from tl_mod_permits.handlers.permit import handle_request_permit
from tl_mod_permits.iso_commands import ApplyIsolation
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode, RotateScanCode
from tl_mod_qr.errors import QrRuleError
from tl_mod_route import errors as route_errors
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.permits.permit_world import shared_provider
from tl_testkit.quality.insp_world import QUESTIONS, answers
from tl_testkit.quality.punch_world import SCOPE

THING = "demo.Thing"
ABSENT = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"


def _values(conn: Connection, subject_id: str) -> Mapping[str, Any]:
    raw = conn.execute(
        text("SELECT psets_json FROM cur_core_record WHERE id = :i"), {"i": subject_id}
    ).scalar_one()
    return json.loads(raw) if isinstance(raw, str | bytes) else dict(raw)


ENTRY = TravelerSubject(
    record_type=THING, values=_values, subtype_field="kind", quantity_field="amount"
)


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        path = directory / f"{PACKAGE}.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        route = data["routes"][0]
        route["applies_to"] = {"record_type": THING}
        plain = {"instruction": "Do it."}
        route["steps"] = [
            {"key": "work", "name": "Work", "quantity": {"unit": "m3"}, **plain},
            {
                "key": "check",
                "name": "Check",
                "gate": True,
                "inspection": {"point": "hold", "checklist": "pre-pour-hold", "party": "client"},
                **plain,
            },
        ]
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        yield directory


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[RtWorld]:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    found = ModuleType("tl_mod_demo.subjects")
    found.__dict__["THING"] = ENTRY
    monkeypatch.setitem(sys.modules, found.__name__, found)
    spec = ModuleSpec(
        name="demo",
        record_types=frozenset({THING}),
        projectors=list,
        confidential=(
            ConfidentialSource(
                record_types=frozenset({THING}),
                table="demo_thing",
                id_column="id",
                class_column="cls",
            ),
        ),
        traveler_subjects=("tl_mod_demo.subjects:THING",),
    )
    with open_uow(made.db) as uow:
        uow.conn().execute(
            text("CREATE TABLE demo_thing (id TEXT PRIMARY KEY, cls TEXT, about TEXT)")
        )
    real_rows = subject_chain.link_rows
    monkeypatch.setattr(
        subject_chain,
        "link_rows",
        lambda: [*real_rows(), (THING, "demo_thing", "id", "about")],
    )
    real_value = resolver.value_of

    def value_of(conn: Connection, key: str, **kwargs: Any) -> Any:
        if key == service.BASE_URL:
            return "https://tl.example.test"
        return real_value(conn, key, **kwargs)

    monkeypatch.setattr(service, "value_of", value_of)
    with use_modules([*load_modules(), spec]):
        yield made


# --- helpers -----------------------------------------------------------------------------------


def _thing(world: RtWorld, about: str | None = None) -> str:
    with use_modules(load_modules()):
        made = world.record(THING, f"T-{world.count('cur_core_record')}")
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("INSERT INTO demo_thing (id, cls, about) VALUES (:i, 'internal', :a)"),
            {"i": made, "a": about},
        )
    world.set_psets(made, {"amount": 7})
    return made


def _long(world: RtWorld) -> tuple[str, str, str]:
    """``(traveler, its subject, the record the subject names)``."""
    root = _thing(world)
    subject = _thing(world, about=root)
    return world.traveler(item=subject), subject, root


def _short(world: RtWorld) -> str:
    return world.traveler(item=_thing(world))


def _run(world: RtWorld, who: str, model: Any, handler: Any, **fields: Any) -> Any:
    """A command as the dispatcher runs it (``RtWorld.call``, for the modules it does not list)."""
    cmd = model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
    kinds = use_provider(shared_provider()) if model is RequestPermit else nullcontext()
    with kinds, open_uow(world.db) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        viewer = cf.viewer_for_actor(conn, cmd.actor)
        cmd = check_intent(cmd, conn, viewer)
        with cf.use_viewer(viewer), intent_scope(cmd.intent):
            return handler(uow, cmd)


def _offer(world: RtWorld, traveler: str) -> Any:
    return world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "work"}],
    )


def _issue_code(world: RtWorld, target: str, who: str = "uma") -> Any:
    return _run(world, who, IssueScanCode, service.issue, target_id=target)


def _intake(world: RtWorld, template: str, context: str) -> Any:
    return _run(
        world,
        "ada",
        IssueIntakeCode,
        handle_issue_intake_code,
        code_hash=code_hash(new_code()),
        template_id=template,
        context_id=context,
        heading="Request",
        controller_role="controller",
        expires_on=Forms(world.db).days_from_now(30),
    )


def _permit(world: RtWorld, record: str, who: str = "rob") -> Any:
    return _run(
        world,
        who,
        RequestPermit,
        handle_request_permit,
        permit_kind="hot_work",
        for_record_id=record,
        work_description="Cut a bracket",
        area="A1",
        location_text="Bay 2",
        needed_from="2026-12-01",
        needed_until="2026-12-02",
        holder="Rob",
    )


def _isolation(world: RtWorld, record: str, who: str = "uma") -> Any:
    return _run(
        world,
        who,
        ApplyIsolation,
        handle_apply_isolation,
        point_record_id=record,
        point_text="Breaker 1",
        energy="electrical",
        method="Lock and tag",
        lock_number="L-1",
        tag_number="T-1",
    )


def _unwritten(world: RtWorld) -> tuple[int, int]:
    return world.count("events"), world.count("cur_core_record")


def _refused(world: RtWorld, error: type[Exception], words: str, act: Callable[[], Any]) -> None:
    before = _unwritten(world)
    with pytest.raises(error) as caught:
        act()
    assert str(caught.value) == words
    assert _unwritten(world) == before


# --- the chain reads ---------------------------------------------------------------------------


def test_only_a_traveler_with_a_subject_that_names_a_record_is_long(world: RtWorld) -> None:
    long, subject, root = _long(world)
    short = _short(world)
    dangling = world.traveler(item=_thing(world, about=ABSENT))
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert subject_chain.named_subject(conn, long) == subject
        assert subject_chain.named_subject(conn, subject) == root
        assert subject_chain.named_subject(conn, root) is None
        assert subject_chain.named_subject(conn, ABSENT) is None
        found = [subject_chain.is_long_traveler(conn, i) for i in (long, short, dangling)]
        assert found == [True, False, False]
        assert not subject_chain.is_long_traveler(conn, subject)  # not a traveler


# --- the refusals ------------------------------------------------------------------------------


def test_an_assignment_is_not_offered_on_a_long_traveler(world: RtWorld) -> None:
    long, _, _ = _long(world)
    short = _short(world)
    _refused(
        world,
        AssignRuleError,
        "an assignment cannot be offered on that traveler",
        partial(_offer, world, long),
    )
    assert _offer(world, short).stream_id


def test_a_scan_code_is_not_issued_or_rotated_on_a_long_traveler(world: RtWorld) -> None:
    long, _, root = _long(world)
    words = "a scan code cannot be issued on that traveler"
    _refused(world, QrRuleError, words, partial(_issue_code, world, long))
    subject = _thing(world)
    later = world.traveler(item=subject)
    made = _issue_code(world, later)
    with open_uow(world.db) as uow:  # the subject now names a record: a rotate issues anew
        uow.conn().execute(
            text("UPDATE demo_thing SET about = :a WHERE id = :i"), {"a": root, "i": subject}
        )
    rotate = partial(
        _run,
        world,
        "uma",
        RotateScanCode,
        service.rotate,
        code_id=made.result.stream_id,
        reason="Lost",
    )
    _refused(world, QrRuleError, words, rotate)


def test_an_intake_code_is_not_issued_on_a_long_traveler(world: RtWorld) -> None:
    long, subject, _ = _long(world)
    template = Forms(world.db).intake_template()
    _refused(
        world,
        FormRuleError,
        "an intake code cannot be issued on that traveler",
        partial(_intake, world, template, long),
    )
    assert _intake(world, template, _short(world)).stream_id
    # the subject names a record, so the depth rule refuses it too, with its own words (U2c)
    words = "an intake code cannot be issued on that record"
    _refused(world, FormRuleError, words, partial(_intake, world, template, subject))


def test_a_permit_does_not_name_a_long_traveler(world: RtWorld) -> None:
    long, subject, _ = _long(world)
    _refused(
        world, PermitRuleError, "a permit cannot name that traveler", partial(_permit, world, long)
    )
    assert _permit(world, _short(world)).stream_id
    words = "a permit cannot name that record"  # it names a record itself (U2c)
    _refused(world, PermitRuleError, words, partial(_permit, world, subject))


def test_an_isolation_does_not_name_a_long_traveler(world: RtWorld) -> None:
    long, subject, _ = _long(world)
    _refused(
        world,
        IsolationRuleError,
        "an isolation cannot name that traveler",
        partial(_isolation, world, long),
    )
    assert _isolation(world, _short(world)).stream_id
    assert _isolation(world, subject).stream_id


def test_a_reader_who_cannot_read_the_traveler_is_told_there_is_no_record(world: RtWorld) -> None:
    long, subject, _ = _long(world)
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("UPDATE demo_thing SET cls = 'restricted' WHERE id = :i"), {"i": subject})
        assert cf.is_hidden(conn, long, cf.viewer_for_actor(conn, "user:uma"))
        assert cf.is_hidden(conn, long, cf.viewer_for_actor(conn, "user:rob"))
    for act in (_offer, _issue_code, _permit, _isolation):
        for wanted in (long, ABSENT):
            _refused(
                world, RecordNotFoundError, "no record with that id", partial(act, world, wanted)
            )


# --- the gate inspection -----------------------------------------------------------------------


def _inspection(world: RtWorld, traveler: str) -> dict[str, Any]:
    wanted = world.traveler_gates(traveler)["check"]
    return world.rows("SELECT * FROM cur_quality_inspection WHERE id = :i", i=wanted)[0]


def test_the_gate_inspection_of_a_long_traveler_is_about_the_root(world: RtWorld) -> None:
    long, _, root = _long(world)
    short = _short(world)
    planned = _inspection(world, long)
    assert (planned["subject_id"], planned["for_iwp_id"]) == (root, long)
    other = _inspection(world, short)
    assert (other["subject_id"], other["for_iwp_id"]) == (short, short)
    world.step("rob", long, "work", quantity="7")
    assert world.step_state(long, "check") != "confirmed"
    inspection = planned["id"]
    checklist = str(
        world.call("uma", "CreateChecklist", title="Hold", questions=QUESTIONS).stream_id
    )
    world.call("con", "PublishChecklist", checklist=checklist)
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1="yes"))
    world.call("con", "VerifyInspection", inspection=inspection)
    assert world.step_state(long, "check") == "confirmed"


# --- the depth rule ----------------------------------------------------------------------------


def test_a_subject_two_records_from_its_root_takes_no_traveler(world: RtWorld) -> None:
    root = _thing(world)
    middle = _thing(world, about=root)
    deep = _thing(world, about=middle)
    _refused(
        world,
        route_errors.RouteRuleError,
        "that record cannot have a traveler",
        partial(world.traveler, item=deep),
    )
    assert world.traveler(item=middle)


def test_a_traveler_counts_nothing_unless_it_is_long(world: RtWorld) -> None:
    """A traveler is a source of its own, so the depth rule does not count its subject (P2-QUAL
    U2c): a permit, which takes a target that names nothing, takes a short traveler."""
    long, _, _ = _long(world)
    short = _short(world)
    with open_uow(world.db, readonly=True) as uow:
        assert subject_chain.chain_depth(uow.conn(), short) == 0
        assert subject_chain.chain_depth(uow.conn(), long) == 2
    made = _run(
        world,
        "uma",
        RequestPermit,
        handle_request_permit,
        permit_kind="general",
        for_record_id=short,
        work_description="Work",
        area="A1",
        location_text="Deck",
        needed_from="2026-12-01",
        needed_until="2027-12-02",
        holder="Rob",
    )
    assert made.events


# --- the evidence ------------------------------------------------------------------------------


def test_the_form_of_a_long_traveler_is_about_its_subject(world: RtWorld) -> None:
    long, subject, root = _long(world)
    forms = Forms(world.db)
    template = forms.template()

    def submitted(about: str | None) -> str:
        more: dict[str, Any] = {} if about is None else {"subject_id": about}
        return str(forms.submit("rob", template, **more).stream_id)

    def record(traveler: str, submission: str) -> Any:
        return world.step(
            "rob", traveler, "work", quantity="7", evidence={"submission_id": submission}
        )

    words = "that record cannot be a form's subject"  # no form is about a long traveler (U2c)
    _refused(world, FormRuleError, words, partial(submitted, long))
    for about in (root, _thing(world), None):
        submission = submitted(about)
        _refused(
            world,
            route_errors.RouteRuleError,
            "the evidence is missing or does not fit the step",
            partial(record, long, submission),
        )
    assert record(long, submitted(subject)).events
    short = _short(world)
    assert record(short, submitted(root)).events  # as before: any form the readers can read
    assert record(_short(world), submitted(None)).events
