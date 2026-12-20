"""The stop-work by text (P2-FIELD-S6b; ADR-0037 d2, d9; ADR-0038 d9; README D8, D13; Sec-6, 16).

``HALT <permit key or area>`` from a bound, opted-in person plans a ``SuspendPermit`` for the named
permits the sender may read, tells the other parties on their own routes, and echoes the plan to
the sender. One ``Y`` (or one press of the ``Suspend`` button) suspends them as the sender. The
three handlers fit ``ReceiveEnv.halt``, ``confirm`` and ``decline`` (S4's seam):

    ReceiveEnv(..., halt=handle_halt, confirm=handle_confirm, decline=handle_decline)

Nothing here reaches tier B or tier C: the one command is ``SuspendPermit``, tier ``"A"``.
"""

from tl_core.channels.stopwork.confirm import handle_confirm, handle_decline
from tl_core.channels.stopwork.halt import handle_halt
from tl_core.channels.stopwork.plan import PermitRef, resolve_target

__all__ = ["PermitRef", "handle_confirm", "handle_decline", "handle_halt", "resolve_target"]
