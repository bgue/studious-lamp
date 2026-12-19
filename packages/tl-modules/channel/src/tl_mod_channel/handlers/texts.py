"""The fixed refusal texts and message bodies of the binding commands (P2-FIELD S2b).

A refusal never names an address, a code, an account or a binding that is not the caller's; the
text of one refusal is the same whatever the cause behind it (a wrong code, an expired code, no
code and an unknown address all read ``MSG_BAD_CODE``). Message bodies are fixed templates: no
record text, no name.
"""

from __future__ import annotations

from typing import Final

# --- who may bind -------------------------------------------------------------------------------
MSG_WHO: Final = "only a signed-in person binds an address of their own"
MSG_SCOPE: Final = "a binding belongs to the company"
MSG_UNKNOWN: Final = "no binding with that id"

# --- rules --------------------------------------------------------------------------------------
MSG_ADAPTER: Final = "that channel is not available"
MSG_ADDRESS: Final = "that address cannot be bound here"
MSG_COUNTRY: Final = "text messages to that country are not enabled"
MSG_SEND: Final = "the code could not be sent; try again later"
MSG_CAP: Final = "too many codes were sent; try again later"
MSG_COOLOFF: Final = "that address was ended a short time ago; try again later"

# --- states -------------------------------------------------------------------------------------
MSG_LIVE: Final = "finish proving the address you started before you start another"
MSG_BOUND: Final = "that address is already bound to your account"
MSG_STATE: Final = "that binding does not take this now"
MSG_KEY_LOST: Final = "bindings cannot be used until the channel key is restored"

# --- the one reply of a code that does not work, and of an address nobody knows ----------------
MSG_BAD_CODE: Final = "That code did not work. Ask for a new one."
#: What an unknown address is told: the same words and length as a code that does not work, so a
#: stranger learns nothing from the difference (hidden equals missing, ADR-0036 d10).
UNKNOWN_ADDRESS_REPLY: Final = MSG_BAD_CODE

# --- bodies sent through an adapter -------------------------------------------------------------
BODY_PROOF: Final = "Throughline: your code is {code}. It works for {minutes} minutes."
BODY_CHANGED: Final = "Throughline: a binding of this address to your account changed."

TEMPLATE_PROOF: Final = "binding.proof"
TEMPLATE_CHANGED: Final = "binding.changed"
CONSENT_VERSION: Final = "v1"
