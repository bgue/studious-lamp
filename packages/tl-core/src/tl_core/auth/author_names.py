"""Who wrote the records a reader can read, by name (P2-UX2-U1c; owner D6 Q7, D7, D8).

``author_names`` takes record ids and answers ``[{actor, display_name}]`` and nothing else: an
unkeyed set, so the answer does not say which record an author wrote. The author of a record is
the actor of its first event (stream version 1 of the record's stream; ``cur_core_record`` keeps
no creator).

Input is record ids only, never actor ids. A record the viewer may not read contributes nothing,
exactly as an id that names no record does, so a hidden id and a missing id give byte-equal
answers. Everyone is named, active or disabled, person, agent or service (D8), but the read
follows ``ui.people_source``: under ``admin`` it names nobody. The caller must be an active
person; an agent or an actor with no active account is answered with nothing.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Connection, bindparam, text

from tl_core import confidentiality
from tl_core.auth.names import username_key
from tl_core.auth.project_people import SOURCE_KEY, PersonView
from tl_core.settings.views import get_view

#: The most record ids one call may name.
MAX_IDS = 200

_PREFIXES = ("user:", "agent:", "svc:")


def author_names(
    conn: Connection,
    *,
    actor: str,
    record_ids: Sequence[str],
    viewer: confidentiality.Viewer | None = None,
) -> list[PersonView]:
    """The named authors of the readable records among ``record_ids`` (see the module text).

    Raises ``ValueError`` for more than ``MAX_IDS`` ids. Ordered by name then actor.
    """
    if len(record_ids) > MAX_IDS:
        raise ValueError(f"at most {MAX_IDS} record ids per call")
    if not actor.startswith("user:"):
        return []
    me = conn.execute(
        text(
            "SELECT account_id FROM cur_account "
            "WHERE username = :u AND status = 'active' AND kind <> 'agent'"
        ),
        {"u": username_key(actor.partition(":")[2])},
    ).first()
    if me is None:
        return []
    if get_view(conn, SOURCE_KEY).effective.value == "admin":
        return []  # the setting names an administrator's list: nothing extra for anyone
    ids = sorted({i for i in record_ids if i})
    if not ids:
        return []
    hidden = confidentiality.hidden_among(conn, ids, viewer)
    readable = [i for i in ids if i not in hidden]
    if not readable:
        return []
    rows = conn.execute(
        text(
            "SELECT DISTINCT e.actor FROM events e JOIN cur_core_record r ON r.id = e.stream_id "
            "WHERE e.stream_version = 1 AND e.stream_id IN :ids"
        ).bindparams(bindparam("ids", expanding=True)),
        {"ids": readable},
    ).all()
    found: dict[str, PersonView] = {}
    for row in rows:
        who = str(row[0])
        prefix = next((p for p in _PREFIXES if who.startswith(p)), None)
        if prefix is None:
            continue
        account = (
            conn.execute(
                text("SELECT display_name, kind FROM cur_account WHERE username = :u"),
                {"u": username_key(who[len(prefix) :])},
            )
            .mappings()
            .first()
        )
        if account is None or not str(account["display_name"]):
            continue
        if (prefix == "user:") == (account["kind"] == "agent"):
            continue  # a person is named as user:, an agent or service as agent: or svc:
        found[who] = PersonView(actor=who, display_name=str(account["display_name"]))
    return sorted(found.values(), key=lambda p: (p.display_name, p.actor))
