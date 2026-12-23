"""Names the channel module shares: record type, event types, tables, words, settings, kinds.

Plain constants, so a projector, a command, a view and a test all spell them the same way.
"""

from __future__ import annotations

from typing import Final

BINDING: Final = "channel.Binding"
RECORD_TYPES: Final = frozenset({BINDING})
#: The numbering type code of a binding key (``BND-0001``); its pattern is in the fixtures.
NUMBERING_CODE: Final = "BND"

BINDING_TABLE: Final = "cur_channel_binding"
BINDING_VIEW: Final = "v_channel_binding"

#: Operational tables (``ops.yaml``): no event produces them, a rebuild never clears them.
ADDRESS_TABLE: Final = "ch_address"
PROOF_TABLE: Final = "ch_proof"
SESSION_TABLE: Final = "ch_session"
NOTICE_TABLE: Final = "ch_notice"
METER_TABLE: Final = "ch_meter"
INSTANCE_TABLE: Final = "ch_instance"
CURSOR_TABLE: Final = "ch_cursor"
FORM_TRY_TABLE: Final = "ch_form_try"
FORM_FILL_TABLE: Final = "ch_form_fill"
FORM_LINK_TABLE: Final = "ch_form_link"
OPERATIONAL_TABLES: Final = (
    ADDRESS_TABLE,
    PROOF_TABLE,
    SESSION_TABLE,
    NOTICE_TABLE,
    METER_TABLE,
    INSTANCE_TABLE,
    CURSOR_TABLE,
    FORM_TRY_TABLE,
    FORM_FILL_TABLE,
    FORM_LINK_TABLE,
)

# --- events of the binding's life (the projector's) ---
BINDING_CREATED: Final = "Binding.Created"
BINDING_ACTIVATED: Final = "Binding.Activated"
BINDING_OPTED_IN: Final = "Binding.OptedIn"
BINDING_OPTED_OUT: Final = "Binding.OptedOut"
BINDING_ENDED: Final = "Binding.Ended"
BINDING_NOTICES_ONLY: Final = "Binding.NoticesOnly"
BINDING_RELAY_OPTED_IN: Final = "Binding.RelayOptedIn"
BINDING_RELAY_OPTED_OUT: Final = "Binding.RelayOptedOut"
BINDING_EVENTS: Final = frozenset(
    {
        BINDING_CREATED,
        BINDING_ACTIVATED,
        BINDING_OPTED_IN,
        BINDING_OPTED_OUT,
        BINDING_ENDED,
        BINDING_NOTICES_ONLY,
        BINDING_RELAY_OPTED_IN,
        BINDING_RELAY_OPTED_OUT,
    }
)

# --- message events (on the binding's stream; the projector only moves the version) ---
MESSAGE_RECEIVED: Final = "Channel.MessageReceived"
MESSAGE_SENT: Final = "Channel.MessageSent"
DELIVERY_UPDATED: Final = "Channel.DeliveryUpdated"
MESSAGE_EVENTS: Final = frozenset({MESSAGE_RECEIVED, MESSAGE_SENT, DELIVERY_UPDATED})
#: Every event type the module declares.
EVENT_TYPES: Final = BINDING_EVENTS | MESSAGE_EVENTS

# --- states and words -----------------------------------------------------------------------------
PENDING: Final = "pending"
ACTIVE: Final = "active"
NOTICES_ONLY: Final = "notices_only"
ENDED: Final = "ended"
BINDING_STATES: Final = (PENDING, ACTIVE, NOTICES_ONLY, ENDED)

CONSENT_NONE: Final = "none"
CONSENT_OPTED_IN: Final = "opted_in"
CONSENT_OPTED_OUT: Final = "opted_out"

#: Why a binding opted out (``Binding.OptedOut`` reason).
OPT_OUT_REASONS: Final = ("word", "press", "blocked", "web")
#: How a thread message came in (``Thread.MessagePosted`` ``via``).
VIA_WORDS: Final = ("sms", "chat")
#: Channel kinds built in this slice (rooms wait; D9).
CHANNEL_KINDS: Final = ("sms", "chat_direct")

#: Fine access words (``schema/settings/access-words.yaml``).
VIEW: Final = "channel.view"
BIND: Final = "channel.bind"
END: Final = "channel.end"
RELAY_SEND: Final = "channel.relay.send"
RELAY_OPTIN: Final = "channel.relay.optin"
ACCESS_WORDS: Final = {
    VIEW: "controller",
    BIND: "user",
    END: "controller",
    RELAY_SEND: "user",
    RELAY_OPTIN: "user",
}

#: The source prefix of the module's own events (reserved: a client command may not set it).
SOURCE_PREFIX: Final = "channel:"

FEED_NONE: Final = "none"

#: Settings of the module (``schema/settings/platform.yaml``, README D6).
KILL_SWITCH: Final = "channel.kill_switch"
