"""The keyed confirm of a form plan (P2-SITEFORMS-S5; ADR-0037 d5, d9, d14; ADR-0080 d9).

``YES <code>`` or a press of ``Send`` confirms the one pending form plan of a binding, once, with
a four-digit code (typed) or a 64-bit press id (button), both keyed by the server secret and a
nonce that is new for every review. Three wrong tries void the plan; ten in a UTC day lock the
binding's form replies until the next day or a later web sign-in. Core holds no form logic: the
form's own run is a callback (:data:`FormRun`) that U4b2 supplies, and the only command it may run
as the person is one of ``MESSAGE_FILL_COMMANDS``. A ``HALT`` replaces a form plan (the stop-work
plan takes the slot); a replaced form plan must be re-reviewed.
"""

from tl_core.channels.formplan import code, lock, store
from tl_core.channels.formplan.confirm import (
    FormOutcome,
    FormRun,
    FormStep,
    act_form_command,
    handle_press,
    handle_yes,
)

__all__ = [
    "FormOutcome",
    "FormRun",
    "FormStep",
    "act_form_command",
    "code",
    "handle_press",
    "handle_yes",
    "lock",
    "store",
]
