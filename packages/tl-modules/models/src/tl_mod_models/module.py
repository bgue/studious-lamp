"""What the Models module gives the platform (``tl_core.modules``; ADR-0029).

The entry point ``throughline.modules`` / ``models`` names ``spec``. Seven commands, each marked
excluded from delegation in its row (authorization is closed for agents: no command word of this
module is an agent word), a CLI group, the confidential source of an external model, and the read
router of the models list and detail (``read_routers``, P2-VP2-T10), the guard of the ``xref`` pset
write (``pset_guards``, P2-MOD2 S6), and the three read-only tools (``tools``, P2-MOD2 S5).
"""

from __future__ import annotations

from tl_core.modules import ConfidentialSource, ModuleCommand, ModuleSpec, ProposableCommand
from tl_core.projection.types import Projector

from tl_mod_models import MODULE
from tl_mod_models.commands import (
    AddModelRevision,
    AddScope,
    RegisterModel,
    RetireModel,
    RetireScope,
)
from tl_mod_models.create_from_fragment import AttachView, CreateFromFragment
from tl_mod_models.handlers import (
    handle_add_model_revision,
    handle_add_scope,
    handle_attach_view,
    handle_create_from_fragment,
    handle_register_model,
    handle_retire_model,
    handle_retire_scope,
)
from tl_mod_models.names import (
    ANNOTATE,
    MODEL,
    MODEL_TABLE,
    RECORD_TYPES,
    REGISTER,
    RETIRE,
    VIEWPOINT,
)
from tl_mod_models.projectors import (
    ModelProjector,
    RevisionProjector,
    ScopeProjector,
    ViewpointProjector,
)

_ACCESS = {"delegation": "excluded:access"}
_RESERVED = {"delegation": "excluded:reserved"}

COMMANDS: tuple[ModuleCommand, ...] = (
    ModuleCommand(MODULE, RegisterModel, handle_register_model, REGISTER, meta=_ACCESS),
    ModuleCommand(MODULE, AddModelRevision, handle_add_model_revision, REGISTER, meta=_ACCESS),
    ModuleCommand(MODULE, RetireModel, handle_retire_model, RETIRE, meta=_RESERVED),
    ModuleCommand(MODULE, AddScope, handle_add_scope, REGISTER, meta=_ACCESS),
    ModuleCommand(MODULE, RetireScope, handle_retire_scope, RETIRE, meta=_RESERVED),
    ModuleCommand(MODULE, CreateFromFragment, handle_create_from_fragment, ANNOTATE, meta=_ACCESS),
    ModuleCommand(MODULE, AttachView, handle_attach_view, ANNOTATE, meta=_ACCESS),
)

#: What an agent may propose: the create of a record at a place. Accepting runs the command as the
#: accepting person, who needs ``models.annotate`` and the target's own word. The MCP tool is a
#: later piece (P2-MOD3 T6): until it exists the row names no agent tool (every ``agent_tool`` row
#: needs a tool, ``test_mcp_write_tools``), and T6 flips ``agent_tool`` in this one place.
PROPOSABLE = (
    ProposableCommand(
        "propose_create_from_fragment",
        CreateFromFragment,
        handle_create_from_fragment,
        "user",
        agent_tool=False,
    ),
)

#: An external model is its own subject and has a class (null is ``internal``); a stored model is
#: hidden with its document, a revision, scope and viewpoint with their model (``SUBJECT_LINKS``).
CONFIDENTIAL = (
    ConfidentialSource(
        record_types=frozenset({MODEL}),
        table=MODEL_TABLE,
        id_column="id",
        class_column="confidentiality",
        null_class="internal",
    ),
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [ModelProjector(), RevisionProjector(), ScopeProjector(), ViewpointProjector()]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        confidential=CONFIDENTIAL,
        command_words={row.model.__name__: row.access for row in COMMANDS},
        proposable=PROPOSABLE,
        # Viewpoint is draft_only; ``CreateFromFragment`` is its drafting command (``check_offline``
        # needs the name in command_words with the word ``user``). ``AttachView`` is an edit.
        offline_drafts={VIEWPOINT: frozenset({"CreateFromFragment"})},
        # The write of the ``xref`` pset (tl.spatial) is checked here: a record may not point at a
        # model or drawing the writer cannot read, or that is stricter than the record (S6).
        pset_guards={"xref": "tl_mod_models.xref_guard:check_xref"},
        commands="tl_mod_models.module:COMMANDS",
        read_routers=("tl_mod_models.routes:router",),
        cli_groups=("tl_mod_models.cli:model_app",),
        tools=("tl_mod_models.tools:register_models_tools",),
    )
