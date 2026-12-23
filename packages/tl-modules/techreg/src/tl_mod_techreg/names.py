"""Names the register module shares: record type, events, tables, workflow, states, words.

Plain constants, so a projector, a command, a view and a test all spell them the same way. The code
name ``techreg`` is for code only; every text a person reads takes ``LABEL`` (plan check F15).
"""

from __future__ import annotations

from typing import Final

#: The name of the module in every text a person reads (page title, help, error, report header).
LABEL: Final = "Technical register"

ITEM: Final = "techreg.Item"
RECORD_TYPES: Final = frozenset({ITEM})

ITEM_TABLE: Final = "cur_techreg_item"
ITEM_VIEW: Final = "v_techreg_item"
SAMPLE_TABLE: Final = "cur_techreg_sample"
ITEM_WORKFLOW: Final = "techreg.item"

ITEM_CREATED: Final = "Item.Created"
ITEM_REVISED: Final = "Item.Revised"
ITEM_SUPERSEDED: Final = "Item.Superseded"
ITEM_VOIDED: Final = "Item.Voided"
ITEM_CLASS_SET: Final = "Item.ClassSet"
ITEM_SAMPLE_SELECTED: Final = "Item.SampleSelected"
ITEM_RECONFIG_FLAGGED: Final = "Item.ReconfigFlagged"
ITEM_EVENTS: Final = frozenset(
    {
        ITEM_CREATED,
        ITEM_REVISED,
        ITEM_SUPERSEDED,
        ITEM_VOIDED,
        ITEM_CLASS_SET,
        ITEM_SAMPLE_SELECTED,
        ITEM_RECONFIG_FLAGGED,
    }
)

#: Workflow states of an item (the record status only; ``Active`` is the stored default).
ACTIVE: Final = "Active"
SUPERSEDED: Final = "Superseded"
VOID: Final = "Void"
T_SUPERSEDE: Final = "supersede"
T_VOID: Final = "void"

#: The classes an item may carry. A NULL column reads as ``INTERNAL``.
INTERNAL: Final = "internal"
RESTRICTED: Final = "restricted"
CLASSES: Final = (INTERNAL, RESTRICTED)

#: How an item came to be (``cur_techreg_item.origin``).
ORIGIN_CREATED: Final = "created"
ORIGIN_IMPORT: Final = "import"
ORIGIN_SUPERSEDE: Final = "supersede"

#: Fine access words (`schema/settings/access-words.yaml`).
VIEW: Final = "techreg.view"
ITEM_CREATE: Final = "techreg.item.create"
ITEM_REVISE: Final = "techreg.item.revise"
ITEM_VOID: Final = "techreg.item.void"
ITEM_CLASSIFY: Final = "techreg.item.classify"
IMPORT: Final = "techreg.import"
SAMPLE_SELECT: Final = "techreg.sample.select"
EXPORT: Final = "techreg.export"
WORDS: Final = (
    VIEW,
    ITEM_CREATE,
    ITEM_REVISE,
    ITEM_VOID,
    ITEM_CLASSIFY,
    IMPORT,
    SAMPLE_SELECT,
    EXPORT,
)

#: The numbering pattern of a field-added item (`schema/fixtures/numbering/patterns.yaml`).
FW_PATTERN: Final = "techreg.Item.FW"
FW_CODE: Final = "FW"
#: The relation from an item to the scope item (budget line) it belongs to, and the scope item type.
SCOPE_ITEM_RELATION: Final = "belongs_to"
SCOPE_ITEM: Final = "awp.ScopeItem"

#: The relation from a new item to the one it replaced.
SUPERSEDES_RELATION: Final = "supersedes"
#: The reason of the ``Item.ClassSet`` a supersede writes on the successor of a restricted item.
SUPERSEDED_REASON: Final = "superseded item"

FEED_NONE: Final = "none"
