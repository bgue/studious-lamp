"""The channel module: bindings between an account and an address on a channel adapter.

Schema: `schema/modules/channel/` (P2-FIELD, ADR-0035 to ADR-0038). S2a declares the record type,
events, tables, settings and words; it has no command, no handler and no route.
"""

from __future__ import annotations

MODULE = "channel"
