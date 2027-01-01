"""Turns the failures a tool or resource can meet into MCP tool errors, after the authorise hook.

Every tool and resource body runs inside :func:`guarded`. The hook is called first with
``(actor, "mcp.<tool>", resource)``; then any expected failure becomes a ``ToolError`` whose text
the agent sees: the service's own message, and for a query syntax error the position.

The viewer of a call comes from the actor (:func:`reader_of`, ADR-0016 section 3): an agent or an
unknown actor reads as the lowest clearance, a person or simulated person as their own, and a
failure to build the viewer reads as the lowest.
"""

from __future__ import annotations

import logging
import urllib.parse
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from pydantic import ValidationError
from tl_api.auth import Forbidden
from tl_api.errors import ApiError
from tl_core import confidentiality
from tl_core.intent import IntentInvalid, IntentReferenceUnknown
from tl_core.ledger import ConcurrencyError
from tl_core.query import QuerySyntaxError
from tl_core.services.errors import ServiceError
from tl_lake import GuardError, LakeError, LakeLockTimeout, LakeNotInitialisedError, QueryError

from tl_mcp.context import McpContext

LAKE_NOT_SYNCED = "the lake has not been synced yet: run `tl lake sync`"
LAKE_BUSY = "the lake is busy: try again in a moment"


def describe_lake_error(exc: LakeError) -> str:
    """What an agent may read about a lake failure: a fixed sentence, never a server path.

    Lake exceptions carry the lake directory or an operating-system message with a path, so only
    a ``QueryError`` (whose text the lake service has already stripped of paths) is passed on.
    """
    if isinstance(exc, LakeNotInitialisedError):
        return LAKE_NOT_SYNCED
    if isinstance(exc, LakeLockTimeout):
        return LAKE_BUSY
    if isinstance(exc, QueryError):
        return str(exc)
    return f"the lake is unavailable ({type(exc).__name__}); see the server log"


def describe(exc: BaseException) -> str:
    """One line an agent can act on."""
    if isinstance(exc, LakeError):
        return describe_lake_error(exc)
    if isinstance(exc, QuerySyntaxError):
        return f"query syntax error at position {exc.position}: {exc}"
    if isinstance(exc, (IntentInvalid, IntentReferenceUnknown)):
        return f"{exc.code}: {exc}"  # the stable code, then the message text (as the API table)
    if isinstance(exc, GuardError):
        return f"refused: {exc}"
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())
    message = str(exc) or exc.__class__.__name__
    issues = getattr(
        exc, "issues", None
    )  # a pset or body that failed validation lists its problems
    if isinstance(issues, list) and issues:
        message += ": " + "; ".join(str(issue) for issue in issues)  # pyright: ignore[reportUnknownVariableType]
    return message


_log = logging.getLogger(__name__)

MAX_PART = 128  # scope, key, record id and record type


def check_parts(parts: Sequence[tuple[str, str]]) -> None:
    """Raise ``ValueError`` for an empty or oversized identifier part (before any hook runs)."""
    for name, value in parts:
        if not value.strip():
            raise ValueError(f"{name} must not be empty")
        if len(value) > MAX_PART:
            raise ValueError(f"{name} is longer than {MAX_PART} characters")


def resource_name(kind: str, *parts: str) -> str:
    """The unambiguous resource string the hook sees: ``record:project%3AP1/K-1``."""
    return f"{kind}:" + "/".join(urllib.parse.quote(part, safe="") for part in parts)


def reader_of(ctx: McpContext) -> confidentiality.Viewer:
    """The viewer of ``ctx.actor``: ``LOWEST`` for an agent or any actor not ``user:``, with no
    database read; for a person or simulated person the viewer the API gives that account
    (``viewer_for_actor``, read from the account projection on this call). Any failure to build it
    reads as ``LOWEST`` and is logged (the actor and the exception class, never a message)."""
    if not ctx.actor.startswith("user:"):
        return confidentiality.LOWEST
    try:
        with ctx.factory(True) as uow:
            return confidentiality.viewer_for_actor(uow.conn(), ctx.actor)
    except Exception as exc:  # noqa: BLE001 - fail closed: any fault reads as the lowest clearance
        _log.warning(
            "viewer lookup failed for %s (%s): reading as the lowest clearance",
            ctx.actor,
            type(exc).__name__,
        )
        return confidentiality.LOWEST


@contextmanager
def guarded(
    ctx: McpContext,
    tool: str,
    resource: str,
    *,
    error: type[Exception] = ToolError,
    parts: Sequence[tuple[str, str]] = (),
) -> Iterator[None]:
    """Check ``parts``, authorise, then run the body.

    Expected failures become ``error`` (``ToolError``, or ``ResourceError`` for resources) with a
    message the agent can read. ``parts`` (name, value) pairs must be non-empty and at most
    ``MAX_PART`` characters; that is checked before the authorise hook runs.
    """
    try:
        check_parts(parts)
        if "%00" in resource:  # the quoted form of a NUL: refused before the hook
            raise ValueError("a name must not hold a null character")
        ctx.authorize(ctx.actor, f"mcp.{tool}", resource)
        # The viewer is the actor's (ADR-0016 section 3): built after the hook, on every call, never
        # cached; an agent or unknown actor reads as the lowest clearance.
        viewer = reader_of(ctx)
        with confidentiality.use_viewer(viewer):
            yield
    except (ToolError, ResourceError):
        raise
    except Forbidden as exc:
        raise error(f"not allowed: {exc}") from exc
    except (ServiceError, ConcurrencyError, ValidationError, ValueError, LakeError) as exc:
        raise error(describe(exc)) from exc
    except ApiError as exc:  # the shared query-parameter helpers raise this
        raise error(exc.message) from exc
