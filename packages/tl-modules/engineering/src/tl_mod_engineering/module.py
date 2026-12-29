"""What the engineering module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``engineering`` in this package's ``pyproject.toml``
names ``spec``. The platform calls it once per process.
"""

from __future__ import annotations

from tl_core.modules import ModuleSpec
from tl_core.projection.types import Projector

from tl_mod_engineering import MODULE
from tl_mod_engineering.actions import tag_actions
from tl_mod_engineering.binding import bound_psets
from tl_mod_engineering.commands import API_COMMANDS
from tl_mod_engineering.names import RECORD_TYPES, TAG
from tl_mod_engineering.patterns import ledger_numbering_patterns
from tl_mod_engineering.projectors import (
    CodeValueProjector,
    StandardProjector,
    TagClassProjector,
    TagProjector,
)

#: The generic commands a person may run on a tag (ADR-0010 addendum). The registry types (code
#: lists, values, mnemonics, patterns, tag classes) allow none: they change through the registry
#: commands, which are admin-only. ``EditRecord`` is the title and psets, so it needs the first two.
TAG_GENERIC_COMMANDS = frozenset(
    {
        "UpdateRecord",
        "SetPsetValues",
        "TransitionWorkflow",
        "AddLink",
        "SuggestLink",
        "AttachFile",
        # the life of a link that starts at a tag (ADR-0010 addendum, P1-I2); a link the module
        # wrote by rule (a rename's `supersedes`) still changes only through the module
        "AcceptLink",
        "DeclineLink",
        "RepinLink",
        "VerifyLink",
        "FlagLink",
        "RetractLink",
    }
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [StandardProjector(), CodeValueProjector(), TagClassProjector(), TagProjector()]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        bound_psets=bound_psets,
        numbering_patterns=ledger_numbering_patterns,
        generic_commands={TAG: TAG_GENERIC_COMMANDS},
        # which of the commands a viewer may run on a tag now (P1-UX2); one table, actions.py
        actions={TAG: tag_actions},
        # command name -> access word, from the module's own table (ADR-0021)
        command_words={c.model.__name__: c.access for c in API_COMMANDS},
        commands="tl_mod_engineering.commands:API_COMMANDS",
        read_routers=("tl_api.routes.engineering:router",),
        tools=("tl_mcp.engineering_tools:register_engineering_tools",),
        cli_groups=("tl_cli.tag:app",),
        reports=("tl_mod_engineering.report_rows:REPORTS",),
        offline_drafts={},  # no drafting commands (offline-classes spec, section 4)
        traveler_subjects=("tl_mod_engineering.traveler_subject:TAG_SUBJECT",),
    )
