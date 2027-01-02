"""The event-card aggregation rules (P0-I6-S3; brief 21.1, FANOUT D1)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_core.confidentiality import subject_links
from tl_core.feed.cards import (
    OpenCard,
    card_id_for,
    disposition,
    fold_cards,
    is_feed_event,
    is_transparent,
    policy_of,
    render_card_summary,
    subjects_of,
    to_us,
)
from tl_core.feed.types import CARD_WINDOW_SECONDS
from tl_core.ledger import Event
from tl_core.modules import ConfidentialSource, ModuleSpec, SubjectLink, use_modules

T0 = datetime(2026, 10, 9, 9, 0, 0, tzinfo=UTC)


def ev(
    seq: int,
    event_type: str = "Record.Created",
    *,
    actor: str = "user:jo",
    at: float = 0,
    stream_id: str = "01REC",
    payload: dict[str, Any] | None = None,
) -> Event:
    moment = T0 + timedelta(seconds=at)
    return Event(
        event_type=event_type,
        payload=payload or {},
        seq=seq,
        event_id=f"E{seq}",
        stream_id=stream_id,
        stream_type="core.Record",
        stream_version=1,
        scope="project:P1",
        actor=actor,
        recorded_at=moment,
        effective_at=moment,
        correlation_id="c",
        causation_id=None,
        source="test",
        prev_hash=None,
        hash="h",
    )


def open_card(*, actor: str = "user:jo", event_type: str = "Record.Created") -> OpenCard:
    return OpenCard("card:E1", actor, event_type, to_us(T0), 1)


def test_no_open_card_starts_one() -> None:
    assert disposition(None, ev(1)) == "start"


def test_same_actor_and_type_inside_the_window_extends() -> None:
    assert disposition(open_card(), ev(2, at=5)) == "extend"


def test_the_window_end_is_inclusive_and_counted_from_the_first_event() -> None:
    assert disposition(open_card(), ev(2, at=CARD_WINDOW_SECONDS)) == "extend"
    assert disposition(open_card(), ev(2, at=CARD_WINDOW_SECONDS + 0.000001)) == "start"


def test_an_event_recorded_before_the_card_began_starts_a_new_card() -> None:
    assert disposition(open_card(), ev(2, at=-1)) == "start"


def test_another_actor_or_type_starts_a_new_card() -> None:
    assert disposition(open_card(), ev(2, actor="user:al", at=1)) == "start"
    assert disposition(open_card(), ev(2, "Record.Updated", at=1)) == "start"


@pytest.mark.parametrize(
    "event_type",
    [
        "Numbering.Allocated",
        "Link.Suggested",
        "Webhook.Delivered",
        "Proposal.Created",
        "Proposal.Accepted",
        "Proposal.Rejected",
        "Proposal.Failed",
        "Setting.Changed",
        "Setting.Locked",
    ],
)
def test_plumbing_events_are_ignored(event_type: str) -> None:
    assert disposition(open_card(), ev(2, event_type, at=1)) == "ignore"
    assert disposition(None, ev(2, event_type)) == "ignore"


@pytest.mark.parametrize(
    "event_type", ["Feed.Posted", "Feed.Edited", "Feed.Retracted", "Feed.Reacted"]
)
def test_feed_events_close_the_open_card_and_never_make_one(event_type: str) -> None:
    assert disposition(open_card(), ev(2, event_type, at=1)) == "close"
    assert disposition(None, ev(2, event_type)) == "close"


def test_microseconds_are_exact() -> None:
    assert to_us(datetime(1970, 1, 1, 0, 0, 1, 5, tzinfo=UTC)) == 1_000_005
    assert to_us(datetime(1970, 1, 1, 0, 0, 1, 5)) == 1_000_005  # naive is UTC


def test_card_id_comes_from_the_first_event() -> None:
    assert card_id_for("01ABC") == "card:01ABC"


def test_subjects() -> None:
    assert subjects_of(ev(1, stream_id="R1")) == ["R1"]
    assert subjects_of(ev(1, "Pset.ValuesSet", stream_id="R2")) == ["R2"]
    assert subjects_of(ev(1, "Workflow.Transitioned", stream_id="R3")) == ["R3"]
    link = ev(1, "Link.Added", stream_id="L1", payload={"from_ref": "R1", "to_ref": "R2"})
    assert subjects_of(link) == ["R1", "R2"]
    loop = ev(1, "Link.Added", stream_id="L1", payload={"from_ref": "R1", "to_ref": "R1"})
    assert subjects_of(loop) == ["R1"]
    assert subjects_of(ev(1, "File.Uploaded", stream_id="F1", payload={"record_id": "R9"})) == [
        "R9"
    ]
    assert subjects_of(ev(1, "File.Uploaded", stream_id="F1")) == []
    assert subjects_of(ev(1, "Setting.Changed", stream_id="S")) == []


@pytest.mark.parametrize(
    ("actor", "event_type", "count", "expected"),
    [
        ("user:jsmith", "Record.Created", 14, "jsmith created 14 records"),
        ("user:jsmith", "Record.Created", 1, "jsmith created a record"),
        ("agent:triage", "Record.Updated", 2, "agent:triage updated 2 records"),
        ("user:jo", "Pset.ValuesSet", 3, "jo set properties on 3 records"),
        ("user:jo", "Link.Added", 1, "jo added a link"),
        ("user:jo", "File.Uploaded", 1, "jo uploaded a file"),
        ("svc:schema", "SchemaPackage.Published", 2, "svc:schema published 2 schema packages"),
    ],
)
def test_summaries(actor: str, event_type: str, count: int, expected: str) -> None:
    assert render_card_summary(actor, event_type, count) == expected


def test_a_burst_with_numbering_events_between_is_one_card() -> None:
    events = [
        ev(1, "Numbering.Allocated", at=0),
        ev(2, "Record.Created", at=0),
        ev(3, "Numbering.Allocated", at=1),
        ev(4, "Record.Created", at=1),
        ev(5, "Numbering.Allocated", at=2),
        ev(6, "Record.Created", at=2),
    ]
    assert fold_cards(events) == [("card:E2", "user:jo", "Record.Created", 3, 6)]


def test_a_post_splits_a_burst_and_other_actors_split_it_too() -> None:
    events = [
        ev(1, at=0),
        ev(2, at=1),
        ev(3, "Feed.Posted", at=2),
        ev(4, at=3),
        ev(5, actor="user:al", at=4),
        ev(6, actor="user:jo", at=5),
    ]
    assert fold_cards(events) == [
        ("card:E1", "user:jo", "Record.Created", 2, 2),
        ("card:E4", "user:jo", "Record.Created", 1, 4),
        ("card:E5", "user:al", "Record.Created", 1, 5),
        ("card:E6", "user:jo", "Record.Created", 1, 6),
    ]


def test_the_window_runs_from_the_first_event_not_the_latest() -> None:
    events = [ev(1, at=0), ev(2, at=400), ev(3, at=800)]
    assert fold_cards(events) == [
        ("card:E1", "user:jo", "Record.Created", 2, 2),
        ("card:E3", "user:jo", "Record.Created", 1, 3),
    ]


# --- a domain's feed policy (P1-I6; brief 9 M10: full, minimal or no card) -----------------------


def issued(
    seq: int, policy: object, text: object = "RFI P1-RFI-0001 answered", **more: Any
) -> Event:
    payload: dict[str, Any] = {"feed_policy": policy}
    if text is not None:
        payload["feed_text"] = text
    return ev(seq, "Technical.Answered", payload=payload, **more)


@pytest.mark.parametrize("policy", ["full", "minimal"])
def test_a_policy_event_always_starts_a_card_of_its_own(policy: str) -> None:
    assert disposition(None, issued(1, policy)) == "start"
    same = open_card(event_type="Technical.Answered")
    assert disposition(same, issued(2, policy, at=1)) == "start"  # never extends


def test_policy_none_makes_no_card_and_leaves_the_open_card_alone() -> None:
    assert disposition(open_card(), issued(2, "none", None, at=1)) == "ignore"
    assert disposition(None, issued(1, "none", None)) == "ignore"


@pytest.mark.parametrize(
    ("policy", "text"),
    [
        ("secret", "x"),
        ("full", None),
        ("full", ""),
        ("minimal", 7),
        ("full", "x" * 301),
        (None, "x"),
    ],
)
def test_an_unusable_policy_makes_no_card(policy: object, text: object) -> None:
    assert disposition(None, issued(1, policy, text)) == "ignore"


def test_a_policy_card_is_about_its_own_record_and_only_it() -> None:
    assert subjects_of(issued(1, "full", stream_id="01RFI")) == ["01RFI"]
    assert subjects_of(issued(1, "minimal", stream_id="01RFI")) == ["01RFI"]
    assert subjects_of(issued(1, "none", None, stream_id="01RFI")) == []


def test_fold_closes_a_policy_card_at_once() -> None:
    events = [
        ev(1, "Technical.Answered", payload={"feed_policy": "full", "feed_text": "a"}),
        ev(2, "Technical.Answered", payload={"feed_policy": "full", "feed_text": "b"}, at=1),
        ev(3, "Technical.Answered", at=2),  # no policy: the generic rules, a card of its own
        ev(4, "Technical.Answered", at=3),  # and this one extends it
    ]
    assert [(c[0], c[3]) for c in fold_cards(events)] == [
        ("card:E1", 1),
        ("card:E2", 1),
        ("card:E3", 2),
    ]


def test_policy_keys_on_an_event_that_may_not_carry_them_are_ignored() -> None:
    odd = ev(1, "Probe.Noted", payload={"feed_policy": "none"})
    assert policy_of(odd) is None
    assert disposition(None, odd) == "start"  # the generic rules, not silence
    odd = ev(1, "Record.Updated", payload={"feed_policy": "full", "feed_text": "my own line"})
    assert policy_of(odd) is None and subjects_of(odd) == ["01REC"]
    assert fold_cards([odd])[0][1:3] == ("user:jo", "Record.Updated")
    for allowed in ("Correspondence.Issued", "Technical.Answered", "Commercial.Assessed"):
        assert (
            policy_of(ev(1, allowed, payload={"feed_policy": "full", "feed_text": "x"})) == "full"
        )


def _confidential_module() -> ModuleSpec:
    source = ConfidentialSource(
        record_types=frozenset({"demo.Item"}),
        table="cur_demo_item",
        id_column="id",
        class_column="confidentiality",
    )
    return ModuleSpec(
        name="demo",
        record_types=frozenset({"demo.Item", "demo.Child"}),
        projectors=lambda: [],
        confidential=(source,),
    )


def test_any_event_of_a_confidential_stream_is_about_its_record() -> None:
    """A card that names no record would show that someone defined a commercial item."""

    def on(stream_type: str, event_type: str) -> Event:
        return ev(1, event_type, stream_id="01ITEM").model_copy(update={"stream_type": stream_type})

    with use_modules([_confidential_module()]):
        assert subjects_of(on("demo.Item", "Demo.Defined")) == ["01ITEM"]
        assert subjects_of(on("demo.Item", "Demo.ClearanceGranted")) == ["01ITEM"]
        assert subjects_of(on("demo.Other", "Demo.Defined")) == []
        assert subjects_of(on("core.Record", "Demo.Defined")) == []
    assert subjects_of(on("demo.Item", "Demo.Defined")) == []  # no module declares the type


@pytest.mark.parametrize(
    "record_type", sorted({"core.Constraint", *(link.record_type for link in subject_links())})
)
def test_an_event_of_a_type_with_a_subject_is_about_its_stream(record_type: str) -> None:
    """P2-REQ1-C1: such a record hides through another one, so its card has to name it."""
    event = ev(1, "Anything.Happened").model_copy(update={"stream_type": record_type})
    assert subjects_of(event) == [event.stream_id]


def test_the_subject_types_follow_the_installed_modules() -> None:
    event = ev(1, "Anything.Happened").model_copy(update={"stream_type": "toy.Thing"})
    assert subjects_of(event) == []
    link = SubjectLink("toy.Thing", "cur_toy_thing", "id", "about_id")
    toy = ModuleSpec(
        name="toy",
        record_types=frozenset({"toy.Thing"}),
        projectors=lambda: [],
        subjects=(link,),
    )
    with use_modules([toy]):
        assert subjects_of(event) == [event.stream_id]
    assert subjects_of(event) == []


# --- wording and subjects (P2-READY S2) ----------------------------------------------------------

_CATALOG = Path(__file__).parents[2] / "tl-schema/src/tl_schema/generated/catalog/index.json"
_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")


def _card_types() -> list[str]:
    """Every catalog event type that can make a card."""
    found = json.loads(_CATALOG.read_text())["events"]
    return [
        name
        for name in sorted({e["event_type"] for e in found})
        if not is_transparent(name)
        and not is_feed_event(name)
        and not name.startswith("Submission.Draft")
    ]


def test_no_card_summary_holds_a_run_together_name() -> None:
    types = _card_types()
    assert len(types) > 250 and "Correspondence.ThreadAssigned" in types
    for event_type in types:
        run_together = [p.lower() for p in event_type.split(".") if len(_WORDS.findall(p)) > 1]
        for count in (1, 2):
            shown = render_card_summary("user:jo", event_type, count).lower()
            assert not [p for p in run_together if p in shown], (event_type, shown)


@pytest.mark.parametrize(
    ("event_type", "count", "expected"),
    [
        ("Correspondence.ThreadAssigned", 1, "jo assigned a thread to a correspondence item"),
        ("Action.Requested", 2, "jo requested an action on 2 records"),
        ("Enrichment.Accepted", 1, "jo accepted an extracted value on a record"),
        ("Permit.Approved", 2, "jo approved 2 permits"),
        ("Party.Defined", 2, "jo defined 2 parties"),
        ("IWP.Issued", 1, "jo issued an IWP"),
        ("Demo.ClearanceGranted", 2, "jo clearance granted 2 demos"),  # the fallback reads as words
    ],
)
def test_wording(event_type: str, count: int, expected: str) -> None:
    assert render_card_summary("user:jo", event_type, count) == expected


def test_action_and_enrichment_events_are_about_their_targets() -> None:
    target = {"id": "R1", "key": "K", "record_type": "core.Record", "version": 1}
    other = target | {"id": "R2"}
    asked = ev(1, "Action.Requested", stream_id="I1", payload={"targets": [target, other]})
    assert subjects_of(asked) == ["R1", "R2"]
    proposed = ev(1, "Enrichment.Proposed", stream_id="V1", payload={"target": target})
    assert subjects_of(proposed) == ["R1"]
    assert subjects_of(ev(1, "Action.Running", stream_id="I1", payload={"attempt": 1})) == []
    assert subjects_of(ev(1, "Enrichment.Accepted", stream_id="V1")) == []
    assert subjects_of(ev(1, "ActionDefinition.Defined", stream_id="D1")) == []
