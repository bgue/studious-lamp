"""The fill of a form by message (P2-SITEFORMS-S6): its row, its verbs and its answers.

``store.state`` is the one read ``receive`` makes to route an answer; ``bind`` gives the two
handlers. Core holds no form logic: the forms module is reached through ``catalog.FillCatalog``.
"""

from tl_core.channels.formfill import store
from tl_core.channels.formfill.bind import (
    FormConfirmHandlers,
    FormHandlers,
    bind,
    bind_confirm,
)
from tl_core.channels.formfill.catalog import (
    Built,
    FillCatalog,
    FillView,
    Finish,
    ListedForm,
    OpenedForm,
    Refused,
)
from tl_core.channels.formfill.store import FILL_IDLE_MINUTES, MAX_ANSWERS_CHARS, MAX_LIST

__all__ = [
    "Built",
    "FormConfirmHandlers",
    "bind_confirm",
    "FILL_IDLE_MINUTES",
    "MAX_ANSWERS_CHARS",
    "MAX_LIST",
    "FillCatalog",
    "FillView",
    "Finish",
    "FormHandlers",
    "ListedForm",
    "OpenedForm",
    "Refused",
    "bind",
    "store",
]
