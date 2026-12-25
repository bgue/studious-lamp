"""The expected failures of the register module, each a fixed text that never echoes a cell, a key
or an id.

The classes are core's, so every entry point already maps them to a status and a code
(``tl_api.errors``): a record that is hidden, absent, in another project or of another type is
``RecordNotFoundError`` with one text for all of them (ADR-0016); a key that is held by any record
at all, hidden or not, voided or not, is ``DuplicateKeyError`` with ``MSG_KEY`` (design 3.3, R17).
None of the texts holds the code name of the module: a person reads ``LABEL``.
"""

from __future__ import annotations

from typing import Final

from tl_core.services.errors import KEY_NOT_AVAILABLE

# --- what is not there (RecordNotFoundError; one text for hidden, other project and absent) ----
MSG_ITEM_TYPE: Final = "item type not found"
MSG_PARENT: Final = "parent not found"
MSG_ITEM: Final = "item not found"
MSG_SCOPE_ITEM: Final = "scope item not found"

# --- the key (DuplicateKeyError, KeyRequiredError, NumberingValueError) ------------------------
MSG_KEY: Final = KEY_NOT_AVAILABLE  # core's text: one text for every create (R17)
MSG_KEY_NEEDED: Final = "that item type needs a key"
MSG_KEY_ALLOCATED: Final = "that item type numbers its own items; give no key"
MSG_KEY_COMPOSED: Final = "the key does not match its parent and local number"

# --- rules (UnsupportedRecordTypeError, PsetValidationError, InvalidScopeError) ----------------
MSG_PARENT_TYPE: Final = "parent type not allowed"
MSG_PARENT_NEEDED: Final = "that item type needs a parent"
MSG_PSETS: Final = "a property set the item type requires is missing"
MSG_CREDIT: Final = "the credit does not fit the item type"
MSG_SCOPE: Final = "register items belong to a project"

# --- what a state allows (KitStateError, UnsupportedRecordTypeError, NoChangesError) -------------
MSG_NOT_ACTIVE: Final = "only an Active item can be changed"
MSG_FROZEN_VALUES: Final = "the item is superseded or void; its property values cannot change"
MSG_NOTHING: Final = "nothing differs from the item"
MSG_PACK_GONE: Final = "the project no longer has the pack of this item"
# the pack's property names only, never a value
MSG_REQUIRED_VALUES: Final = "a required value is missing: {names}"
MSG_NO_ROUTE: Final = "the item type has no route"
MSG_CONFIRMED_WORK: Final = "the item has confirmed work; replace it instead"
MSG_WORK_UNREAD: Final = "the work of the item cannot be read; it cannot be voided"

# --- the class of a subtree (KitRuleError, NoChangesError) ---------------------------------------
MSG_LOWER_PARENT: Final = "the parent of this item is restricted; lower the parent first"
MSG_CLASS_SAME: Final = "the class is already set"
MSG_REPLACED_FIRST: Final = "restrict the item it replaced first"
MSG_TOO_MANY: Final = (
    "{count} items would change; one act sets at most {most}; set the class by parts"
)

# --- CreateTravelers (NoChangesError, KitRuleError); the count is of items the actor reads -------
MSG_NO_TRAVELERS: Final = "no item here needs a traveler"
MSG_TOO_MANY_TRAVELERS: Final = (
    "{count} travelers would be made; one act makes at most {most}; choose a smaller item"
)

# --- the import (row texts and refusals of the whole file; no text holds a cell) -----------------
MSG_KEY_REPEATED: Final = "key repeated in file"
MSG_PARENT_FIXED: Final = "parent cannot change"
MSG_PLAN_CHANGED: Final = "the register changed since the plan was made; run the plan again"
MSG_INVALID_ROWS: Final = "the file has invalid rows; fix them or skip them"
# the pack the caller named (an option of the command, not a cell) and what the project has
MSG_PACK_NOT_ADOPTED: Final = "the project has not adopted {pack}; it has {held}"
NO_VERSION: Final = "no version of it"
MSG_IMPORT_NOTHING: Final = "the file changes nothing"
MSG_TOO_LARGE: Final = "the file is larger than 5 MiB"
MSG_TOO_MANY_ROWS: Final = "the file has more than 5000 data rows; split the file"
MSG_TOO_MANY_PROBLEMS: Final = (
    "the file has more problems than can be listed; fix it and run the plan again"
)
MSG_KEY_RESERVED: Final = "a key may not hold '@'"
MSG_NOT_A_PROPERTY: Final = "not a property of the item"
MSG_WRONG_TYPE: Final = "wrong type of value"
# said after ``<column>: <value>`` of a value the import stores and marks
MSG_NOT_IN_LIST: Final = "is not in the list"
MSG_OUT_OF_RANGE: Final = "is out of range"
MSG_NOT_THE_PATTERN: Final = "does not match the pattern"
