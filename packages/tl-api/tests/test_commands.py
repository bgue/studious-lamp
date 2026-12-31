"""``POST /commands/{CommandName}``: the shared command models over HTTP."""

from __future__ import annotations

from typing import Any

import pytest
from tl_api.commands import COMMANDS, effective_access
from tl_core.services.queries import get_record_by_id
from tl_testkit import schema_facts
from tl_testkit.api.harness import ALICE, SCOPE, Harness


def post(h: Harness, name: str, body: dict[str, Any], actor: str = ALICE) -> Any:
    return h.client_for(actor).post(f"/commands/{name}", json=body)


def create(h: Harness, key: str = "REC-1", **extra: Any) -> dict[str, Any]:
    response = post(
        h,
        "CreateRecord",
        {"scope": SCOPE, "record_type": "core.Record", "title": "Valve", "key": key, **extra},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_every_command_in_the_table_has_a_route(harness: Harness) -> None:
    paths = harness.app.openapi()["paths"]
    assert {f"/commands/{spec.name}" for spec in COMMANDS} <= set(paths)
    # the core commands, the engineering module's (14) and the documents module's (34)
    # + the derivation pipeline (P1-I3), the cost (1) and schedule (6) modules (P1-I4), the
    # correspondence module's 28 (P1-I5), rules and actions (P1-I7 WS-A: 4 + 3 + 5 + 6 + 1) and
    # the thread messages (WS-B: 3), the 19 for RFIs and Commercial items (P1-I6) and the schema
    # registry (P1-I8: 13; AdoptSchemaSet: 14), the awp module (P2-I1: 25; P2-I2 IWP, scope
    # item commands: 10, the 4 constraint commands having left for the core; S3 sign-off, issue
    # and hold: 4; P2-I5 S2 progress and field lifecycle: 6; S4a weekly plan: 4) and the materials
    # module (P2-I3: 22 + the 2 take-off commands) and the 4 core constraint commands (P2-I2 C2)
    # and the quality module's six punch commands (P2-PUNCH S2) and the admin's StopAgent and
    # ResumeAgent (P2-X2 S3: 2) and the requisitions module's ten (P2-X4 S2: served from the hook)
    # and the scaffold module's nine (P2-I4B S1: register, design, erect, inspect, tag green,
    # release, modify, dismantle, remove) and the forms (15), permits (17), qr (3) modules and
    # the quality module's inspection commands (11), all served from the module hooks
    # and the models module's seven (P2-VP2 S4: register, add revision, retire, add scope,
    # retire scope; P2-MOD3 S1: CreateFromFragment, AttachView) and the schedule module's certify
    # command (P2-SCH2 S2: 1)
    counts = (
        20,
        14,
        24,
        10,
        1,
        6,
        28,
        4,
        3,
        5,
        6,
        1,
        3,
        19,
        14,
        25,
        10,
        4,
        6,
        4,
        24,
        4,
        6,
        2,
        10,
        len(schema_facts.kit_command_names()),  # the kit modules, from their kit.yaml
        15,
        17,
        3,
        11,
        7,
        1,
        20,  # the route (9) and assign (11) modules (P2-RT1 S3, P2-QUAL-U0b, P2-RT2A-S4, S5)
        6,  # the channel module's binding commands (P2-FIELD S2b)
        3,  # the channel module's relay commands (P2-FIELD S5)
        2,  # the forms module's distribution commands (P2-SITEFORMS S4)
        1,  # the requisitions module's FulfilRequisition (P2-REQ1 S3)
        1,  # the route module's ReconfigureTraveler (P2-RT2A S6a)
        1,  # the route module's SetTravelerLocation (P2-RT2A S6b)
    )
    assert len(COMMANDS) == sum(counts)


def test_create_record_returns_the_command_result(harness: Harness) -> None:
    result = create(harness)
    assert result["key"] == "REC-1" and result["version"] == 1
    assert result["events"][0]["event_type"] == "Record.Created"
    with harness.backend(True) as uow:
        assert get_record_by_id(uow, result["stream_id"]) is not None


def test_the_actor_comes_from_the_token_and_the_source_defaults_to_api(harness: Harness) -> None:
    result = post(
        harness,
        "CreateRecord",
        {"scope": SCOPE, "record_type": "core.Record", "title": "T", "key": "K-1"},
        actor="user:bob",
    ).json()
    event = result["events"][0]
    assert event["actor"] == "user:bob" and event["source"] == "api"


def test_a_client_may_name_its_source_but_not_its_actor(harness: Harness) -> None:
    ok = create(harness, "K-2", source="tui")
    assert ok["events"][0]["source"] == "tui"
    forged = post(
        harness,
        "CreateRecord",
        {
            "scope": SCOPE,
            "record_type": "core.Record",
            "title": "T",
            "key": "K-3",
            "actor": "user:x",
        },
    )
    assert forged.status_code == 422
    assert forged.json()["error"] == "validation_error"
    bad_source = post(
        harness,
        "CreateRecord",
        {"scope": SCOPE, "record_type": "core.Record", "title": "T", "key": "K-4", "source": "A b"},
    )
    assert bad_source.status_code == 422


def test_update_edit_and_psets_use_the_expected_version(harness: Harness) -> None:
    made = create(harness)
    sid = made["stream_id"]
    updated = post(
        harness,
        "UpdateRecord",
        {"scope": SCOPE, "stream_id": sid, "expected_version": 1, "changes": {"title": "New"}},
    )
    assert updated.status_code == 200 and updated.json()["version"] == 2
    stale = post(
        harness,
        "UpdateRecord",
        {"scope": SCOPE, "stream_id": sid, "expected_version": 1, "changes": {"title": "Other"}},
    )
    assert stale.status_code == 409
    assert stale.json()["error"] == "concurrency_conflict"
    edited = post(
        harness,
        "EditRecord",
        {
            "scope": SCOPE,
            "stream_id": sid,
            "expected_version": 2,
            "changes": {"description": "d"},
            "pset_edits": [],
        },
    )
    assert edited.status_code == 200 and edited.json()["version"] == 3


def test_service_errors_use_the_table(harness: Harness) -> None:
    create(harness)
    duplicate = post(
        harness,
        "CreateRecord",
        {"scope": SCOPE, "record_type": "core.Record", "title": "T", "key": "REC-1"},
    )
    assert (duplicate.status_code, duplicate.json()["error"]) == (409, "duplicate_key")
    missing = post(
        harness,
        "UpdateRecord",
        {"scope": SCOPE, "stream_id": "nope", "expected_version": 1, "changes": {"title": "x"}},
    )
    assert (missing.status_code, missing.json()["error"]) == (404, "record_not_found")
    unsupported = post(
        harness,
        "CreateRecord",
        {"scope": SCOPE, "record_type": "piping.Weld", "title": "T", "key": "W-1"},
    )
    assert (unsupported.status_code, unsupported.json()["error"]) == (
        422,
        "unsupported_record_type",
    )


def test_command_validators_still_run(harness: Harness) -> None:
    bad_scope = post(
        harness,
        "CreateRecord",
        {"scope": "everywhere", "record_type": "core.Record", "title": "T", "key": "K"},
    )
    assert bad_scope.status_code == 422 and bad_scope.json()["error"] == "validation_error"
    made = create(harness)
    blank = post(
        harness,
        "RetractLink",
        {"scope": SCOPE, "link_id": made["stream_id"], "reason": "  "},
    )
    assert blank.status_code == 422 and "reason" in blank.json()["message"]


def test_a_failed_command_writes_nothing(harness: Harness) -> None:
    made = create(harness)
    before = harness.backend.ledger.head_seq()
    post(
        harness,
        "EditRecord",
        {
            "scope": SCOPE,
            "stream_id": made["stream_id"],
            "expected_version": 1,
            "changes": {"title": "Changed"},
            "pset_edits": [{"pset": "no_such_pset", "layer": "standard", "values": {"a": 1}}],
        },
    )
    assert harness.backend.ledger.head_seq() == before  # atomic: the title change rolled back


def test_links_and_the_workflow_through_commands(harness: Harness) -> None:
    a = create(harness, "A-1")
    b = create(harness, "B-1")
    link = post(
        harness,
        "AddLink",
        {
            "scope": SCOPE,
            "from_id": a["stream_id"],
            "to_id": b["stream_id"],
            "relation": "requires",
        },
    )
    assert link.status_code == 200, link.text
    retract = post(
        harness,
        "RetractLink",
        {"scope": SCOPE, "link_id": link.json()["stream_id"], "reason": "mistake"},
    )
    assert retract.status_code == 200, retract.text
    submitted = post(
        harness,
        "TransitionWorkflow",
        {
            "scope": SCOPE,
            "stream_id": a["stream_id"],
            "expected_version": 1,
            "transition": "submit",
        },
    )
    assert submitted.status_code == 200, submitted.text
    blocked = post(
        harness,
        "TransitionWorkflow",
        {
            "scope": SCOPE,
            "stream_id": a["stream_id"],
            "expected_version": submitted.json()["version"],
            "transition": "approve",
        },
    )
    assert blocked.status_code == 409 and blocked.json()["error"] == "guard_failed"
    assert any(not r["passed"] for r in blocked.json()["results"])


@pytest.mark.parametrize("spec", COMMANDS, ids=lambda s: s.name)
def test_a_command_with_no_body_is_a_422_not_a_500(harness: Harness, spec) -> None:  # type: ignore[no-untyped-def]
    response = harness.client.post(f"/commands/{spec.name}", json={})
    if effective_access(spec) in ("admin", "controller"):  # a dev-token person holds neither
        assert response.status_code == 403 and response.json()["error"] == "forbidden"
        return
    assert response.status_code == 422 and response.json()["error"] == "validation_error"


def test_the_controller_actions_are_exactly_the_commands_marked_controller() -> None:
    """The authorizer's list (ADR-0013) is derived from the typed table; this pins them."""
    from tl_api.commands import controller_actions

    assert controller_actions() == {
        f"control.command.{name}"
        for name in (
            "SetDocumentConfidentiality",
            "SupersedeDocument",
            "VoidDocument",
            "IssueRevision",
            "SupersedeRevision",
            "RegisterSignedRendition",
            "ReplaceSignedRendition",
            "IssueTransmittal",
            "RecordReviewOutcomeOnBehalf",
            "OverrideReviewOutcome",
            "PublishDerivedDocuments",
            "VoidDerivedDocument",
            # the correspondence module (P1-I5)
            "IssueCorrespondence",
            "VoidCorrespondence",
            "SupersedeCorrespondence",
            "SetCorrespondenceConfidentiality",
            "GrantClearance",
            "WithdrawClearance",
            "SweepClocks",
            "RegisterParty",
            "AddContact",
            "EndContact",
            "RetireParty",
            "DefineClause",
            "RetireClause",
            "DefineSchedule",
            "PublishScheduleSnapshot",
            "VoidScheduleSnapshot",
            # RFIs and Commercial items (P1-I6): issuing, escalating and all Commercial acts
            "IssueTechnical",
            "EscalateTechnical",
            "RaiseCommercial",
            "UpdateCommercial",
            "SubmitCommercial",
            "ReviewCommercial",
            "ReturnCommercial",
            "IssueCommercial",
            "AssessCommercial",
            "CloseCommercial",
            "ReferCommercialToLegal",
            # the technical register (P2-REGISTER S5): the class of an item and its subtree
            "SetItemClass",
            "ReviseRegisterItem",
            "SupersedeItem",
            "VoidItem",
            "ApplyRegisterImport",
            "WithdrawCertificate",  # P2-COMPLETIONS S10: completions.cert.sign
            # the schema registry: a project's superuser adopts an optional set
            "AdoptSchemaSet",
            # the awp module (P2-I1): fine words that read as the table word controller
            "DefineWbsNode",
            "ReviseWbsNode",
            "RetireWbsNode",
            "ReinstateWbsNode",
            "MapWbsToCostCodes",
            "DefinePathOfConstruction",
            "MoveCwaInPath",
            "RetireCwa",
            "ReleaseCwp",
            "ReturnCwp",
            "CloseCwp",
            # the requisitions module (P2-X4 S2): served from the module hook
            "ApproveRequisition",
            "RejectRequisition",
            "ScheduleWorkOrder",
            "AssignWorkOrder",
            "CloseWorkOrder",
            "ReopenCwp",
            "VoidCwp",
            "VoidExternalPackage",
            # the awp module (P2-I2): the cancel of an IWP reads as the word awp.void
            "CancelIwp",
            # P2-I2 S3: sign-off, issue and hold of an IWP
            "SignOffIwp",
            "IssueIwp",
            "HoldIwp",
            "ReleaseHold",
            # P2-I5 S4a: closing a week writes its PPC (awp.week.close)
            "CloseWeek",
            # the materials module (P2-I3): the library, the location tree, the stock write-offs,
            # the voiding of a receipt and the take-off publish
            "DefineItem",
            "ReviseItem",
            "RetireItem",
            "DefineLocation",
            "ReviseLocation",
            "RetireLocation",
            "VoidReceipt",
            "AdjustStock",
            "ScrapStock",
            "PublishDerivedMto",
            # the quality module (P2-PUNCH): verify, reopen and void are controller words
            "VerifyPunchItem",
            "ReopenPunchItem",
            "VoidPunchItem",
            # the scaffold module (P2-I4B S1): tagging a scaffold green is a controller word
            "TagScaffoldGreen",
            # forms, qr, quality inspections and permits (served from the module hooks)
            "PublishFormTemplate",
            "RetireFormTemplate",
            "AcceptFormSubmission",
            "ReturnFormSubmission",
            "VoidFormSubmission",
            "IssueIntakeCode",
            "RevokeIntakeCode",
            "AcceptIntakeItem",
            "RejectIntakeItem",
            "DistributeForm",
            "WithdrawDistribution",
            "RevokeScanCode",
            "PublishChecklist",
            "ReviseChecklist",
            "RetireChecklist",
            "VerifyInspection",
            "CancelInspection",
            "ApprovePermit",
            "RejectPermit",
            "IssuePermit",
            "ResumePermit",
            "ClosePermit",
            "CancelPermit",
            "VerifyIsolation",
            # the models module (P2-VP2 S4)
            "RetireModel",
            "RetireScope",
            # the schedule module (P2-SCH2 S2): certifying reads as the word schedule.certify
            "CertifyScheduleSnapshot",
            # route and assign (P2-RT1 S3): confirming, refusing and lifting a hold sign off work
            "ConfirmStep",
            "RefuseStep",
            "LiftHold",
            "ConfirmAssignment",
            # P2-QUAL-U0b: waive, add a step, void
            "WaiveStep",
            "AddStep",
            "VoidTraveler",
            # P2-RT2A S6a
            "ReconfigureTraveler",
            # P2-QUAL-Q3a: voiding an issue
            "VoidIssue",
            # P2-QUAL-U4a: the instrument register's controlling acts
            "RecordCalibration",
            "FailCalibration",
            "RetireInstrument",
            # P2-RT2A S2: the crew
            "FormCrew",
            "AddCrewMember",
            "EndCrewMember",
            "SetForeman",
            "DisbandCrew",
        )
    }
    assert {s.name for s in COMMANDS if effective_access(s) == "controller"} == {
        a.removeprefix("control.command.") for a in controller_actions()
    }


def test_the_core_and_engineering_admin_commands_are_not_controller_commands() -> None:
    """RecordTag, the registry and the link recovery commands stay the admin's (ADR-0013)."""
    stay_admin = {s.name for s in COMMANDS if s.access == "admin"}
    assert {"AdminFlagLink", "AdminRetractLink", "RecordTag", "RegisterCodeList"} <= stay_admin


def test_an_unknown_access_value_is_refused_when_the_spec_is_built_so_it_fails_closed() -> None:
    from tl_api.commands import CommandSpec, action_for
    from tl_core.auth.access_words import AccessWordError
    from tl_core.services.commands import CreateRecord
    from tl_core.services.records import handle_create_record

    known = {"admin": "admin.command.", "controller": "control.command.", "user": "command."}
    for access, prefix in known.items():
        spec = CommandSpec(CreateRecord, handle_create_record, access, module="documents")
        assert action_for(spec) == f"{prefix}CreateRecord"
    assert action_for(CommandSpec(CreateRecord, handle_create_record, "company")) == (
        "command.CreateRecord"
    )
    # a fine word is read as its table word: a controlling one is a control.command action
    fine = CommandSpec(CreateRecord, handle_create_record, "awp.cwp.release", module="awp")
    assert action_for(fine) == "control.command.CreateRecord"
    for typo in ("Controller", "control", "", "admn"):
        with pytest.raises(AccessWordError):  # a start-up error, not an open door
            CommandSpec(CreateRecord, handle_create_record, typo)


def test_a_controller_command_with_no_module_is_a_start_up_error() -> None:
    """Nothing could say who holds the word (ADR-0021); the core list of exceptions is empty."""
    from tl_api.commands import CORE_CONTROLLER_COMMANDS, CommandSpec
    from tl_core.services.commands import CreateRecord
    from tl_core.services.records import handle_create_record

    assert CORE_CONTROLLER_COMMANDS == frozenset()
    with pytest.raises(ValueError, match="controller command with no module"):
        CommandSpec(CreateRecord, handle_create_record, "controller")
