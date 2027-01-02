"""What the forms module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``forms`` names ``spec``. This slice holds the record
types, their projectors and the seventeen commands (P2-FORMS S3 and S7c: eleven for templates,
submissions and review, four for intake; P2-SITEFORMS S4: two for distributions).
``forms.Submission`` is ``draft_only``: a form is filled and saved offline (``SaveFormDraft``,
``SubmitForm``); template, review and void commands are central. Its one hook is
``reports`` (``tl report``), and, from V3-F1a, ``read_routers`` (``routes.py``) and ``cli_groups``
(``cli.py``, ``tl form``; V3-F4: ``intake_routes.py`` and ``intake_cli.py``, ``tl intake``).
Its one ``confidential`` source classes a submission by its ``answer_class``
(``confidential.py``); the subject rows and the author-only draft rule are in
``tl_core.confidentiality``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from tl_core.modules import ModuleSpec, ProposableCommand, SubjectLink
from tl_core.projection.types import Projector
from tl_core.services.commands import Command

from tl_mod_forms import MODULE
from tl_mod_forms.commands import (
    AcceptFormSubmission,
    AcceptIntakeItem,
    DiscardFormDraft,
    DistributeForm,
    DraftFormTemplate,
    EditFormTemplate,
    IssueIntakeCode,
    PublishFormTemplate,
    RejectIntakeItem,
    RetireFormTemplate,
    ReturnFormSubmission,
    ReviseFormTemplate,
    RevokeIntakeCode,
    SaveFormDraft,
    SubmitForm,
    VoidFormSubmission,
    WithdrawDistribution,
)
from tl_mod_forms.confidential import CONFIDENTIAL
from tl_mod_forms.guards import submitted_or_later
from tl_mod_forms.handlers.distribution import (
    handle_distribute_form,
    handle_withdraw_distribution,
)
from tl_mod_forms.handlers.intake import (
    handle_accept_intake_item,
    handle_issue_intake_code,
    handle_reject_intake_item,
    handle_revoke_intake_code,
)
from tl_mod_forms.handlers.review import (
    handle_accept_form_submission,
    handle_return_form_submission,
    handle_void_form_submission,
)
from tl_mod_forms.handlers.submission import (
    handle_discard_form_draft,
    handle_save_form_draft,
    handle_submit_form,
)
from tl_mod_forms.handlers.template import (
    handle_draft_form_template,
    handle_edit_form_template,
    handle_publish_form_template,
    handle_retire_form_template,
    handle_revise_form_template,
)
from tl_mod_forms.lookups import reference_paths
from tl_mod_forms.names import (
    DISTRIBUTE,
    INTAKE_ISSUE,
    INTAKE_REVIEW,
    PROPOSE_SUBMISSION,
    RECORD_TYPES,
    REVIEW,
    SUBMISSION,
    SUBMIT,
    TEMPLATE_EDIT,
    TEMPLATE_PUBLISH,
    VOID_WORD,
)
from tl_mod_forms.projectors import (
    DistributionProjector,
    IntakeCodeProjector,
    IntakeItemProjector,
    SubmissionProjector,
    TemplateProjector,
)


@dataclass(frozen=True)
class FormsCommand:
    """A command, its handler and its fine access word (the API reads ``model`` and ``access``)."""

    model: type[Command]
    handler: Any  # Callable[[UnitOfWork, Any], CommandResult]
    access: str
    #: ``delegation``: ``eligible`` or ``excluded:<reason>`` (ADR-0029 decision 7)
    meta: Mapping[str, str] = field(default_factory=dict)


#: The word the API table (``tl_api.commands``) reads for the module's row type.
ApiCommand = FormsCommand

#: Not an agent's to file; a person acts directly (reasons in ``proposable_exclusions.toml``).
_RESERVED = {"delegation": "excluded:reserved"}

FORMS_COMMANDS: tuple[FormsCommand, ...] = (
    FormsCommand(DraftFormTemplate, handle_draft_form_template, TEMPLATE_EDIT, _RESERVED),
    FormsCommand(EditFormTemplate, handle_edit_form_template, TEMPLATE_EDIT, _RESERVED),
    FormsCommand(PublishFormTemplate, handle_publish_form_template, TEMPLATE_PUBLISH, _RESERVED),
    FormsCommand(ReviseFormTemplate, handle_revise_form_template, TEMPLATE_EDIT, _RESERVED),
    FormsCommand(RetireFormTemplate, handle_retire_form_template, TEMPLATE_PUBLISH, _RESERVED),
    FormsCommand(SaveFormDraft, handle_save_form_draft, SUBMIT, _RESERVED),
    FormsCommand(DiscardFormDraft, handle_discard_form_draft, SUBMIT, _RESERVED),
    FormsCommand(SubmitForm, handle_submit_form, SUBMIT, {"delegation": "eligible"}),
    FormsCommand(AcceptFormSubmission, handle_accept_form_submission, REVIEW, _RESERVED),
    FormsCommand(ReturnFormSubmission, handle_return_form_submission, REVIEW, _RESERVED),
    FormsCommand(VoidFormSubmission, handle_void_form_submission, VOID_WORD, _RESERVED),
    FormsCommand(IssueIntakeCode, handle_issue_intake_code, INTAKE_ISSUE, _RESERVED),
    FormsCommand(RevokeIntakeCode, handle_revoke_intake_code, INTAKE_ISSUE, _RESERVED),
    FormsCommand(AcceptIntakeItem, handle_accept_intake_item, INTAKE_REVIEW, _RESERVED),
    FormsCommand(RejectIntakeItem, handle_reject_intake_item, INTAKE_REVIEW, _RESERVED),
    FormsCommand(DistributeForm, handle_distribute_form, DISTRIBUTE, _RESERVED),
    FormsCommand(WithdrawDistribution, handle_withdraw_distribution, DISTRIBUTE, _RESERVED),
)

#: The life of a link that starts at the record (accept, decline, re-pin, verify, flag, retract).
LINK_LIFE = frozenset(
    {"AcceptLink", "DeclineLink", "RepinLink", "VerifyLink", "FlagLink", "RetractLink"}
)
#: A submission takes property values, links, files and the life of its links once it is submitted
#: (``guards.submitted_or_later``). Its fields and state change only through the module's commands:
#: not ``UpdateRecord``, ``VoidRecord`` or ``TransitionWorkflow`` (ADR-0010 addendum 1). A template
#: and the intake records take no generic command.
FORMS_GENERIC_COMMANDS = frozenset({"SetPsetValues", "AddLink", "AttachFile"}) | LINK_LIFE

#: What an agent may propose: a submission (``SubmitForm``). Accepting runs it as the accepting
#: person, who becomes its author and needs ``forms.submit`` (a ``user`` word). The other
#: sixteen commands are in ``tests/tools/proposable_exclusions.toml`` with the reason.
PROPOSABLE = (
    ProposableCommand(
        PROPOSE_SUBMISSION, SubmitForm, handle_submit_form, "user", reference_paths=reference_paths
    ),
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [
        TemplateProjector(),
        SubmissionProjector(),
        IntakeCodeProjector(),
        IntakeItemProjector(),
        DistributionProjector(),
    ]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # forms (P2-FORMS CR1). A submission is hidden when its subject is. An intake item is
        # hidden when its code's context is: item -> code (hop one) -> context (hop two). A
        # submission whose subject is a punch item follows the punch item's own subject on the
        # second hop; a chain deeper than the statement's two hops stops there (the record reached
        # on the last hop governs). A code with no context is its own subject, and no source
        # classes it.
        subjects=(
            SubjectLink(SUBMISSION, "cur_forms_submission", "id", "subject_id"),
            SubjectLink("forms.IntakeItem", "cur_forms_intake_item", "id", "code_id"),
            SubjectLink("forms.IntakeCode", "cur_forms_intake_code", "id", "context_id"),
        ),
        generic_commands={SUBMISSION: FORMS_GENERIC_COMMANDS},
        generic_guards={(SUBMISSION, c): submitted_or_later for c in FORMS_GENERIC_COMMANDS},
        proposable=PROPOSABLE,
        commands="tl_mod_forms.module:FORMS_COMMANDS",
        read_routers=("tl_mod_forms.routes:router", "tl_mod_forms.intake_routes:router"),
        cli_groups=("tl_mod_forms.cli:form_app", "tl_mod_forms.intake_cli:intake_app"),
        reports=("tl_mod_forms.report_rows:REPORTS",),
        tools=("tl_mod_forms.tools:register_tools",),
        # a schema package's `forms` section is written as Published templates at publish
        package_loaders=("tl_mod_forms.handlers.template:load_package_forms",),
        confidential=CONFIDENTIAL,
        # command name -> access word, from the module's own table (ADR-0021)
        command_words={c.model.__name__: c.access for c in FORMS_COMMANDS},
        # a form is filled and saved offline; the number is taken when it is submitted
        offline_drafts={SUBMISSION: frozenset({"SaveFormDraft", "SubmitForm"})},
    )
