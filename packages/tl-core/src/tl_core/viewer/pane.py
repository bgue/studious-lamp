"""Whether the viewer pane exists for a project (ADR-0033 decision 10, P2-VP2-S2).

The pane exists for a request only when a valid viewer origin is set, the company allows it and the
project enables it. Off for any reason answers the same, so these functions return a bool and never
say why. S3 (the person's switch, ``ui.web.viewer_pane``) adds its layers to ``pane_visible`` and
replaces ``navigation_visible``; both stay the one place that decides.
"""

from __future__ import annotations

import re

from sqlalchemy import Connection

from tl_core.auth.env import current_env
from tl_core.settings.resolver import value_of
from tl_core.viewer.origin import check_viewer_origin

KEY_ORIGIN = "viewer.origin"
KEY_ENTRY_PATH = "viewer.entry_path"
KEY_ALLOWED = "viewer.pane.allowed"
KEY_ENABLED = "viewer.pane.enabled"
KEY_NAVIGATION = "viewer.navigation.enabled"
KEY_PRODUCT = "api.public_base_url"

#: ``TL_ENV`` values where ``http://localhost`` and an IP address may be the viewer (ADR-0033).
DEV_ENVS = frozenset({"dev", "test"})
#: A path only: it starts with ``/`` and holds no query, fragment, scheme, dot segment or space.
_ENTRY_PATH = re.compile(r"/[A-Za-z0-9._~/%-]{0,200}")
_PROJECT = re.compile(r"[A-Za-z0-9_.-]{1,64}")


def in_dev() -> bool:
    """Whether this process runs in ``dev`` or ``test`` (unset fails closed: not dev)."""
    return current_env() in DEV_ENVS


def origin_status(conn: Connection) -> tuple[str, str | None]:
    """``(origin, refusal)``: the valid viewer origin and ``None``, ``("", None)`` when it is unset,
    or ``("", text)`` when the value fails ``check_viewer_origin`` (fail closed: as unset)."""
    value = value_of(conn, KEY_ORIGIN)
    if not isinstance(value, str) or value == "":
        return "", None
    product = value_of(conn, KEY_PRODUCT)
    refusal = check_viewer_origin(
        value, product_origin=product if isinstance(product, str) else "", dev=in_dev()
    )
    return ("", refusal) if refusal is not None else (value, None)


def configured_origin(conn: Connection) -> str:
    """The valid viewer origin, or ``""`` (unset, or failing ``check_viewer_origin``)."""
    return origin_status(conn)[0]


def configured_entry_path(conn: Connection) -> str:
    """The entry path, or ``""`` when it is not a plain path (the pane then stays off)."""
    value = value_of(conn, KEY_ENTRY_PATH)
    if not isinstance(value, str) or _ENTRY_PATH.fullmatch(value) is None or ".." in value:
        return ""
    return value


def pane_visible(conn: Connection, project: str) -> bool:
    """The origin is set and valid, the company allows the pane and the project enables it."""
    if _PROJECT.fullmatch(project) is None or not configured_origin(conn):
        return False
    return (
        value_of(conn, KEY_ALLOWED) is True and value_of(conn, KEY_ENABLED, project=project) is True
    )


def navigation_visible(conn: Connection, project: str) -> bool:
    """Navigation by model is off in WEB-V1 for everyone; S3 (A2) replaces this body."""
    return False
