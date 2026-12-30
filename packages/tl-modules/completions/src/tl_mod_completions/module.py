"""What the completions module gives the platform (ADR-0090; ADR-0046).

The record, the event and the command are declared in ``schema/modules/completions/kit.yaml``
(compiled to ``_kit.py``). ``CreateSystem`` is custom (``handlers/create.py``): a subsystem gets
its turnover traveler in the same unit of work. The member tags and their ITR travelers are in
``handlers/members.py`` and ``members.py``. A route traveler may follow a system
(``traveler_subject.py``). A system names no subject and is at the lowest class (ADR-0090 d9), so
the module declares no confidentiality source and no subject link.
"""

from __future__ import annotations

from tl_core.kit.engine import command_rows
from tl_core.kit.hooks import KitHooks
from tl_core.kit.module import module_spec
from tl_core.modules import ModuleSpec

from tl_mod_completions._kit import KIT, MODELS
from tl_mod_completions.handlers import members as acts
from tl_mod_completions.handlers.create import handle_create_system

HOOKS = KitHooks(
    handlers={
        "CreateSystem": handle_create_system,
        "AssignMembers": acts.handle_assign_members,
        "RemoveMembers": acts.handle_remove_members,
        "GenerateItrs": acts.handle_generate_itrs,
    }
)
COMMANDS = command_rows(KIT, MODELS, HOOKS)


def spec() -> ModuleSpec:
    return module_spec(
        KIT,
        COMMANDS,
        commands="tl_mod_completions.module:COMMANDS",
        hooks=HOOKS,
        tools=("tl_mcp.completions_tools:register_completions_tools",),
        traveler_subjects=("tl_mod_completions.traveler_subject:SYSTEM_SUBJECT",),
    )
