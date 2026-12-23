"""The content rule, the events, the body MAC and the surfaces that must not show a binding (S3)."""

from __future__ import annotations

import json
import string
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from hypothesis import given  # noqa: E402
from hypothesis import strategies as st  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.notify import templates  # noqa: E402
from tl_core.channels.notify.send import LABEL_BODY, body_mac  # noqa: E402
from tl_core.channels.notify.sources import SOURCES  # noqa: E402
from tl_core.channels.notify.templates import TEMPLATE_IDS, TemplateError, render  # noqa: E402
from tl_core.query.api import QuerySpec, run_query  # noqa: E402
from tl_core.services.feed_queries import list_feed  # noqa: E402
from tl_core.services.link_queries import search_linkable  # noqa: E402
from tl_core.services.queries import list_records  # noqa: E402
from tl_mod_channel.handlers.hashing import LABEL_BODY as MODULE_LABEL  # noqa: E402
from tl_mod_channel.handlers.hashing import Hasher  # noqa: E402
from tl_testkit.channels.notify_world import Lab, chat, clock, db, key_of, lab, sms  # noqa: E402

__all__ = ["chat", "clock", "db", "lab", "sms"]
TEXT = st.text(min_size=1, max_size=60)


def test_the_template_set_is_closed_and_every_filling_is_key_kind_or_link() -> None:
    assert TEMPLATE_IDS == {
        "notice.blocking",
        "notice.safety",
        "optout.confirm",
        "help",
        "unknown_key",
        # the stop-work lines of S6b (tests/test_channels_stopwork_templates.py holds their texts)
        "halt.which",
        "halt.none",
        "halt.toomany",
        "halt.echo",
        "halt.done",
        "halt.partial",
        "halt.nothing",
        "halt.refused",
        "halt.cancelled",
        "halt.told",
        "halt.limit",
        # the keyed confirm of a form (tests/test_channels_stopwork_templates.py)
        "form.wrong",
        "form.void",
        "form.locked",
        "form.expired",
        "form.changed",
        "form.refused",
        # a form filled by message (tests/test_channels_formfill_lines.py holds their texts)
        "form.list",
        "form.empty",
        "form.nofill",
        "form.exists",
        "form.dropped",
        "form.saved",
        "form.link",
        "form.ready",
        "form.idle",
        "form.bad",
        "form.first",
        "form.required",
        "form.toolong",
        "form.hint",
        "form.question",
        "form.review",  # P2-SITEFORMS S7
        "form.review_long",
        "form.sent",
        "optout.fill",
        "notice.form_due",  # P2-SITEFORMS S7b
    }
    for line in templates._TEXTS["en"].values():  # pyright: ignore[reportPrivateUsage]
        fields = {f for _, f, _, _ in string.Formatter().parse(line) if f}
        assert fields <= {
            "kind",
            "key",
            "link",
            "keys",
            "skipped",
            "tries",
            "items",
            "shape",
            "prompt",
            "code",
            "answers",
            "count",
        }
    assert "START" in render("optout.confirm") and "STOP" in render("help")
    assert render("unknown_key") == "Throughline: no record was found for that key."


def test_the_form_due_notice_names_the_distribution_key_and_nothing_a_controller_typed() -> None:
    line = render("notice.form_due", key="P200-FDS-0001", kind="form", url="https://tl.example/r")
    assert line == (
        "Throughline: form P200-FDS-0001 is due. Reply FORMS to see it. https://tl.example/r"
    )
    assert render("notice.form_due", key="P200-FDS-0001", kind="form").endswith("to see it.")
    with pytest.raises(TemplateError):  # a heading is not a key
        render("notice.form_due", key="Daily pre-start", kind="form")
    with pytest.raises(TemplateError):  # and the kind word is from the closed set
        render("notice.form_due", key="P200-FDS-0001", kind="heading")


def test_a_template_is_filled_as_the_brief_shows() -> None:
    line = render(
        "notice.blocking", key="PI-311", kind="punch item", url="https://tl.example/r/PI-311"
    )
    assert line == "Throughline: punch item PI-311 needs you. https://tl.example/r/PI-311"
    assert render("notice.blocking", key="PI-311", kind="punch item").endswith("needs you.")


@given(title=TEXT)
def test_a_title_place_or_name_cannot_take_the_place_of_a_filling(title: str) -> None:
    for template in ("notice.blocking", "notice.safety"):
        for field in ({"key": title}, {"kind": title}, {"url": title}):
            values: dict[str, Any] = {
                "key": "PI-1",
                "kind": "punch item",
                "url": "https://tl.example/x",
                **field,
            }
            try:
                line = render(template, **values)
            except TemplateError:
                continue
            # accepted only when it is a key, a kind word or a web address, never free text
            assert title in (values["key"], values["kind"], values["url"])
            assert "{" not in line


@given(extra=st.sampled_from(["title", "place", "name", "description", "assignee"]), value=TEXT)
def test_render_takes_no_other_keyword(extra: str, value: str) -> None:
    with pytest.raises(TypeError):
        render("notice.blocking", key="PI-1", kind="punch item", **{extra: value})  # type: ignore[arg-type]


def test_the_line_sent_holds_the_key_the_kind_and_the_link_and_nothing_else(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch(
        "user:rgarcia", subject="Zebra title of the guard", description="Yellow pump place"
    )
    lab.run()
    body = lab.sms.outbox[0].message.body
    key = key_of(lab, item)
    assert (
        body
        == f"Throughline: punch item {key} needs you. https://tl.example/web/p/P123/records/{key}"
    )
    for private in ("Zebra", "Yellow", "pump", "A1", "Rgarcia", "rgarcia", "Uma", "uma"):
        assert private not in body


#: The four test worlds moved to tl_testkit.channels name ``channels.notify``: no agent path.
MOVED_WORLDS = {
    f"tl-testkit/src/tl_testkit/channels/{name}"
    for name in ("notify_world.py", "inbound_world.py", "stopwork_world.py", "relay_world.py")
}


def agent_path_hits(packages: Path) -> list[str]:
    """The files of ``packages`` outside tl-core (less the four moved worlds, by exact path) that
    name core's notify or service package."""
    hits: list[str] = []
    for path in sorted(packages.glob("*/src/**/*.py")):
        rel = path.relative_to(packages).as_posix()
        if rel.startswith("tl-core/") or rel in MOVED_WORLDS:
            continue
        found = path.read_text()
        if "channels.notify" in found or "channels.service" in found:
            hits.append(rel)
    return hits


def test_the_source_table_is_closed_and_core_only() -> None:
    assert set(SOURCES) == {"PunchItem.Raised"}
    assert agent_path_hits(Path(__file__).resolve().parents[2]) == []  # no agent path


def test_only_the_four_moved_worlds_are_skipped_by_that_scan(tmp_path: Path) -> None:
    """A planted ``x_world.py`` in an api package, or a world of another name or
    place in the testkit still fails the scan; the four moved files are skipped."""
    planted = {
        "tl-api/src/tl_api/x_world.py",
        "tl-testkit/src/tl_testkit/channels/other_world.py",
        "tl-testkit/src/tl_testkit/other/notify_world.py",
    }
    for rel in sorted(planted | MOVED_WORLDS):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("from tl_core.channels.notify import send\n")
    assert set(agent_path_hits(tmp_path)) == planted


def test_the_body_mac_is_the_one_the_module_makes_and_needs_a_key(lab: Lab) -> None:
    binding = lab.bind("rgarcia", lab.sms)
    assert LABEL_BODY == MODULE_LABEL
    with open_uow(lab.db) as uow:
        conn = uow.conn()
        assert body_mac(conn, 1, "hello", lab.clock.now) == Hasher(conn, 1, lab.clock.now).body(
            "hello"
        )
        assert body_mac(conn, 7, "hello", lab.clock.now) is None  # no such key: no send
    assert binding


def test_a_missing_key_sends_nothing_and_says_so(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    with open_uow(lab.db) as uow:
        from sqlalchemy import text

        uow.conn().execute(text("DELETE FROM int_secret"))
    lab.punch("user:rgarcia")
    lab.run()
    assert lab.sms.outbox == [] and "the message key is not available" in lab.feed()[0]


def test_no_channel_event_holds_a_record_id_a_key_a_title_a_body_or_an_address(lab: Lab) -> None:
    lab.bind("rgarcia", lab.sms)
    item = lab.punch("user:rgarcia", subject="Zebra title of the guard")
    lab.run()
    key = key_of(lab, item)
    payloads = [
        json.dumps(r.payload) if not isinstance(r.payload, str) else r.payload
        for r in lab.rows(
            "SELECT payload FROM events WHERE event_type LIKE 'Channel.%' "
            "OR event_type LIKE 'Binding.%'"
        )
    ]
    assert len(payloads) >= 4
    body = lab.sms.outbox[0].message.body
    for payload in payloads:
        for private in (item, key, "Zebra", body, "4165550101", "+1416"):  # ids are random text
            assert private not in payload
    (notice,) = lab.notices()
    assert (notice.record_id, notice.record_key) == (item, key)  # they live in the table only
    (sent,) = [
        p for p in payloads if '"Channel.MessageSent"' in p or "body_mac" in p and "notice_id" in p
    ]
    assert json.loads(sent)["notice_id"] == notice.notice_id


def test_no_card_list_search_or_feed_shows_a_binding_after_a_notice(lab: Lab) -> None:
    binding = lab.bind("rgarcia", lab.sms)
    lab.punch("user:rgarcia")
    lab.run()
    with open_uow(lab.db, readonly=True) as uow:
        listed = list_records(uow, "project:P123") + list_records(uow, "company")
        queried = run_query(uow, QuerySpec(scope="company", record_type="channel.Binding"))
        linkable = search_linkable(uow, "project:P123", "") + search_linkable(uow, "company", "")
        pages = [list_feed(uow, "project:P123"), list_feed(uow, "company")]
    assert all(r["id"] != binding and r["type"] != "channel.Binding" for r in listed + queried)
    assert all(t.id != binding for t in linkable)
    for page in pages:
        assert binding not in page.labels
        assert all(binding not in item.record_ids for item in page.items)
        assert all("BND-" not in item.summary for item in page.items)
    assert [i.actor for i in pages[0].items].count("svc:channel-notifier") == 1  # the line is there


def test_a_feed_line_about_a_record_the_reader_may_not_see_is_tagged_to_it(lab: Lab) -> None:
    """The key is a record tag even when the viewer of the unit of work cannot read the record,
    so the feed hides the line with the record (an untagged line would leak the key)."""
    secret = lab.world.hidden_record()
    item = str(
        lab.world.call(
            "dora", "RaisePunchItem", subject="S", assignee="user:dora", from_record_id=secret
        ).stream_id
    )
    lab.run()
    (payload,) = [
        r.payload for r in lab.rows("SELECT payload FROM events WHERE event_type = 'Feed.Posted'")
    ]
    assert json.loads(payload)["record_ids"] == [item]
