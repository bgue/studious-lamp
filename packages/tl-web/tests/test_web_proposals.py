"""The proposals page on the web: ``GET /web/p/{project}/proposals`` (P2-WEB B-T02), read only.

The ledger is the seeded hidden world (``world``, read-only tests) or its own copy (``fresh_world``,
tests that file a proposal or take a permission away). The pending proposals are the agent's
``open`` and ``restricted`` ones (``extra_ids["open_proposal"]``, ``["restricted_proposal"]``).
A row is what the read gives the viewer; a hidden proposal is in no row, no count and its panel
is the one 404 page. The page has no button, and a plain reader sees no proposal id.
"""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.auth.errors import ForbiddenError
from tl_core.intent import Intent, IntentRef, IntentToward
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord
from tl_core.services.records import handle_create_record
from tl_web import present, routers
from tl_web.log import LOGS

P = "/web/p/P123"
PAGE = f"{P}/proposals"
SCOPE = "project:P123"
COLUMNS = ("Number", "Summary", "State", "Agent")
UNKNOWN = "P999999"


def listed(w: Any, name: str, *, all_statuses: bool = False) -> list[Any]:
    return list(w.reads(name).list_proposals(SCOPE, all_statuses=all_statuses, limit=500))


def count_line(n: int) -> str:
    return present.web_summary(f"{n} proposals · from the oldest 500 filed")


def labels_for(w: Any, name: str) -> Any:
    return present.load_labels(present.as_client(w.reads(name)), SCOPE)


def test_the_page_is_mounted_and_registered() -> None:
    import tl_web.pages.proposals as proposals_page

    assert any(r is proposals_page.router for r in routers.page_routers())
    assert LOGS["proposals"].SLUG == "proposals"


@pytest.mark.parametrize("reader", ["bob", "boss"])
def test_the_rows_are_the_pending_proposals_oldest_first_with_the_terminals_cells(
    world: Any, htmlkit: Any, reader: str
) -> None:
    w = world
    doc = htmlkit.parse(w.web(reader).client.get(PAGE).text)
    rows = listed(w, reader)
    assert rows, "the seeded world holds pending proposals"
    assert [r.get("data-number") for r in doc.log_rows()] == [f"P{p.seq}" for p in rows]
    labels = labels_for(w, reader)
    full = [
        (
            f"P{p.seq}",
            p.summary,
            p.status.capitalize(),
            present.display.actor_label(labels, p.agent),
        )
        for p in rows
    ]
    assert doc.rows("log-table") == htmlkit.project_cells(doc.headers("log-table"), COLUMNS, full)
    assert doc.headers("log-table")[0] == "Number" and "State" in doc.headers("log-table")


def test_status_all_lists_every_status_and_the_count_is_of_the_rows(
    world: Any, htmlkit: Any
) -> None:
    w = world
    web = w.web("bob").client
    everything = htmlkit.parse(web.get(PAGE, params={"status": "all"}).text)
    assert [r.get("data-number") for r in everything.log_rows()] == [
        f"P{p.seq}" for p in listed(w, "bob", all_statuses=True)
    ]
    assert everything.status() == count_line(len(listed(w, "bob", all_statuses=True)))
    pending = htmlkit.parse(web.get(PAGE).text)
    assert pending.status() == count_line(len(listed(w, "bob")))


def test_a_value_other_than_all_is_as_if_absent(world: Any, htmlkit: Any) -> None:
    web = world.web("bob").client
    plain = htmlkit.parse(web.get(PAGE).text)
    for value in ("", "pending", "ALL", "accepted"):
        other = htmlkit.parse(web.get(PAGE, params={"status": value}).text)
        assert [r.get("data-number") for r in other.log_rows()] == [
            r.get("data-number") for r in plain.log_rows()
        ], value
        assert other.status() == plain.status(), value


def test_a_restricted_proposal_is_in_no_row_and_no_count_for_a_plain_reader(
    world: Any, htmlkit: Any
) -> None:
    w = world
    hidden = w.hidden.extra_ids["restricted_proposal"]
    seq = next(p.seq for p in listed(w, "boss", all_statuses=True) if p.proposal_id == hidden)
    query = {"status": "all"}
    bob = w.web("bob").client
    doc = htmlkit.parse(bob.get(PAGE, params=query).text)
    assert f"P{seq}" not in [r.get("data-number") for r in doc.log_rows()]
    assert doc.status() == count_line(len(listed(w, "bob", all_statuses=True)))
    assert hidden not in bob.get(PAGE, params=query).text
    cleared = htmlkit.parse(w.web("ctl").client.get(PAGE, params=query).text)
    assert f"P{seq}" in [r.get("data-number") for r in cleared.log_rows()]


def test_a_restricted_proposal_panel_is_the_unknown_numbers_404_for_a_plain_reader(
    world: Any,
) -> None:
    w = world
    hidden = w.hidden.extra_ids["restricted_proposal"]
    seq = next(p.seq for p in listed(w, "boss", all_statuses=True) if p.proposal_id == hidden)
    bob = w.web("bob").client
    query = {"status": "all"}
    missing = bob.get(f"{PAGE}/panel/{UNKNOWN}", params=query)
    hidden_panel = bob.get(f"{PAGE}/panel/P{seq}", params=query)
    assert missing.status_code == 404 and hidden_panel.status_code == 404
    assert hidden_panel.content == missing.content
    assert bob.get(f"{PAGE}/panel/P{seq}", params=query).content == missing.content


def test_a_reader_without_proposal_read_gets_the_404_page_for_page_and_panel(
    fresh_world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = fresh_world
    key = w.hidden.extra_ids["open_proposal"]
    open_seq = next(p.seq for p in listed(w, "boss") if p.proposal_id == key)
    authorizer = w.app.state.ctx.authorizer
    real = authorizer.authorize

    def deny(principal: Any, action: str, resource: str) -> None:
        if action == "proposal.read":
            raise ForbiddenError("no proposal.read")
        real(principal, action, resource)

    monkeypatch.setattr(authorizer, "authorize", deny)
    bob = w.web("bob").client
    missing = bob.get(f"{PAGE}/panel/{UNKNOWN}")
    page = bob.get(PAGE)
    panel = bob.get(f"{PAGE}/panel/P{open_seq}")
    assert page.status_code == 404 and panel.status_code == 404
    assert page.content == missing.content and panel.content == missing.content


def test_a_summary_with_markup_is_escaped(fresh_world: Any, htmlkit: Any) -> None:
    w = fresh_world
    planted = '<script>alert("x")</script> filed'
    command = CreateRecord(
        actor="agent:bot",
        source="mcp:bot",
        scope=SCOPE,
        record_type="core.Record",
        title="Planted",
        key="P123-REC-0077",
    )
    with w.backend(False) as uow:
        proposals.propose(
            uow, tool="create_record", agent="agent:bot", command=command, summary=planted
        )
    text = w.web("bob").client.get(PAGE).text
    assert '<script>alert("x")' not in text
    assert "&lt;script&gt;alert" in text
    assert htmlkit.parse(text).by_id("log-panel") is not None


def test_no_button_in_the_panel_or_the_action_bar(world: Any, htmlkit: Any) -> None:
    w = world
    rows = listed(w, "bob")
    doc = htmlkit.parse(w.web("boss").client.get(PAGE, params={"sel": f"P{rows[0].seq}"}).text)
    assert doc.buttons() == []
    for region in ("log-panel", "log-actions"):
        node = doc.by_id(region)
        assert node is not None and node.find("button") is None, region


def test_the_panel_says_what_the_proposal_would_do_and_how_to_decide(
    world: Any, htmlkit: Any
) -> None:
    w = world
    key = w.hidden.extra_ids["open_proposal"]
    proposal = next(p for p in listed(w, "boss") if p.proposal_id == key)
    doc = htmlkit.parse(w.web("boss").client.get(PAGE, params={"sel": f"P{proposal.seq}"}).text)
    panel = doc.region_text("log-panel")
    assert f"P{proposal.seq} · {proposal.summary}" in panel
    assert "State: Pending" in panel
    assert f"What: {present.display.humanize(proposal.command_type)}" in panel
    assert "Accept or reject it with the command line." in panel


def test_plain_mode_shows_no_proposal_id_and_the_admin_technical_view_does(
    world: Any, htmlkit: Any
) -> None:
    w = world
    key = w.hidden.extra_ids["open_proposal"]
    seq = next(p.seq for p in listed(w, "boss") if p.proposal_id == key)
    params = {"sel": f"P{seq}"}
    bob = htmlkit.parse(w.web("bob").client.get(PAGE, params=params).text)
    assert key not in bob.region_text("log-panel") and key not in bob.region_text("log-crumb")
    asked = htmlkit.parse(w.web("bob").client.get(PAGE, params=params | {"mode": "technical"}).text)
    assert asked.status() == present.REFUSAL
    assert key not in asked.region_text("log-panel")
    plain = htmlkit.parse(w.web("boss").client.get(PAGE, params=params).text)
    assert key not in plain.region_text("log-panel")
    technical = htmlkit.parse(
        w.web("boss").client.get(PAGE, params=params | {"mode": "technical"}).text
    )
    assert f"proposal_id: {key}" in technical.region_text("log-panel")


def test_the_agent_is_401_and_an_empty_project_says_so(world: Any, htmlkit: Any) -> None:
    w = world
    assert w.web("bot").client.get(PAGE).status_code == 401
    empty = w.web("bob").client.get("/web/p/EMPTY/proposals")
    assert empty.status_code == 200
    doc = htmlkit.parse(empty.text)
    assert doc.log_rows() == [] and doc.status() == count_line(0)
    assert "No items." in doc.region_text("log-table")
    assert doc.regions() == list(htmlkit.LOG_REGIONS)


@pytest.mark.parametrize("name", ["bad%20project", "x" * 80])
def test_a_bad_project_name_is_the_404_page(world: Any, name: str) -> None:
    bob = world.web("bob").client
    assert bob.get(f"/web/p/{name}/proposals").content == bob.get("/web/nowhere").content


def test_the_intent_names_records_by_key_and_a_hidden_one_as_not_available(
    fresh_world: Any, htmlkit: Any
) -> None:
    """The lines are the terminal's; no stored id is printed, of a readable record or a hidden."""
    w = fresh_world
    hidden = w.ids["commercial"]
    made = CreateRecord(
        actor="user:boss",
        source="test",
        scope=SCOPE,
        record_type="core.Record",
        title="Seen",
        key="P123-REC-0078",
    )
    with w.backend(False) as uow:
        seen = str(handle_create_record(uow, made).stream_id)
    command = CreateRecord(
        actor="agent:bot",
        source="mcp:bot",
        scope=SCOPE,
        record_type="core.Record",
        title="Planted",
        key="P123-REC-0079",
        intent=Intent(
            why="the count is off",
            next=[IntentRef(command="UpdateRecord", target=seen)],
            toward=IntentToward(target=seen, condition="counted again"),
        ),
    )
    with w.backend(False) as uow:
        filed = proposals.propose(
            uow, tool="create_record", agent="agent:bot", command=command, summary="Count it"
        )
    row = next(p for p in listed(w, "bob") if p.summary == "Count it")
    assert filed is not None
    web = w.web("bob").client
    panel = htmlkit.parse(web.get(PAGE, params={"sel": f"P{row.seq}"}).text).region_text(
        "log-panel"
    )
    assert "Why: the count is off" in panel
    assert "Next: UpdateRecord P123-REC-0078" in panel
    assert "Toward: P123-REC-0078 -> counted again" in panel
    assert seen not in panel and hidden not in panel
