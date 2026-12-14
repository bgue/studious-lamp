"""The create commands of the web without the terminal: what a create form asks and how it builds.

``CREATE_UI`` is the sibling of ``ACTION_UI`` (``action_ui``) for a command that makes a record
(ADR-0033 decision 8). One row per create form, keyed by ``(command, variant)``: ``variant`` picks
one form of a command that has several (``RaiseRequisition`` has ``labor``, ``material`` and
``general``). A row names the page (the log slug) that offers the form, the module's read word (a
person who lacks it on the project gets the 404 page, hidden is missing), the questions
(``FormField``, with the kinds ``number``, ``date`` and ``record``) and ``build``, which turns the
answers into the command model with the placeholder ``ENVELOPE``; ``action_ui.stamp`` puts the real
actor and the project scope on it just before it is run.

``build`` never takes the requester or any other person from the answers: the actor of the command
is the requester. A ``record`` answer reaches ``build`` as the record's id, and an empty optional
answer as ``""``. Nothing here imports ``textual``, ``tl_tui.widgets`` or any other terminal module,
so the web client uses the same table. The table ships empty; each form is one literal row added
by its own ticket.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from tl_core.services.commands import Command
from tl_mod_correspondence.handlers.technical import RaiseTechnical
from tl_mod_quality.commands import PlanInspection, RaisePunchItem
from tl_mod_requisitions.commands import RaiseRequisition

from tl_tui.action_ui import ENVELOPE, FormField

__all__ = ["CREATE_UI", "CreateUi"]


@dataclass(frozen=True, kw_only=True)
class CreateUi:
    """How one create form is presented: what it asks and how the command is built.

    Every field is a keyword, so a row reads the same whatever the order here."""

    command: str  # a command name, as in ``ACTION_UI``
    variant: str = ""  # one form of a command that has several ("labor", "material", "general")
    label: str  # "Raise a labour requisition"
    page: str  # the log slug where the form is offered ("requisitions")
    view_word: str  # the module's read word ("requisitions.view"), for the hidden-project rule
    fields: tuple[FormField, ...]
    build: Callable[[dict[str, str]], Command]  # answers -> command model with the ENVELOPE
    #: field name -> "link_record_id" or "location_text": what a fragment's prefill fills in
    prefill: Mapping[str, str] = field(default_factory=dict)


#: The fields every requisition form shares (the same questions, the same words).
PRIORITIES = ("low", "normal", "high", "urgent")
PRIORITY_FIELD = FormField(
    "priority", "Priority", kind="choice", choices=PRIORITIES, default="normal"
)
NEED_BY_FIELD = FormField("need_by", "Needed by", kind="date", required=False)
FOR_FIELD = FormField(
    "for_record_id", "For", kind="record", record_types=("awp.IWP", "awp.CWP"), required=False
)

# Each form ticket adds its build function under its own marker and its row in ``CREATE_UI`` under
# its own marker, and nothing else in this file, so three tickets merge without a conflict.
# --- build functions: T01a labour (marker)


def build_labour(answers: dict[str, str]) -> RaiseRequisition:
    body = {
        "kind": "labor",
        "subject": answers["subject"],
        "craft": answers["craft"],
        "headcount": answers["headcount"],
        "start_date": answers["start_date"],
        "end_date": answers["end_date"],
        "priority": answers["priority"],
    }
    return RaiseRequisition.model_validate(
        {**ENVELOPE, "requisition": body, "for_record_id": answers["for_record_id"] or None}
    )


# --- build functions: T01b material (marker)
def build_material(answers: dict[str, str]) -> RaiseRequisition:
    body = {
        "kind": "material",
        "subject": answers["subject"],
        "need_by": answers["need_by"] or None,
        "priority": answers["priority"],
        "lines": [{"item_id": answers["item_id"], "qty": answers["qty"], "uom": answers["uom"]}],
    }
    return RaiseRequisition.model_validate(
        {**ENVELOPE, "requisition": body, "for_record_id": answers["for_record_id"] or None}
    )


# --- build functions: T01c general (marker)
def build_general(answers: dict[str, str]) -> RaiseRequisition:
    body = {
        "kind": "general",
        "subject": answers["subject"],
        "general_type": answers["general_type"],
        "need_by": answers["need_by"] or None,
        "priority": answers["priority"],
    }
    return RaiseRequisition.model_validate(
        {**ENVELOPE, "requisition": body, "for_record_id": answers["for_record_id"] or None}
    )


# --- build functions: T14 punch (marker)
def build_punch(answers: dict[str, str]) -> RaisePunchItem:
    return RaisePunchItem.model_validate(
        {
            **ENVELOPE,
            "subject": answers["subject"],
            "description": answers["description"] or None,
            "area": answers["area"] or None,
            "system": answers["system"] or None,
            "due_on": answers["due_on"] or None,
            "category": answers["category"],
        }
    )


# --- build functions: T4b inspection (marker)
def build_inspection(answers: dict[str, str]) -> PlanInspection:
    return PlanInspection.model_validate(
        {
            **ENVELOPE,
            "title": answers["title"],
            "subject_id": answers["subject_id"],
            "point": answers["point"],
            "for_iwp_id": None,
            "area": answers["area"] or None,
            "planned_on": answers["planned_on"] or None,
        }
    )


# --- build functions: T14b rfi (marker)
def build_rfi(answers: dict[str, str]) -> RaiseTechnical:
    return RaiseTechnical.model_validate(
        {
            **ENVELOPE,
            "subtype": "rfi",
            "subject": answers["subject"],
            "question": answers["question"],
            "proposed_solution": answers["proposed_solution"] or None,
            "discipline": answers["discipline"] or None,
            "required_by": answers["required_by"] or None,
            "potential_cost_impact": answers["potential_cost_impact"],
            "potential_schedule_impact": answers["potential_schedule_impact"],
        }
    )


#: ``(command, variant)`` -> the form. Literal entries, one per form ticket.
CREATE_UI: Mapping[tuple[str, str], CreateUi] = {
    # --- rows: T01a labour (marker)
    ("RaiseRequisition", "labor"): CreateUi(
        command="RaiseRequisition",
        variant="labor",
        label="Raise a labour requisition",
        page="requisitions",
        view_word="requisitions.view",
        fields=(
            FormField("subject", "Subject"),
            FormField("craft", "Craft"),
            FormField("headcount", "Headcount", kind="number"),
            FormField("start_date", "Start date", kind="date"),
            FormField("end_date", "End date", kind="date"),
            PRIORITY_FIELD,
            FOR_FIELD,
        ),
        build=build_labour,
        prefill={"for_record_id": "link_record_id"},
    ),
    # --- rows: T01b material (marker)
    ("RaiseRequisition", "material"): CreateUi(
        command="RaiseRequisition",
        variant="material",
        label="Raise a material requisition",
        page="requisitions",
        view_word="requisitions.view",
        fields=(
            FormField("subject", "Subject"),
            FormField("item_id", "Item id"),
            FormField("qty", "Quantity", kind="number"),
            FormField("uom", "Unit"),
            NEED_BY_FIELD,
            PRIORITY_FIELD,
            FOR_FIELD,
        ),
        build=build_material,
        prefill={"for_record_id": "link_record_id"},
    ),
    # --- rows: T01c general (marker)
    ("RaiseRequisition", "general"): CreateUi(
        command="RaiseRequisition",
        variant="general",
        label="Raise a general requisition",
        page="requisitions",
        view_word="requisitions.view",
        fields=(
            FormField("subject", "Subject"),
            FormField(
                "general_type",
                "Type",
                kind="choice",
                choices=("crane_lift", "hot_work_support", "other"),
            ),
            NEED_BY_FIELD,
            PRIORITY_FIELD,
            FOR_FIELD,
        ),
        build=build_general,
        prefill={"for_record_id": "link_record_id"},
    ),
    # --- rows: T14 punch (marker)
    ("RaisePunchItem", ""): CreateUi(
        command="RaisePunchItem",
        label="Raise a punch item",
        page="punch",
        view_word="quality.view",
        fields=(
            FormField("subject", "Subject"),
            FormField("description", "Description", kind="text", required=False),
            FormField("area", "Area", required=False),
            FormField("system", "System", required=False),
            FormField("due_on", "Due on", kind="date", required=False),
            FormField("category", "Category", kind="choice", choices=("A", "B", "C"), default="B"),
            FormField("photo", "Photos", kind="photo", required=False),
        ),
        build=build_punch,
        prefill={"area": "location_text"},
    ),
    # --- rows: T14b rfi (marker)
    ("RaiseTechnical", "rfi"): CreateUi(
        command="RaiseTechnical",
        variant="rfi",
        label="Raise an RFI",
        page="rfi",
        view_word="correspondence.view",
        fields=(
            FormField("subject", "Subject"),
            FormField("question", "Question", kind="text"),
            FormField("proposed_solution", "Proposed solution", kind="text", required=False),
            FormField("discipline", "Discipline", required=False),
            FormField("required_by", "Answer needed by", kind="date", required=False),
            FormField(
                "potential_cost_impact",
                "Cost impact",
                kind="choice",
                choices=("yes", "no", "unknown"),
                default="unknown",
            ),
            FormField(
                "potential_schedule_impact",
                "Schedule impact",
                kind="choice",
                choices=("yes", "no", "unknown"),
                default="unknown",
            ),
            FormField("photo", "Photos", kind="photo", required=False),
        ),
        build=build_rfi,
    ),
    # --- rows: T4b inspection (marker)
    ("PlanInspection", ""): CreateUi(
        command="PlanInspection",
        label="Plan an inspection",
        page="inspections",
        view_word="quality.view",
        fields=(
            FormField("title", "Title"),
            FormField(
                "subject_id",
                "Subject",
                kind="record",
                record_types=("awp.IWP", "awp.CWP"),
            ),
            FormField(
                "point",
                "Point",
                kind="choice",
                choices=("hold", "witness", "review", "surveillance"),
                default="review",
            ),
            FormField("area", "Area", required=False),
            FormField("planned_on", "Planned on", kind="date", required=False),
        ),
        build=build_inspection,
        prefill={"subject_id": "link_record_id", "area": "location_text"},
    ),
}
