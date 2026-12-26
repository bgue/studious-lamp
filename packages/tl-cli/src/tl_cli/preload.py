"""``jsonschema`` loaded before a command takes the ledger's write lock (start time).

The CLI loads it when it is first used (P2-TOOLS-CL1) and that takes most of a second. These
commands write and check values against a schema, so without this the first use would be inside
their unit of work, with every other writer waiting. ``install`` puts the import in front of each
command's function: after the arguments are parsed, before the ledger is opened for it. They are
named by command path so that a module's commands need nothing of ``tl_cli``.

The API, the MCP server and the workers import once in their life and are not listed.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

from tl_schema.effective import EffectiveSchema
from tl_schema.validation import validate_psets

#: A schema with nothing in it, under a hash no composed schema has: checking an empty object
#: against it runs nothing of anybody's.
_EMPTY = EffectiveSchema(scope="company", packages=[], core_digest="", psets={}, hash="preload")

#: Group path to the verbs that need it. A new command that checks pset values, runs a workflow
#: transition or checks a JSON Schema is added here (``tests/test_preload.py`` has its own list).
_VERBS: dict[str, str] = {
    "awp": "rollup",
    "awp cwa": "define revise retire",
    "awp cwp": "create revise allocate move void",
    "awp iwp": "create item-create add-scope remove-scope pin split move cancel sign-off issue "
    "hold release-hold start-work complete-field item-move step",
    "awp package": "record update void",
    "awp path": "define move",
    "awp wbs": "define revise retire map",
    "awp week": "open commit outcome close",
    "checklist": "create edit publish retire",
    "comm": "raise submit review return issue assess close legal",
    "constraint": "raise assign clear withdraw",
    "corr": "receive triage draft issue respond close void",
    "corr mail": "ingest",
    "derive": "start cancel validate publish compensate",
    "derive schema": "register",
    "doc": "register supersede void import",
    "doc rev": "issue supersede void",
    "enrich": "accept run",
    "form": "publish fill submit review record",
    "gastest": "record",
    "insp": "plan schedule record verify cancel",
    "intake": "accept reject",
    "intake code": "revoke",
    "isolation": "apply verify remove",
    "load": "extract profile plan load reconcile compensate",
    "mat receipt": "inspect accept reject void",
    "permit": "request approve reject issue revalidate suspend resume handback close cancel",
    "proposal": "accept",
    "pset": "set",
    "punch": "raise edit clear verify reopen void",
    "record": "create",
    "req": "raise-labor edit approve reject cancel",
    "review": "open close override",
    "rfi": "raise submit return issue answer review reissue close escalate",
    "schema package": "submit changes approve publish deprecate retire",
    "schema waiver": "approve revoke",
    "tag": "create reclassify rename split merge import",
    "techreg": "import",
    "thread": "dispatch",
    "transmittal": "issue answer close void",
    "wf": "transition",
    "wo": "schedule start complete close",
    "xer": "publish void",
}


def paths() -> list[str]:
    """Every listed command as typed after ``tl``."""
    return [f"{group} {verb}" for group, verbs in _VERBS.items() for verb in verbs.split()]


def validators() -> None:
    """Load what checking a value against a JSON Schema needs, through the checker itself.

    No command imports ``jsonschema`` or runs a person's schema (ADR-0014); the checker does the
    import when it is first asked.
    """
    validate_psets(_EMPTY, "core.Record", {})


def _before(callback: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(callback)
    def preloaded(*args: Any, **kwargs: Any) -> Any:
        validators()
        return callback(*args, **kwargs)

    preloaded.tl_preload = True  # type: ignore[attr-defined]
    return preloaded


def install(root: Any) -> None:
    """Put :func:`validators` in front of every listed command under ``root``.

    A path this install does not have (a module that is not there) is passed over.
    """
    for path in paths():
        command = root
        for name in path.split():
            command = getattr(command, "commands", {}).get(name)
        if command is not None and not getattr(command.callback, "tl_preload", False):
            command.callback = _before(command.callback)
