"""The thread text shows how a message came in: the ``via`` badge, and the ``system`` line
(P2-FIELD-T10). Pages are built by hand with ``ThreadPage`` and ``ThreadMessageView``.
"""

from __future__ import annotations

import re
from typing import Literal

from tl_core.integration.contract import RecordRef
from tl_core.threads.contract import ThreadMessageView
from tl_core.threads.queries import ThreadPage, ThreadParticipant
from tl_tui.display import Labels
from tl_tui.thread_text import message_lines

RECORD = RecordRef(id="R1", key="IWP-0042", record_type="core.Record", version=3)
LABELS = Labels(people={"user:rgarcia": "Rob Garcia"})
BINDING_ID = "bind-7f3a91c2"


def message(
    n: int,
    body: str,
    *,
    author: str = "user:rgarcia",
    via: Literal["sms", "chat"] | None = None,
    edited: bool = False,
    retracted: bool = False,
) -> ThreadMessageView:
    return ThreadMessageView(
        message_id=f"M{n}",
        record_id="R1",
        author=author,
        body="" if retracted else body,
        posted_at=f"2026-10-17T07:{n:02d}:30+00:00",
        edited=edited,
        retracted=retracted,
        via=via,
    )


def page(messages: list[ThreadMessageView], kinds: list[str] | None = None) -> ThreadPage:
    return ThreadPage(
        record=RECORD,
        enabled=True,
        dispatch_enabled=True,
        message_count=len(messages),
        participants=[ThreadParticipant(actor="user:rgarcia")],
        messages=messages,
        seqs=list(range(1, len(messages) + 1)),
        kinds=kinds if kinds is not None else ["message"] * len(messages),
    )


def all_cases() -> list[list[str]]:
    """Every shape the tests build, in both modes, for the phone-number and binding-id scan."""
    cases = [
        message_lines(
            page([message(2, "Flanges short\nfor W019", via="sms")]), LABELS, technical=False
        ),
        message_lines(page([message(2, "Flanges short\nfor W019", via="sms")]), LABELS),
        message_lines(page([message(3, "ok", via="chat", edited=True)]), LABELS, technical=False),
        message_lines(
            page([message(4, "gone", via="sms", retracted=True)]), LABELS, technical=False
        ),
        message_lines(
            page([message(5, "YES", author="svc:channel")], ["system"]), LABELS, technical=False
        ),
        message_lines(page([message(5, "Sent to 2 readers\nsecond line")], ["system"]), LABELS),
    ]
    return cases


def test_plain_badge_names_the_channel_after_the_author() -> None:
    sms = message_lines(
        page([message(2, "PI-311 handrail fixed", via="sms")]), LABELS, technical=False
    )
    assert sms == ["07:02 Rob Garcia (by text)  PI-311 handrail fixed"]
    chat = message_lines(
        page([message(2, "PI-311 handrail fixed", via="chat")]), LABELS, technical=False
    )
    assert chat == ["07:02 Rob Garcia (by chat)  PI-311 handrail fixed"]


def test_technical_badge_is_the_stored_word() -> None:
    lines = message_lines(page([message(2, "PI-311 handrail fixed", via="sms")]))
    assert lines == ["07:02 rgarcia via=sms  PI-311 handrail fixed"]
    lines = message_lines(page([message(2, "ok", via="chat")]))
    assert lines == ["07:02 rgarcia via=chat  ok"]


def test_a_message_without_via_reads_as_it_did_before() -> None:
    # Frozen copies of the output of the pre-T10 module for the same three shapes.
    shape_a = page(
        [message(2, "Crew P-07 starting\nFlanges short for W019", author="user:rgarcia")]
    )
    shape_b = page(
        [
            message(1, "first", edited=True),
            message(3, "propose", author="agent:planner"),
            message(4, "", retracted=True, author="user:rgarcia"),
        ]
    )
    shape_c = page(
        [message(5, "Reminder x", author="svc:threads"), message(6, "Summary")],
        ["reminder", "summary"],
    )
    assert message_lines(shape_a, technical=False) == [
        "07:02 someone  Crew P-07 starting",
        "      Flanges short for W019",
    ]
    assert message_lines(shape_a) == [
        "07:02 rgarcia  Crew P-07 starting",
        "      Flanges short for W019",
    ]
    assert message_lines(shape_b, technical=False) == [
        "07:01 someone  first (edited)",
        "07:03 planner ⚙  propose",
        "07:04 someone  [retracted]",
    ]
    assert message_lines(shape_b) == [
        "07:01 rgarcia  first (edited)",
        "07:03 agent:planner ⚙  propose",
        "07:04 rgarcia  [retracted]",
    ]
    assert message_lines(shape_c, technical=False) == [
        "07:05 a service  ⏰ Reminder x",
        "07:06 someone  Σ Summary",
    ]
    assert message_lines(shape_c) == [
        "07:05 svc:threads  ⏰ Reminder x",
        "07:06 rgarcia  Σ Summary",
    ]


def test_a_retracted_message_with_via_shows_no_badge() -> None:
    assert message_lines(
        page([message(2, "", via="sms", retracted=True)]), LABELS, technical=False
    ) == ["07:02 Rob Garcia  [retracted]"]
    assert message_lines(page([message(2, "", via="sms", retracted=True)])) == [
        "07:02 rgarcia  [retracted]"
    ]


def test_a_two_line_body_keeps_its_indent() -> None:
    lines = message_lines(
        page([message(2, "PI-311 handrail fixed\nsecond line", via="sms")]), LABELS, technical=False
    )
    assert lines == [
        "07:02 Rob Garcia (by text)  PI-311 handrail fixed",
        "      second line",
    ]


def test_an_edited_message_with_via_ends_with_the_edited_mark() -> None:
    lines = message_lines(
        page([message(2, "fixed", via="sms", edited=True)]), LABELS, technical=False
    )
    assert lines == ["07:02 Rob Garcia (by text)  fixed (edited)"]
    lines = message_lines(page([message(2, "fixed", via="chat", edited=True)]))
    assert lines == ["07:02 rgarcia via=chat  fixed (edited)"]


def test_a_system_line_has_no_author_and_no_badge_in_either_mode() -> None:
    system = page([message(2, "YES", author="svc:channel")], ["system"])
    assert message_lines(system, LABELS, technical=False) == ["07:02 · YES"]
    assert message_lines(system, LABELS) == ["07:02 · YES"]


def test_a_multi_line_system_body_is_indented() -> None:
    system = page([message(2, "Sent to 2 readers\nsecond line", author="svc:channel")], ["system"])
    expected = ["07:02 · Sent to 2 readers", "      second line"]
    assert message_lines(system, LABELS, technical=False) == expected
    assert message_lines(system) == expected


def test_no_line_shows_a_binding_id_or_a_phone_number() -> None:
    digits = re.compile(r"\d{7,}")
    for lines in all_cases():
        for line in lines:
            assert BINDING_ID not in line
            assert digits.search(line) is None, line
