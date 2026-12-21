"""Walk of the keyed fill by message (P2-SITEFORMS S7; plan Sec-6, 9, 13, 14): ``FILL ptw-sign-on
<key>`` as five readers and an agent text.

``uma``, ``rob``, ``sue`` and ``vera`` (people who cannot read a permit made for a restricted
record), ``dora`` and ``ada`` (cleared: the positive controls) and an agent's account text the form
for a readable permit, a restricted one and one that never existed. For every reader who cannot
read the restricted permit its answer is the answer for the missing key, byte for byte; nothing is
written for either: no fill row, no event of a ``Permit``, ``Form`` or ``Submission`` kind. A
binding that is not a person's (an agent's account text) is answered as a form that does not exist.
"""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.channels.notify.templates import FORM_NOFILL, render
from tl_testkit.channels.fill_world import (
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
NOFILL = render(FORM_NOFILL)
MISSING = "P123-PTW-9999"
READERS = ("uma", "rob", "sue", "vera")  # who cannot read the restricted permit
CLEARED = ("dora", "ada")  # who can: the positive controls (clearance level 1)
NUMBERS = {"uma": "+14165550101", "sue": "+14165550104", "vera": "+14165550106",
           "ada": "+14165550107", "dora": "+14165550105"}  # fmt: skip
WRITTEN = ("Permit.%", "Form.%", "Submission.%")


def bound(f: FillField, who: str) -> str:
    """The binding of ``who`` on the fake SMS (uma and rob are bound by the world already)."""
    if who in ("uma", "rob"):
        return f.binding(who)
    return f.lab.bind(who, f.lab.sms, NUMBERS[who])


def say(f: FillField, who: str, body: str) -> list[str]:
    """Text ``body`` as ``who`` (rob on the chat, the rest on the SMS); the lines it drew."""
    fake = f.lab.chat if who == "rob" else f.lab.sms
    before = len(f.bodies(fake))
    f.ctext(body) if who == "rob" else f.text(body, sender=NUMBERS[who])
    return f.bodies(fake)[before:]


def events(f: FillField) -> int:
    clauses = " OR ".join(f"event_type LIKE '{p}'" for p in WRITTEN)
    return int(f.lab.rows(f"SELECT COUNT(*) AS n FROM events WHERE {clauses}")[0].n)


def fills(f: FillField) -> int:
    return int(f.lab.rows("SELECT COUNT(*) AS n FROM ch_form_fill")[0].n)


def test_a_restricted_permit_is_answered_as_a_missing_one_for_every_reader_who_cannot_read_it(
    fill_field: FillField,
) -> None:
    readable = fill_field.key(fill_field.permit())
    restricted = fill_field.key(fill_field.hidden_permit())
    for who in (*READERS, *CLEARED):
        bound(fill_field, who)
    fill_field.lab.sms.outbox.clear()
    before = events(fill_field)
    for who in READERS:
        hidden = say(fill_field, who, f"FILL ptw-sign-on {restricted}")
        missing = say(fill_field, who, f"FILL ptw-sign-on {MISSING}")
        assert hidden == missing == [NOFILL], who
        assert fills(fill_field) == 0 and events(fill_field) == before, who
    # the positive controls: a reader who can read the permit is asked its first question
    for who in CLEARED:
        assert "Question 1 of 1" in say(fill_field, who, f"FILL ptw-sign-on {restricted}")[0]
        say(fill_field, who, "NO")
    # and every reader is asked the form of a permit they can read
    assert "Question 1 of 1" in say(fill_field, "uma", f"FILL ptw-sign-on {readable}")[0]


def test_nothing_of_the_restricted_permit_is_in_what_the_missing_key_would_not_be(
    fill_field: FillField,
) -> None:
    restricted = fill_field.key(fill_field.hidden_permit())
    bound(fill_field, "uma")
    fill_field.lab.sms.outbox.clear()
    (one,) = say(fill_field, "uma", f"FILL ptw-sign-on {restricted}")
    (two,) = say(fill_field, "uma", f"FILL ptw-sign-on {MISSING}")
    assert one == two and restricted not in one and "secret" not in one.lower()
    assert len(one.encode()) == len(two.encode())


@pytest.mark.parametrize("account", ["agent:bot", "agent:other"])
def test_a_binding_that_is_not_a_persons_is_answered_as_a_form_that_does_not_exist(
    fill_field: FillField, account: str
) -> None:
    from sqlalchemy import text
    from tl_adapters.db import open_uow

    key = fill_field.key(fill_field.permit())
    binding = bound(fill_field, "uma")
    with open_uow(fill_field.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_channel_binding SET account = :a WHERE id = :b"),
            {"a": account, "b": binding},
        )
    fill_field.lab.sms.outbox.clear()
    before = events(fill_field)
    got: Any = say(fill_field, "uma", f"FILL ptw-sign-on {key}")
    assert got in ([NOFILL], [])  # never a question: the agent is no person
    assert fills(fill_field) == 0 and events(fill_field) == before
