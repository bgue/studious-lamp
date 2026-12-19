"""The module's own reads of bindings: ``own_bindings`` and ``all_bindings`` (README D15).

These are the only readers of a binding. No generic record read, search or feed is meant to show
one. The address is never returned: a view holds its kind and a masked tail (the last
``MASK_TAIL`` characters, ``…34``), or ``None`` once the address is purged. ``own_bindings`` is the
read of a person's own account (the caller passes the authenticated actor); ``all_bindings`` is the
admin's: any other actor is refused (``channel.view``, D15).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, text
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor

from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import is_admin

#: How many characters of an address a view shows.
MASK_TAIL = 2
_SELECT = (
    "SELECT b.id, r.key, b.account, b.adapter, b.address_kind, b.state, b.consent, "
    "b.relay_opt_in, a.address FROM cur_channel_binding b "
    "JOIN cur_core_record r ON r.id = b.id LEFT JOIN ch_address a ON a.binding_id = b.id"
)


@dataclass(frozen=True)
class BindingView:
    binding_id: str
    key: str | None
    account: str
    adapter: str
    address_kind: str
    #: ``…`` and the last characters of the address; ``None`` when the address was purged.
    masked_tail: str | None
    state: str
    consent: str
    relay_opt_in: bool


def masked(address: str | None, tail: int = MASK_TAIL) -> str | None:
    return None if address is None else "…" + address[-tail:]


def _views(conn: Connection, where: str, params: dict[str, str]) -> list[BindingView]:
    rows = conn.execute(text(f"{_SELECT} {where} ORDER BY r.key, b.id"), params).all()
    return [
        BindingView(
            binding_id=str(r.id),
            key=None if r.key is None else str(r.key),
            account=str(r.account),
            adapter=str(r.adapter),
            address_kind=str(r.address_kind),
            masked_tail=masked(None if r.address is None else str(r.address)),
            state=str(r.state),
            consent=str(r.consent),
            relay_opt_in=bool(r.relay_opt_in),
        )
        for r in rows
    ]


def own_bindings(conn: Connection, account: str) -> list[BindingView]:
    """The bindings of ``account`` (an actor text such as ``user:rgarcia``), ended ones too."""
    return _views(conn, "WHERE b.account = :account", {"account": account})


def all_bindings(conn: Connection, actor: str) -> list[BindingView]:
    """Every binding, for an admin; anyone else is refused (D15)."""
    if not is_admin(conn, holder_for_actor(conn, actor)):
        raise ForbiddenError(texts.MSG_WHO)
    return _views(conn, "", {})
