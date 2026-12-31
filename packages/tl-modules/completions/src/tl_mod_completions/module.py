"""What the completions module gives the platform (ADR-0090; ADR-0046).

The record, the event and the command are declared in ``schema/modules/completions/kit.yaml``
(compiled to ``_kit.py``). ``CreateSystem`` is custom (``handlers/create.py``): a subsystem gets
its turnover traveler in the same unit of work. The member tags and their ITR travelers are in
``handlers/members.py`` and ``members.py``. A route traveler may follow a system
(``traveler_subject.py``). A system names no subject and is at the lowest class (ADR-0090 d9), so
the module declares no confidentiality source and no subject link.
"""

from __future__ import annotations

from sqlalchemy import Connection, text
from tl_core.actions import ActionOffer, Holds
from tl_core.kit.engine import command_rows
from tl_core.kit.hooks import KitHooks
from tl_core.kit.module import module_spec
from tl_core.kit.offers import actions_hook
from tl_core.modules import ModuleSpec

from tl_mod_completions._kit import KIT, MODELS
from tl_mod_completions.handlers import members as acts
from tl_mod_completions.handlers import withdraw
from tl_mod_completions.handlers.create import handle_create_system
from tl_mod_completions.names import KIND_SYSTEM, SYSTEM, SYSTEM_TABLE

HOOKS = KitHooks(
    handlers={
        "CreateSystem": handle_create_system,
        "AssignMembers": acts.handle_assign_members,
        "RemoveMembers": acts.handle_remove_members,
        "GenerateItrs": acts.handle_generate_itrs,
        "RedoItrs": acts.handle_redo_itrs,
        "WithdrawCertificate": withdraw.handle_withdraw_certificate,
    }
)
COMMANDS = command_rows(KIT, MODELS, HOOKS)

_ACTS = actions_hook(KIT, "System")
_KIND = text(f"SELECT kind FROM {SYSTEM_TABLE} WHERE id = :id")


def system_actions(conn: Connection, record_id: str, holds: Holds) -> list[ActionOffer]:
    """The kit's offers. The acts are on a subsystem, so a system is offered none; a withdrawal
    is offered only while a signature stands."""
    if conn.execute(_KIND, {"id": record_id}).scalar() == KIND_SYSTEM:
        return []
    offers = _ACTS(conn, record_id, holds)
    if withdraw.standing(conn, record_id) is None:
        return [o for o in offers if o.command != "WithdrawCertificate"]
    return offers


def spec() -> ModuleSpec:
    return module_spec(
        KIT,
        COMMANDS,
        commands="tl_mod_completions.module:COMMANDS",
        hooks=HOOKS,
        tools=("tl_mcp.completions_tools:register_completions_tools",),
        traveler_subjects=("tl_mod_completions.traveler_subject:SYSTEM_SUBJECT",),
        actions={SYSTEM: system_actions},
        reports=("tl_mod_completions.report_rows:REPORTS",),
        detail_sections={SYSTEM: "tl_mod_completions.sections:system_sections"},
    )
