"""The package loader of the permits module: a kind code belongs to one package name.

``tl_core.modules.PackageLoader``, run by ``PublishSchemaPackage`` in its unit of work after the
package is Published. It writes nothing: a permit kind is read from the package at run time
(``kinds.kind_rule``), so there is no kind record. It refuses the publish when a kind code of the
package is already carried by a registered package of another name, so a code names one kind in
the company (a later version of the same package may change it: a permit keeps its pinned version).
"""

from __future__ import annotations

from typing import Any

from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork

from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.kinds import carried_by_another

MSG_CODE_TAKEN = "permit kind {code}: another package already carries that kind"


def load_package_kinds(uow: UnitOfWork, cmd: Command, doc: Any) -> list[Any]:
    """Refuse a kind code another package carries, naming the code; write nothing."""
    for kind in doc.permit_kinds:
        if carried_by_another(kind.code, doc.package):
            raise PermitRuleError(MSG_CODE_TAKEN.format(code=kind.code))
    return []
