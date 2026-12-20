"""How a stop-work handler answers and when it may act at all (shared by ``halt`` and ``confirm``).

Every answer goes through ``notify.reply.reply`` with ``essential=True`` (the day cap and the budget
stop never keep a stop-work line from the person). The handlers re-read the binding and the kill
switch themselves, though ``receive`` has judged both already: belt and braces, tested by calling
the handlers directly.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from tl_core.channels.inbound.handlers import InboundContext, Reply
from tl_core.channels.notify import caps
from tl_core.channels.notify.reply import Sent, reply
from tl_core.channels.notify.send import binding
from tl_core.channels.types import ChannelAction
from tl_core.integration.killswitch import kill_switch_on
from tl_core.uow import UnitOfWork

#: Replies are metered and counted under the company (as S4's: a record's scope would say where).
SCOPE: Final = "company"


def standing(uow: UnitOfWork, ctx: InboundContext) -> str | None:
    """``None`` when the binding may act now, else why not: ``kill_switch``, ``binding_state`` or
    ``opted_out``. Read in ``uow``, so an opt-out made earlier in the same unit is seen."""
    conn = uow.conn()
    if caps.killed(conn) or kill_switch_on(conn):
        return "kill_switch"
    fresh = binding(conn, ctx.binding.id)
    if fresh is None or fresh.state != "active":
        return "binding_state"
    if fresh.consent == "opted_out":
        return "opted_out"
    if fresh.consent != "opted_in":
        return "binding_state"
    return None


def say(
    uow: UnitOfWork,
    ctx: InboundContext,
    line: tuple[str, str],
    actions: Sequence[ChannelAction] = (),
) -> Reply:
    """Send ``line`` (template id, text) to the sender, essential."""
    template_id, body = line
    return reply(
        uow,
        ctx.env.notice,
        ctx.binding,
        ctx.address,
        template_id,
        adapter=ctx.binding.adapter,
        scope=SCOPE,
        body=body,
        actions=actions,
        essential=True,
    )


def silent(template_id: str, why: str) -> Reply:
    """Nothing was sent (a binding that has stopped, or the kill switch): say so to the caller."""
    return Sent(template_id, False, reason=why)
