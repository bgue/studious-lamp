"""The package loader of the register: a bad ``techreg.item_types`` section is not published.

``tl_core.modules.PackageLoader``, run by ``PublishSchemaPackage`` in its unit of work. It writes
nothing: item types are read from the adopted package at run time (``rules.AdoptedPackRules``).
``SubmitSchemaPackage`` reports the same lint (``tl_schema.lint.item_type_issues``); this asks it
again at publish, so a section approved before a rule changed cannot get in.
"""

from __future__ import annotations

from typing import Any

from tl_core.services.commands import Command
from tl_core.services.errors import UnsupportedFieldError
from tl_core.uow import UnitOfWork
from tl_schema.lint import item_type_issues


def load_package_item_types(uow: UnitOfWork, cmd: Command, doc: Any) -> list[Any]:
    """Refuse with the fixed text of the first broken rule; write nothing."""
    for issue in item_type_issues(doc):
        raise UnsupportedFieldError(issue.message)
    return []
