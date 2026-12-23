"""The scan card of a permit (P2-PTW T09): the contract harness, banners and tones, bounded lines,
the answers ``None`` must give, the five readers, and the registry entry point."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from importlib.metadata import EntryPoint

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.qr.registry import load_scan_cards
from tl_core.qr.types import (
    MAX_LABEL_CHARS,
    MAX_LINES,
    MAX_VALUE_CHARS,
    SCAN_CARD_ENTRY_POINT,
    ScanCard,
)
from tl_core.settings.service import set_setting
from tl_mod_permits import rules, views
from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.handlers.permit import MSG_MAX_DAYS, MSG_WINDOW_OVER
from tl_mod_permits.names import PERMIT
from tl_mod_permits.scan_card import PermitScanCard, provider
from tl_testkit.contract.scan_card_harness import check_scan_card_contract  # noqa: E402
from tl_testkit.permits.permit_world import World

READERS = {
    "bob": cf.Viewer(actor="user:bob", level=0, account="user:bob"),
    "ctl": cf.Viewer(actor="user:ctl", level=1, account="user:ctl"),
    "boss": cf.Viewer(actor="user:boss", level=1, account="user:boss"),
    "amy": cf.Viewer(actor="user:amy", level=0, account="user:amy"),
    "bot": cf.Viewer(actor="agent:bot", level=0, account=""),
}
#: What each reader may read of a restricted for-record: the cleared readers only.
READS_RESTRICTED = {"ctl", "boss"}
CLEARED = cf.Viewer(actor="user:dora", level=1, account="user:dora")
MADE_UP = "01HZZZZZZZZZZZZZZZZZZZZZZZ"


@pytest.fixture
def cards(world: World) -> World:
    return world


def card_of(
    world: World,
    record_id: str,
    viewer: cf.Viewer = READERS["bob"],
    now: datetime | None = None,
) -> ScanCard | None:
    with open_uow(world.db, readonly=True) as uow:
        return provider().card(uow.conn(), record_id, viewer, world.at if now is None else now)


def shown_state(world: World, permit: str, now: datetime) -> str:
    """The state ``views.permit_detail`` gives for the permit at ``now`` (the card must agree)."""
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        scope, key = conn.execute(
            text("SELECT scope, key FROM cur_core_record WHERE id = :i"), {"i": permit}
        ).one()
        detail = views.permit_detail(conn, str(scope), str(key), now=now, viewer=cf.LOWEST)
    assert detail is not None
    return detail.row.state


def test_the_provider_keeps_the_scan_card_contract(cards: World) -> None:
    visible = cards.request()
    hidden = cards.request("dora", for_record_id=cards.hidden_record())
    with open_uow(cards.db, readonly=True) as uow:
        card = check_scan_card_contract(
            provider(),
            uow.conn(),
            visible_id=visible,
            hidden_id=hidden,
            privileged=CLEARED,
            now=cards.at,
        )
    assert (card.record_type, card.banner, card.tone) == (
        PERMIT,
        "REQUESTED - not approved",
        "caution",
    )


def test_a_requested_and_an_approved_permit_are_caution(cards: World) -> None:
    requested = cards.request()
    approved = cards.approved()
    on_requested = card_of(cards, requested)
    on_approved = card_of(cards, approved)
    assert on_requested is not None and on_approved is not None
    assert (on_requested.banner, on_requested.tone) == ("REQUESTED - not approved", "caution")
    assert (on_approved.banner, on_approved.tone) == ("APPROVED - not issued", "caution")
    assert on_requested.valid_until is None and on_approved.valid_until is None


def test_an_active_permit_is_go_with_its_end_time(cards: World) -> None:
    permit = cards.active()
    card = card_of(cards, permit)
    assert card is not None
    assert (card.banner, card.tone) == ("ACTIVE until 18:00 UTC", "go")
    assert card.valid_until is not None
    assert card.valid_until.astimezone(UTC).strftime("%H:%M") == "18:00"
    assert card.open_path is None and card.as_of == cards.at


def test_an_active_permit_is_lapsed_once_now_is_past_its_end(cards: World) -> None:
    permit = cards.active()
    card = card_of(cards, permit)
    assert card is not None and card.valid_until is not None
    later = card.valid_until + timedelta(minutes=1)
    lapsed = card_of(cards, permit, now=later)
    assert lapsed is not None
    assert (lapsed.banner, lapsed.tone) == ("LAPSED - revalidate", "stop")
    assert lapsed.valid_until == card.valid_until
    assert shown_state(cards, permit, later) == "Lapsed"
    assert shown_state(cards, permit, cards.at) == "Active"


def test_a_lapsed_one_day_permit_says_request_a_new_one(cards: World) -> None:
    """Revalidate is refused for a one-day window (S13), so the card does not ask for it."""
    permit = cards.active(needed_from="2026-12-01", needed_until="2026-12-01")
    card = card_of(cards, permit)
    assert card is not None and card.valid_until is not None
    lapsed = card_of(cards, permit, now=card.valid_until)
    assert lapsed is not None
    assert (lapsed.banner, lapsed.tone) == ("LAPSED - request a new one", "stop")


def test_a_suspended_permit_is_stop(cards: World) -> None:
    permit = cards.active()
    cards.call("uma", "SuspendPermit", permit=permit, reason="Gas alarm")
    card = card_of(cards, permit)
    assert card is not None
    assert (card.banner, card.tone) == ("SUSPENDED", "stop")
    assert card.valid_until is not None


def test_handed_back_is_neutral_and_closed_rejected_cancelled_show_their_name(cards: World) -> None:
    handed = cards.active()
    cards.call("rob", "HandBackPermit", permit=handed, handback_note="Site clear")
    closed = cards.active()
    cards.call("rob", "HandBackPermit", permit=closed, handback_note="Site clear")
    cards.call("pam", "ClosePermit", permit=closed)
    rejected = cards.request()
    cards.call("sue", "RejectPermit", permit=rejected, reason="Not this week")
    cancelled = cards.request()
    cards.call("pam", "CancelPermit", permit=cancelled, reason="Work moved")
    expected = {
        handed: ("HANDED BACK", "neutral"),
        closed: ("CLOSED", "neutral"),
        rejected: ("REJECTED", "neutral"),
        cancelled: ("CANCELLED", "neutral"),
    }
    for permit, (banner, tone) in expected.items():
        card = card_of(cards, permit)
        assert card is not None
        assert (card.banner, card.tone) == (banner, tone)
        assert card.valid_until is None


def test_lines_are_bounded_and_a_missing_value_is_left_out(cards: World) -> None:
    permit = cards.request(permit_kind="hot_work", area="A1", holder="Rob")
    card = card_of(cards, permit)
    assert card is not None
    labels = {line.label: line.value for line in card.lines}
    assert labels == {
        "Type": "Hot work",
        "Area": "A1",
        "Holder": "Rob",
        "Location": "Pump room",
        "Gas test": "none taken",
    }
    assert len(card.lines) <= MAX_LINES
    assert all(len(line.label) <= MAX_LABEL_CHARS for line in card.lines)
    assert all(len(line.value) <= MAX_VALUE_CHARS for line in card.lines)
    assert not any("None" in line.value for line in card.lines)
    assert permit not in card.model_dump_json()


def test_the_for_line_shows_the_key_of_the_record_the_work_is_for(cards: World) -> None:
    for_record = cards.record("awp.IWP", "P123-IWP-0001")
    permit = cards.request(for_record_id=for_record)
    card = card_of(cards, permit)
    assert card is not None
    assert {line.label: line.value for line in card.lines}["For"] == "P123-IWP-0001"
    bare = card_of(cards, cards.request())
    assert bare is not None
    assert "For" not in [line.label for line in bare.lines]


def test_revalidated_appears_only_after_a_revalidation(cards: World) -> None:
    permit = cards.active()
    before = card_of(cards, permit)
    assert before is not None
    assert "Revalidated" not in [line.label for line in before.lines]
    cards.call("rob", "RevalidatePermit", permit=permit)
    after = card_of(cards, permit)
    assert after is not None
    assert {line.label: line.value for line in after.lines}["Revalidated"] == "1 times"


def test_a_voided_permit_a_record_of_another_type_and_a_miss_answer_none(cards: World) -> None:
    voided = cards.request()
    with open_uow(cards.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :v WHERE id = :i"),
            {"v": True, "i": voided},
        )
    isolation = cards.isolation()
    gas_test = cards.gas_test(cards.request())
    assert card_of(cards, voided) is None
    assert card_of(cards, isolation) is None
    assert card_of(cards, gas_test) is None
    assert card_of(cards, MADE_UP) is None
    assert card_of(cards, "not an id") is None


@pytest.mark.parametrize("reader", sorted(READERS))
def test_each_reader_sees_the_card_or_none_as_the_class_says(cards: World, reader: str) -> None:
    visible = cards.request()
    hidden = cards.request("dora", for_record_id=cards.hidden_record())
    assert card_of(cards, visible, READERS[reader]) is not None
    assert (card_of(cards, hidden, READERS[reader]) is not None) == (reader in READS_RESTRICTED)


def test_a_permit_of_a_restricted_for_record_answers_none_to_the_lowest_viewer(
    cards: World,
) -> None:
    hidden = cards.request("dora", for_record_id=cards.hidden_record())
    assert card_of(cards, hidden, cf.LOWEST) is None
    assert card_of(cards, hidden, CLEARED) is not None


def test_the_registry_finds_the_provider_for_permits_permit() -> None:
    point = EntryPoint("permits_permit", "tl_mod_permits.scan_card:provider", SCAN_CARD_ENTRY_POINT)
    found = load_scan_cards([point])
    assert list(found) == [PERMIT]
    assert isinstance(found[PERMIT], PermitScanCard)


def labelled(card: ScanCard | None) -> dict[str, str]:
    assert card is not None
    return {line.label: line.value for line in card.lines}


def test_no_gas_test_reads_none_taken_and_a_pass_is_shown_with_its_time(cards: World) -> None:
    permit = cards.approved("hot_work")
    assert labelled(card_of(cards, permit))["Gas test"] == "none taken"
    cards.call("uma", "RecordGasTest", permit=permit, instrument_text="MX6", o2_pct="20.9")
    card = card_of(cards, permit)
    assert labelled(card)["Gas test"] == "Pass at 07:00 UTC"
    assert card is not None and card.banner == "APPROVED - not issued"


def test_the_newest_gas_test_decides_and_a_failure_suspends_the_permit(cards: World) -> None:
    permit = cards.approved("hot_work")
    cards.call("uma", "RecordGasTest", permit=permit, instrument_text="MX6", o2_pct="20.9")
    cards.at += timedelta(minutes=1)
    cards.issue(permit)
    cards.at += timedelta(minutes=1)
    cards.call("rob", "RecordGasTest", permit=permit, instrument_text="MX6", co_ppm="40")
    card = card_of(cards, permit)
    assert labelled(card)["Gas test"] == "Fail at 07:02 UTC"
    assert card is not None
    assert shown_state(cards, permit, cards.at) == "Suspended"
    assert (card.banner, card.tone) == ("SUSPENDED", "stop")


def test_no_linked_isolation_means_no_isolations_line(cards: World) -> None:
    permit = cards.request()
    assert "Isolations" not in labelled(card_of(cards, permit))


def test_the_isolation_line_counts_the_verified_of_the_linked(cards: World) -> None:
    permit = cards.request()
    open_one = cards.isolation(permit)
    assert labelled(card_of(cards, permit))["Isolations"] == "0 of 1 verified"
    cards.isolation(permit, verified=True)
    assert labelled(card_of(cards, permit))["Isolations"] == "1 of 2 verified"
    cards.verify_isolation(open_one)
    assert labelled(card_of(cards, permit))["Isolations"] == "2 of 2 verified"


def test_the_isolation_count_follows_an_unlink(cards: World) -> None:
    permit = cards.request()
    cards.isolation(permit, verified=True)
    second = cards.isolation(permit)
    assert labelled(card_of(cards, permit))["Isolations"] == "1 of 2 verified"
    cards.call("uma", "UnlinkIsolation", permit=permit, isolation=second)
    assert labelled(card_of(cards, permit))["Isolations"] == "1 of 1 verified"


def test_a_hidden_isolation_counts_in_neither_number_and_its_text_is_never_shown(
    cards: World,
) -> None:
    permit = cards.request()
    cards.isolation(permit, verified=True)
    secret = cards.call(
        "dora",
        "ApplyIsolation",
        point_text="Secret valve V-9",
        energy="electrical",
        method="Lock and tag",
        lock_number="L-99",
        tag_number="T-99",
        point_record_id=cards.hidden_record(),
    )
    cards.link(permit, str(secret.stream_id))
    low = card_of(cards, permit, cf.LOWEST)
    assert low is not None and "Secret" not in low.model_dump_json()
    assert labelled(low)["Isolations"] == "1 of 1 verified"
    assert labelled(card_of(cards, permit, CLEARED))["Isolations"] == "1 of 2 verified"


def test_a_permit_hidden_for_the_viewer_is_still_none_with_the_new_lines(cards: World) -> None:
    hidden = cards.request("dora", for_record_id=cards.hidden_record())
    cards.isolation(hidden, verified=True)
    assert card_of(cards, hidden, cf.LOWEST) is None


def test_a_full_card_with_every_optional_line_stays_within_the_bound(cards: World) -> None:
    for_record = cards.record("awp.IWP", "P123-IWP-0002")
    permit = cards.approved("hot_work", for_record_id=for_record)
    cards.call("uma", "RecordGasTest", permit=permit, instrument_text="MX6", o2_pct="20.9")
    cards.at += timedelta(minutes=1)
    cards.issue(permit)
    cards.call("rob", "RevalidatePermit", permit=permit)
    cards.isolation(permit, verified=True)
    card = card_of(cards, permit)
    assert card is not None
    assert [line.label for line in card.lines] == [
        "Type",
        "Area",
        "Holder",
        "Location",
        "For",
        "Gas test",
        "Isolations",
        "Revalidated",
    ]
    assert len(card.lines) <= MAX_LINES


def test_the_card_opens_the_form_page_only_for_an_approved_permit(cards: World) -> None:
    approved = card_of(cards, cards.approved())
    assert approved is not None
    assert approved.open_path == f"/web/forms/for/{approved.key}?project=P123"
    for other in (cards.request(), cards.active()):
        card = card_of(cards, other)
        assert card is not None and card.open_path is None


# --- a lapsed permit that cannot be revalidated (P2-SITEFORMS-S14c) ------------------------------


def _utc(text_: str) -> datetime:
    return datetime.fromisoformat(f"{text_}+00:00")


@pytest.fixture
def toronto(cards: World) -> World:
    """The site on the setting's default zone."""
    with open_uow(cards.db) as uow:
        set_setting(
            uow, key="project.time_zone", layer="company", value="America/Toronto",
            actor="user:sue", source="test", reason="test",
        )  # fmt: skip
    return cards


def issued(world: World, kind: str, first: str, last: str, at: str) -> str:
    """A permit of ``kind`` for the window ``first``..``last``, issued at ``at`` (UTC)."""
    world.at = _utc(at)
    permit = world.approved(kind, needed_from=first, needed_until=last)
    if kind == "hot_work":
        world.gas_test(permit)
    world.issue(permit)
    return permit


#: kind, needed_from, needed_until, issued at, the moment, the handler's refusal (None: accepted).
MOMENTS = {
    "window-before": ("general", "2027-01-15", "2027-01-16", "2027-01-15T12:00",
                      "2027-01-17T10:59", None),
    "window-at": ("general", "2027-01-15", "2027-01-16", "2027-01-15T12:00",
                  "2027-01-17T11:00", MSG_WINDOW_OVER),
    "window-night": ("general", "2027-01-15", "2027-01-16", "2027-01-15T12:00",
                     "2027-01-17T07:00", None),
    "days-before": ("general", "2027-01-15", "2027-01-30", "2027-01-15T12:00",
                    "2027-01-22T11:59", None),
    "days-at": ("general", "2027-01-15", "2027-01-30", "2027-01-15T12:00",
                "2027-01-22T12:00", MSG_MAX_DAYS),
    "shift-kind-before": ("hot_work", "2027-01-15", "2027-01-30", "2027-01-15T12:00",
                          "2027-01-16T11:59", None),
    "shift-kind-at": ("hot_work", "2027-01-15", "2027-01-30", "2027-01-15T12:00",
                      "2027-01-16T12:00", MSG_MAX_DAYS),
    "spring-before": ("general", "2027-03-12", "2027-03-13", "2027-03-12T12:00",
                      "2027-03-14T09:59", None),
    "spring-at": ("general", "2027-03-12", "2027-03-13", "2027-03-12T12:00",
                  "2027-03-14T10:00", MSG_WINDOW_OVER),
    "fall-before": ("general", "2027-11-05", "2027-11-06", "2027-11-05T11:00",
                    "2027-11-07T10:59", None),
    "fall-at": ("general", "2027-11-05", "2027-11-06", "2027-11-05T11:00",
                "2027-11-07T11:00", MSG_WINDOW_OVER),
    "days-spring-before": ("general", "2027-03-10", "2027-03-30", "2027-03-10T12:00",
                           "2027-03-17T11:59", None),
    "days-spring-at": ("general", "2027-03-10", "2027-03-30", "2027-03-10T12:00",
                       "2027-03-17T12:00", MSG_MAX_DAYS),
}  # fmt: skip


@pytest.mark.parametrize("case", list(MOMENTS))
def test_the_card_asks_to_revalidate_only_when_the_command_takes_it(
    toronto: World, case: str
) -> None:
    kind, first, last, issued_at, moment, refusal = MOMENTS[case]
    permit = issued(toronto, kind, first, last, issued_at)
    toronto.at = _utc(moment)
    if kind == "hot_work":
        toronto.gas_test(permit)  # the command asks for a fresh test before it looks at time
    card = card_of(toronto, permit)
    assert card is not None
    word = "revalidate" if refusal is None else "request a new one"
    assert (card.banner, card.tone) == (f"LAPSED - {word}", "stop")
    if refusal is None:
        toronto.call("rob", "RevalidatePermit", permit=permit)
    else:
        with pytest.raises(PermitRuleError, match=refusal):
            toronto.call("rob", "RevalidatePermit", permit=permit)


def test_renewable_takes_each_term_alone_and_ignores_what_is_not_known() -> None:
    at = _utc("2027-01-20T12:00")
    then = at - timedelta(days=2)
    assert rules.renewable(False, None, None, None, at)
    assert rules.renewable(False, then, None, None, at)
    assert rules.renewable(False, None, 2, None, at)
    assert rules.renewable(False, then, 3, at + timedelta(seconds=1), at)
    assert not rules.renewable(True, None, None, None, at)
    assert not rules.renewable(False, None, None, at, at)
    assert not rules.renewable(False, then, 2, None, at)


def renewable_of(world: World, permit: str) -> tuple[str, bool]:
    """The shown state and ``renewable`` of the permit's detail at the world's clock."""
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        scope, key = conn.execute(
            text("SELECT scope, key FROM cur_core_record WHERE id = :i"), {"i": permit}
        ).one()
        detail = views.permit_detail(conn, str(scope), str(key), now=world.at, viewer=cf.LOWEST)
    assert detail is not None
    return detail.row.state, detail.renewable


def test_a_suspended_permit_past_its_window_is_not_renewable_and_resume_is_refused(
    toronto: World,
) -> None:
    permit = issued(toronto, "general", "2027-01-15", "2027-01-16", "2027-01-15T12:00")
    toronto.call("uma", "SuspendPermit", permit=permit, reason="Gas alarm")
    toronto.at = _utc("2027-01-17T10:59")
    assert renewable_of(toronto, permit) == ("Suspended", True)
    toronto.at = _utc("2027-01-17T11:00")
    assert renewable_of(toronto, permit) == ("Suspended", False)
    with pytest.raises(PermitRuleError, match=MSG_WINDOW_OVER):
        toronto.call("sue", "ResumePermit", permit=permit)


def _fails(*_args: object) -> None:
    raise ValueError("unreadable")


@pytest.mark.parametrize(
    ("broken", "moment", "banner"),
    [
        # the kind is gone: no longest validity is known, the window still counts
        ("kind_rule", "2027-01-22T12:00", "LAPSED - revalidate"),
        ("kind_rule", "2027-01-31T11:00", "LAPSED - request a new one"),
        # the site's settings cannot be read: no window is known, the longest validity still counts
        ("window_end", "2027-01-22T11:00", "LAPSED - revalidate"),
        ("window_end", "2027-01-31T11:00", "LAPSED - request a new one"),
    ],
)
def test_a_failed_read_behind_renewable_still_gives_a_stop_card(
    toronto: World, monkeypatch: pytest.MonkeyPatch, broken: str, moment: str, banner: str
) -> None:
    permit = issued(toronto, "general", "2027-01-15", "2027-01-30", "2027-01-15T12:00")
    one_day = issued(toronto, "general", "2027-01-15", "2027-01-15", "2027-01-15T12:00")
    toronto.at = _utc(moment)
    monkeypatch.setattr(views, broken, _fails)
    card, of_one_day = card_of(toronto, permit), card_of(toronto, one_day)
    assert card is not None and of_one_day is not None
    assert (card.banner, card.tone) == (banner, "stop")
    assert of_one_day.banner == "LAPSED - request a new one"
