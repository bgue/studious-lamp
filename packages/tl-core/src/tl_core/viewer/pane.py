"""Whether the viewer pane and navigation exist for a person in a project (ADR-0033 decision 10).

The pane exists for a request only when a valid viewer origin is set, the company allows it, the
project enables it and the person's own switch ``ui.web.viewer_pane`` resolves to true. Navigation
needs the pane, the project's ``viewer.navigation.enabled`` and the person's own
``ui.web.viewer_navigation`` (default off). Off for any reason answers the same, so these functions
return a bool and never say why. They are the one place that decides; the server, the ``/pane``
answer and the bridge read them.

``person`` is the signed-in account's actor (``user:<name>``); ``None``, an agent or anything that
is not a person is off. Layer rules for both personal keys (the settings resolver, not a second
one): a person writes only their own layer; a company lock beats every personal value; a platform,
company or project value is only a default; a project forces off only through its own ``viewer.*``
flag.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import Connection

from tl_core.auth.env import current_env
from tl_core.services.errors import SettingLockedError as SettingLockedError
from tl_core.services.errors import SettingScopeError
from tl_core.settings.layers import parse_layer
from tl_core.settings.permission import require_layer_writer
from tl_core.settings.resolver import resolve, value_of
from tl_core.settings.service import set_setting
from tl_core.uow import UnitOfWork
from tl_core.viewer.origin import check_viewer_origin

KEY_ORIGIN = "viewer.origin"
KEY_ENTRY_PATH = "viewer.entry_path"
KEY_ALLOWED = "viewer.pane.allowed"
KEY_ENABLED = "viewer.pane.enabled"
KEY_NAVIGATION = "viewer.navigation.enabled"
KEY_PRODUCT = "api.public_base_url"
KEY_PERSON_PANE = "ui.web.viewer_pane"
KEY_PERSON_NAVIGATION = "ui.web.viewer_navigation"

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


def user_of(person: str | None) -> str | None:
    """The user-layer id of a person's actor (``user:bob`` gives ``bob``), else ``None``."""
    if not isinstance(person, str) or not person.startswith("user:"):
        return None
    try:
        return parse_layer(person).ident
    except SettingScopeError:
        return None


def _personal(conn: Connection, key: str, project: str, user: str) -> bool:
    """The person's switch resolved for them in this project (lock, own layer, project, company)."""
    return value_of(conn, key, project=project, user=user) is True


def pane_visible(conn: Connection, project: str, person: str | None) -> bool:
    """The origin is valid, the company allows the pane, the project enables it and the person's
    own switch is on. No person is off."""
    user = user_of(person)
    if user is None or _PROJECT.fullmatch(project) is None or not configured_origin(conn):
        return False
    return (
        value_of(conn, KEY_ALLOWED) is True
        and value_of(conn, KEY_ENABLED, project=project) is True
        and _personal(conn, KEY_PERSON_PANE, project, user)
    )


def navigation_visible(conn: Connection, project: str, person: str | None) -> bool:
    """The pane is visible, the project allows navigation and the person's own switch is on.

    A lock on the person's key does not beat the project's flag; pane off is navigation off."""
    user = user_of(person)
    return (
        user is not None
        and pane_visible(conn, project, person)
        and value_of(conn, KEY_NAVIGATION, project=project) is True
        and _personal(conn, KEY_PERSON_NAVIGATION, project, user)
    )


class PreferenceLockedError(Exception):
    """The company fixed a personal switch: nothing was written."""


@dataclass(frozen=True)
class PreferenceView:
    """What the "My preferences" page shows for a person (ADR-0033 decision 10).

    ``pane`` and ``navigation`` are the person's resolved values, ``*_locked`` whether the company
    fixed them; ``offer_navigation`` is whether the second switch is drawn at all (a valid origin,
    the company allows the pane and the person's own pane switch is on).
    """

    pane: bool
    pane_locked: bool
    navigation: bool
    navigation_locked: bool
    offer_navigation: bool


def preference_view(conn: Connection, person: str | None) -> PreferenceView | None:
    """The page's view of ``person``'s switches, or ``None`` when there is no person (an agent
    and anything that is not a person have none)."""
    user = user_of(person)
    if user is None:
        return None
    pane_eff = resolve(conn, KEY_PERSON_PANE, user=user)
    nav_eff = resolve(conn, KEY_PERSON_NAVIGATION, user=user)
    pane_on = pane_eff.value is True
    return PreferenceView(
        pane=pane_on,
        pane_locked=bool(pane_eff.locked),
        navigation=nav_eff.value is True,
        navigation_locked=bool(nav_eff.locked),
        offer_navigation=configured_origin(conn) != ""
        and value_of(conn, KEY_ALLOWED) is True
        and pane_on,
    )


def set_preferences(
    uow: UnitOfWork,
    person: str,
    *,
    pane: bool | None = None,
    navigation: bool | None = None,
) -> None:
    """Write the person's OWN layer of the switches given (``None``: leave it).

    Raises ``SettingScopeError`` when ``person`` is not a person's actor, ``ForbiddenError`` when
    the actor may not write its own user layer (checked here, before any write, by
    ``require_layer_writer``), and ``PreferenceLockedError`` before any write when a key given is
    locked by the company. No argument names another layer.
    """
    user = user_of(person)
    if user is None:
        raise SettingScopeError("only a person has personal preferences")
    require_layer_writer(uow.conn(), person, f"user:{user}")
    wanted = [
        (key, value)
        for key, value in ((KEY_PERSON_PANE, pane), (KEY_PERSON_NAVIGATION, navigation))
        if value is not None
    ]
    for key, _ in wanted:
        if resolve(uow.conn(), key, user=user).locked:
            raise PreferenceLockedError(key)
    for key, value in wanted:
        set_setting(
            uow,
            key=key,
            layer=f"user:{user}",
            value=value,
            actor=person,
            source="web",
            reason=None,
        )
