"""What the quality module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``quality`` in this package's ``pyproject.toml`` names
``spec``. The platform calls it once per process. ``PunchItem`` is ``draft_only``: a walkdown raises
items offline (``RaisePunchItem`` is the draft); clearing, verifying, reopening and voiding are
central. ``Inspection`` is ``draft_only`` too: ``RecordInspectionResult`` is its draft. The
``commands`` hook names ``QUALITY_COMMANDS``: the six punch commands then the eleven of checklists
and inspections, then ``RaiseIssue``, ``EditIssue``, ``VoidIssue``, the five step commands of an
issue and the five of an instrument. ``PUNCH_COMMANDS`` stays as it was (the
terminal's embedded client imports it).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tl_core.actions import ViewerAware
from tl_core.kit.engine import KitRow, command_rows
from tl_core.kit.hooks import KitHooks
from tl_core.modules import ModuleSpec, ProposableCommand, SubjectLink
from tl_core.projection.types import Projector
from tl_core.services.commands import Command

from tl_mod_quality import MODULE
from tl_mod_quality._kit import KIT, RaiseIssue
from tl_mod_quality._kit import MODELS as KIT_MODELS
from tl_mod_quality.actions import (
    inspection_actions,
    instrument_actions,
    issue_actions,
    punch_actions,
)
from tl_mod_quality.commands import (
    CancelInspection,
    ClearPunchItem,
    CreateChecklist,
    EditChecklist,
    EditPunchItem,
    PlanInspection,
    PublishChecklist,
    RaisePunchItem,
    RecordInspectionResult,
    ReinspectInspection,
    ReopenPunchItem,
    RetireChecklist,
    ReviseChecklist,
    ScheduleInspection,
    VerifyInspection,
    VerifyPunchItem,
    VoidPunchItem,
)
from tl_mod_quality.guards import (
    issue_open,
    not_cancelled,
    not_retired,
    not_retired_instrument,
    not_void,
)
from tl_mod_quality.handlers.checklist import (
    handle_create_checklist,
    handle_edit_checklist,
    handle_publish_checklist,
    handle_retire_checklist,
    handle_revise_checklist,
)
from tl_mod_quality.handlers.inspection import (
    handle_cancel_inspection,
    handle_plan_inspection,
    handle_record_inspection_result,
    handle_reinspect_inspection,
    handle_schedule_inspection,
    handle_verify_inspection,
)
from tl_mod_quality.handlers.instrument import APPLY as INSTRUMENT_APPLY
from tl_mod_quality.handlers.instrument import HOOKS as INSTRUMENT_HOOKS
from tl_mod_quality.handlers.issue import (
    handle_edit_issue,
    handle_raise_issue,
    handle_void_issue,
)
from tl_mod_quality.handlers.issue_steps import (
    handle_record_issue_step,
    handle_refuse_issue_step,
    handle_reopen_issue_step,
    handle_sign_issue_step,
    handle_waive_issue_step,
)
from tl_mod_quality.handlers.punch import (
    handle_clear_punch_item,
    handle_edit_punch_item,
    handle_raise_punch_item,
    handle_reopen_punch_item,
    handle_verify_punch_item,
    handle_void_punch_item,
)
from tl_mod_quality.names import (
    CHECKLIST,
    CHECKLIST_EDIT,
    CHECKLIST_PUBLISH,
    CLEAR,
    EDIT,
    INSPECTION,
    INSPECTION_CANCEL,
    INSPECTION_PLAN,
    INSPECTION_RECORD,
    INSPECTION_VERIFY,
    INSTRUMENT,
    ISSUE,
    ISSUE_TABLE,
    PUNCH_ITEM,
    RAISE,
    RECORD_TYPES,
    REOPEN,
    VERIFY,
    VOID_WORD,
)
from tl_mod_quality.projectors import (
    ChecklistProjector,
    InspectionProjector,
    IssueProjector,
    PunchItemProjector,
)


@dataclass(frozen=True)
class PunchCommand:
    """A command, its handler and its fine access word (the API reads ``model`` and ``access``)."""

    model: type[Command]
    handler: Any  # Callable[[UnitOfWork, Any], CommandResult]
    access: str


#: The word the API table (``tl_api.commands``) reads for the module's row type.
ApiCommand = PunchCommand

PUNCH_COMMANDS: tuple[PunchCommand, ...] = (
    PunchCommand(RaisePunchItem, handle_raise_punch_item, RAISE),
    PunchCommand(EditPunchItem, handle_edit_punch_item, EDIT),
    PunchCommand(ClearPunchItem, handle_clear_punch_item, CLEAR),
    PunchCommand(VerifyPunchItem, handle_verify_punch_item, VERIFY),
    PunchCommand(ReopenPunchItem, handle_reopen_punch_item, REOPEN),
    PunchCommand(VoidPunchItem, handle_void_punch_item, VOID_WORD),
)

#: Checklists and inspections (P2-INSP S2). The word of each is a ``quality.checklist.*`` or
#: ``quality.inspection.*`` word of ``schema/settings/access-words.yaml``.
INSP_COMMANDS: tuple[PunchCommand, ...] = (
    PunchCommand(CreateChecklist, handle_create_checklist, CHECKLIST_EDIT),
    PunchCommand(EditChecklist, handle_edit_checklist, CHECKLIST_EDIT),
    PunchCommand(PublishChecklist, handle_publish_checklist, CHECKLIST_PUBLISH),
    PunchCommand(RetireChecklist, handle_retire_checklist, CHECKLIST_PUBLISH),
    PunchCommand(ReviseChecklist, handle_revise_checklist, CHECKLIST_PUBLISH),
    PunchCommand(PlanInspection, handle_plan_inspection, INSPECTION_PLAN),
    PunchCommand(ScheduleInspection, handle_schedule_inspection, INSPECTION_PLAN),
    PunchCommand(RecordInspectionResult, handle_record_inspection_result, INSPECTION_RECORD),
    PunchCommand(VerifyInspection, handle_verify_inspection, INSPECTION_VERIFY),
    PunchCommand(ReinspectInspection, handle_reinspect_inspection, INSPECTION_PLAN),
    PunchCommand(CancelInspection, handle_cancel_inspection, INSPECTION_CANCEL),
)

#: The hooks of both records declared in ``kit.yaml`` (ADR-0050): the issue's commands are written
#: by hand, the instrument's are the kit's with these rules.
KIT_HOOKS = KitHooks(
    commands=INSTRUMENT_HOOKS,
    events=INSTRUMENT_APPLY,
    handlers={
        "RaiseIssue": handle_raise_issue,
        "EditIssue": handle_edit_issue,
        "VoidIssue": handle_void_issue,
        "RecordIssueStep": handle_record_issue_step,
        "SignIssueStep": handle_sign_issue_step,
        "RefuseIssueStep": handle_refuse_issue_step,
        "ReopenIssueStep": handle_reopen_issue_step,
        "WaiveIssueStep": handle_waive_issue_step,
    },
)
#: Their rows carry the delegation mark, so a change of it is a change of the declaration.
KIT_COMMANDS = command_rows(KIT, KIT_MODELS, KIT_HOOKS)

#: The table the ``commands`` hook names: every command of the module.
QUALITY_COMMANDS: tuple[PunchCommand | KitRow, ...] = (
    *PUNCH_COMMANDS,
    *INSP_COMMANDS,
    *KIT_COMMANDS,
)

#: The life of a link that starts at the record (accept, decline, re-pin, verify, flag, retract).
LINK_LIFE = frozenset(
    {"AcceptLink", "DeclineLink", "RepinLink", "VerifyLink", "FlagLink", "RetractLink"}
)
#: A punch item takes property values, links, files and the life of its links until it is Void
#: (``guards.not_void``); a checklist and an inspection take the same until Retired or Cancelled
#: (``guards.not_retired``, ``guards.not_cancelled``). Their fields and state change only through
#: the module's commands: not ``UpdateRecord``, ``VoidRecord`` or ``TransitionWorkflow``
#: (ADR-0010 addendum 1).
PUNCH_GENERIC_COMMANDS = frozenset({"SetPsetValues", "AddLink", "AttachFile"}) | LINK_LIFE
#: An issue takes links, files and the life of its links while it is Open (``guards.issue_open``),
#: an instrument until it is Retired: no property values and no ``VoidRecord``.
ISSUE_GENERIC_COMMANDS = frozenset({"AddLink", "AttachFile"}) | LINK_LIFE

#: What an agent may propose (ADR-0014 section 8, ADR-0027): a new punch item, a planned
#: inspection and a new issue. Accepting runs ``RaisePunchItem``, ``PlanInspection`` or
#: ``RaiseIssue`` as the accepting person, who needs the command's word (all ``user`` words). The
#: other commands are in ``tests/tools/proposable_exclusions.toml`` with the reason.
PROPOSABLE = (
    ProposableCommand("propose_punch_item", RaisePunchItem, handle_raise_punch_item, "user"),
    ProposableCommand("propose_inspection", PlanInspection, handle_plan_inspection, "user"),
    ProposableCommand("propose_issue", RaiseIssue, handle_raise_issue, "user"),
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [
        PunchItemProjector(),
        ChecklistProjector(),
        InspectionProjector(),
        IssueProjector(KIT, KIT_HOOKS),
    ]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        subjects=(
            SubjectLink(PUNCH_ITEM, "cur_quality_punch_item", "id", "source_id"),
            # inspections (P2-INSP S2): an inspection is hidden when its subject is, as a punch
            # item is hidden through its source; a punch item a failed answer raises has the same
            # subject. The handlers plan and reinspect only against a subject at most one hop deep
            # (``subject_chain.require_depth``, P2-QUAL U2c; a constraint and a record with a
            # second subject count as too deep, a chain with no record that can be restricted as
            # none). A failed result is never refused: its punch items on an old, deeper
            # inspection are a known limit.
            SubjectLink(INSPECTION, "cur_quality_inspection", "id", "subject_id"),
            # an issue is hidden with the root it stores (ADR-0050 d4); the kit record declares it
            # ``with_record``, which a hand-written spec states here
            SubjectLink(ISSUE, ISSUE_TABLE, "id", "subject_id"),
        ),
        kit=KIT,
        traveler_subjects=("tl_mod_quality.traveler_subject:ISSUE_SUBJECT",),
        generic_commands={
            PUNCH_ITEM: PUNCH_GENERIC_COMMANDS,
            CHECKLIST: PUNCH_GENERIC_COMMANDS,
            INSPECTION: PUNCH_GENERIC_COMMANDS,
            ISSUE: ISSUE_GENERIC_COMMANDS,
            INSTRUMENT: ISSUE_GENERIC_COMMANDS,
        },
        generic_guards={
            **{(PUNCH_ITEM, c): not_void for c in PUNCH_GENERIC_COMMANDS},
            **{(CHECKLIST, c): not_retired for c in PUNCH_GENERIC_COMMANDS},
            **{(INSPECTION, c): not_cancelled for c in PUNCH_GENERIC_COMMANDS},
            **{(ISSUE, c): issue_open for c in ISSUE_GENERIC_COMMANDS},
            **{(INSTRUMENT, c): not_retired_instrument for c in ISSUE_GENERIC_COMMANDS},
        },
        proposable=PROPOSABLE,
        actions={
            PUNCH_ITEM: ViewerAware(punch_actions),
            INSPECTION: ViewerAware(inspection_actions),
            ISSUE: ViewerAware(issue_actions),
            INSTRUMENT: instrument_actions,
        },
        detail_sections={INSTRUMENT: "tl_mod_quality.calibration:instrument_sections"},
        # command name -> access word, from the module's own table (ADR-0021)
        command_words={c.model.__name__: c.access for c in QUALITY_COMMANDS},
        commands="tl_mod_quality.module:QUALITY_COMMANDS",
        read_routers=("tl_api.routes.punch:router", "tl_api.routes.insp:router"),
        tools=(
            "tl_mcp.punch_tools:register_punch_tools",
            "tl_mcp.insp_tools:register_insp_tools",
            "tl_mcp.issue_tools:register_issue_tools",
        ),
        cli_groups=("tl_cli.punch:app", "tl_cli.insp:app", "tl_cli.checklist:app"),
        reports=("tl_mod_quality.report_rows:REPORTS",),
        # a walkdown raises items offline; each is numbered when it syncs (offline classes)
        offline_drafts={
            PUNCH_ITEM: frozenset({"RaisePunchItem"}),
            INSPECTION: frozenset({"RecordInspectionResult"}),
        },
    )
