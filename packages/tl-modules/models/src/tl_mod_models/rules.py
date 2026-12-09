"""The class rules of external models (ADR-0033 decision 4): two pure functions, no database.

No command of the module takes a class today, so an external record is ``internal`` by absence.
Whoever adds a class writer (MOD-2 or a classification command) calls ``check_model_class`` before
the write, and the ``xref`` write calls ``xref_allowed``.
"""

from __future__ import annotations

from tl_core.confidentiality import CLASSES, INTERNAL

from tl_mod_models.errors import MSG_CLASS, MSG_EXTERNAL_CLASS, MSG_STORAGE_WORD, ModelsRuleError
from tl_mod_models.names import EXTERNAL, STORED

_RANK = {name: rank for rank, name in enumerate(CLASSES)}
_STORAGE = (STORED, EXTERNAL)


def xref_allowed(storage: str, model_class: str | None, record_class: str) -> bool:
    """May a record of ``record_class`` carry an ``xref`` to a model of this storage and class?

    ``model_class`` ``None`` is internal. A word outside the closed sets is refused. An external
    model is referenced by internal records only, and only while it is itself internal; any model
    that is stricter than the record is refused.
    """
    model = INTERNAL if model_class is None else model_class
    if storage not in _STORAGE or model not in _RANK or record_class not in _RANK:
        return False
    if storage == EXTERNAL and (model != INTERNAL or record_class != INTERNAL):
        return False
    return _RANK[model] <= _RANK[record_class]


def check_model_class(storage: str, requested: str | None) -> str:
    """The class to store for a model or scope: ``internal`` for ``None``.

    An external one is always internal, so a stricter request is refused while it is external.
    """
    if storage not in _STORAGE:
        raise ModelsRuleError(MSG_STORAGE_WORD)
    if requested is None:
        return INTERNAL
    if requested not in _RANK:
        raise ModelsRuleError(MSG_CLASS)
    if storage == EXTERNAL and requested != INTERNAL:
        raise ModelsRuleError(MSG_EXTERNAL_CLASS)
    return requested
