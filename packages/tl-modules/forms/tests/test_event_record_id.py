"""Every forms event names its own stream in ``record_id`` (P2-TOOLS-PV2); an old event without
the slot still projects, and a create whose module event is refused leaves nothing behind."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from tl_adapters import _payload_check as pc
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core.ledger import NewEvent
from tl_core.qr.codes import code_hash, new_code
from tl_core.services.commands import Command
from tl_core.util import new_ulid
from tl_mod_forms import intake
from tl_mod_forms.handlers.template import load_package_forms
from tl_mod_forms.names import TEMPLATE_TABLE
from tl_schema import catalog
from tl_testkit.forms.forms_world import World, answer, two_fields

PREFIXES = ("Distribution.", "IntakeCode.", "IntakeItem.", "Submission.", "Template.")
#: No command writes it: the intake service's event, staged raw by the testkit.
UNWRITTEN = {"IntakeItem.Received"}


def _walk(world: World) -> None:
    """Every forms command once, or as often as its events need."""
    call = world.call
    template = world.template(publish=False, form_code="daily-prestart")
    call("ada", "EditFormTemplate", template_id=template, title="Daily talk")
    call("ada", "PublishFormTemplate", template_id=template)
    revision = call("ada", "ReviseFormTemplate", template_id=template).stream_id
    call("ada", "RetireFormTemplate", template_id=revision)

    issued = call(
        "ada",
        "DistributeForm",
        form_code="daily-prestart",
        audience=["account:uma"],
        cadence="daily",
        active_from=world.days_from_now(0),
        heading="Daily pre-start",
    )
    call("ada", "WithdrawDistribution", distribution_id=issued.stream_id)

    draft = world.save(template=template).stream_id
    world.save(draft_id=draft)
    world.submit(draft_id=draft)
    call("ada", "ReturnFormSubmission", submission_id=draft, note="again")
    world.submit(draft_id=draft)
    call("ada", "AcceptFormSubmission", submission_id=draft)
    call("ada", "VoidFormSubmission", submission_id=draft, reason="duplicate")
    world.submit(template=template)  # no draft, no numbering code
    coded = world.template(numbering_code="PSC", format_version=3, form_code="coded")
    world.submit(template=coded)  # no draft, its own numbering pattern
    gone = world.save(template=template).stream_id
    call("uma", "DiscardFormDraft", submission_id=gone)

    intake_template = world.intake_template()
    _, code_id = world.issue(intake_template)
    item = world.stage_item(code_id)
    args = {"template_id": template, "answers": [answer("topic", "Ladders")]}
    call("ada", "AcceptIntakeItem", item_id=item, command_type="SubmitForm", command_args=args)
    rejected = world.stage_item(code_id)
    call("ada", "RejectIntakeItem", item_id=rejected, reason="spam")
    with open_uow(world.db) as uow:  # the retention purge, the other writer of IntakeItem.Purged
        intake.purge_due(
            uow, datetime.now(UTC) + timedelta(days=4000), actor="user:ada", source="test"
        )
    assert world.events(rejected, "IntakeItem.Purged")
    call("ada", "RevokeIntakeCode", code_id=code_id, reason="done")


def test_every_forms_event_names_its_own_stream(world: World) -> None:
    _walk(world)
    mine = [
        e
        for e in world.events()
        if e["event_type"].startswith(PREFIXES) and e["event_type"] not in UNWRITTEN
    ]
    assert not [e["event_type"] for e in mine if e["payload"].get("record_id") != e["stream_id"]]
    declared = {t for t in catalog.event_types() if t.startswith(PREFIXES)}
    assert {e["event_type"] for e in mine} == declared - UNWRITTEN


def test_a_signed_submit_and_a_package_form_name_their_streams(world: World) -> None:
    class Doc:
        package = "co.acme.test"
        version = "1.0.0"

        class Form:
            form_code = "packaged"
            title = "Packaged"
            version = 1
            fields = two_fields()
            channels = ("web",)
            answer_class = None
            bound_record_type = None
            numbering_code = None

        forms = (Form,)

    with open_uow(world.db) as uow:
        load_package_forms(uow, Command(actor="user:ada", source="test", scope="company"), Doc)
    mine = [e for e in world.events() if e["event_type"].startswith("Template.")]
    assert [e["event_type"] for e in mine] == ["Template.Created", "Template.Published"]
    assert all(e["payload"]["record_id"] == e["stream_id"] for e in mine)


@pytest.mark.parametrize(
    "refused",
    ["Template.Created", "Submission.Submitted", "IntakeCode.Issued", "Distribution.Issued"],
)
def test_a_create_whose_module_event_is_refused_leaves_no_record(
    world: World, monkeypatch: pytest.MonkeyPatch, refused: str
) -> None:
    template = world.template(form_code="daily-prestart")
    intake_template = world.intake_template()
    make = {
        "Template.Created": lambda: world.template(publish=False),
        "Submission.Submitted": lambda: world.submit(template=template),
        "IntakeCode.Issued": lambda: world.call(
            "ada",
            "IssueIntakeCode",
            code_hash=code_hash(new_code()),
            template_id=intake_template,
            heading="h",
            controller_role="controller",
            expires_on=world.days_from_now(3),
        ),
        "Distribution.Issued": lambda: world.call(
            "ada",
            "DistributeForm",
            form_code="daily-prestart",
            audience=["account:uma"],
            cadence="daily",
            active_from=world.days_from_now(0),
            heading="Daily pre-start",
        ),
    }[refused]
    before = (world.count(), world.count("cur_core_record"))
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "enforce")
    monkeypatch.setattr(pc, "check", lambda t, v, p: [("x", "refused")] if t == refused else [])
    with pytest.raises(pc.PayloadInvalid, match=refused):
        make()
    assert (world.count(), world.count("cur_core_record")) == before


def test_old_events_without_record_id_rebuild(
    world: World, db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "off")  # the old form is what is under test
    stream = new_ulid()
    created = {
        "record_type": "forms.Template",
        "key": "TPL-0901",
        "title": "Old",
        "description": None,
        "psets": {},
    }
    old = {
        "format_version": 2,
        "form_fields": two_fields(),
        "field_count": 2,
        "version": 1,
        "supersedes_id": None,
        "form_code": None,
        "bound_record_type": None,
        "answer_class": None,
        "intake": None,
        "purpose": None,
        "accepts_as": None,
        "feed_policy": "none",
    }
    with open_uow(db) as uow:
        uow.append(
            stream_id=stream,
            stream_type="forms.Template",
            scope="company",
            expected_version=0,
            events=[
                NewEvent(event_type="Record.Created", payload=created),
                NewEvent(event_type="Template.Created", payload=old),
            ],
            actor="user:ada",
            source="test",
            correlation_id=new_ulid(),
        )
    sql = f"SELECT * FROM {TEMPLATE_TABLE} ORDER BY id"
    before = world.rows(sql)
    assert [r["id"] for r in before] == [stream]
    rebuild_projections(db)
    assert world.rows(sql) == before
