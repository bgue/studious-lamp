"""``jsonschema`` loaded before this process first takes the ledger's write lock (start time).

The CLI loads it when it is first used (P2-TOOLS-CL1) and that takes most of a second, so the
root command registers :func:`validators` with ``tl_adapters.before_write``: every command that
writes then has it before the lock, and a command that only reads never pays for it.

The API, the MCP server and the workers import once in their life and register nothing.
"""

from __future__ import annotations

from tl_schema.effective import EffectiveSchema
from tl_schema.validation import validate_psets

#: A schema with nothing in it, under a hash no composed schema has: checking an empty object
#: against it runs nothing of anybody's.
_EMPTY = EffectiveSchema(scope="company", packages=[], core_digest="", psets={}, hash="preload")


def validators() -> None:
    """Load what checking a value against a JSON Schema needs, through the checker itself.

    No command imports ``jsonschema`` or runs a person's schema (ADR-0014); the checker does the
    import when it is first asked.
    """
    validate_psets(_EMPTY, "core.Record", {})
