"""Feed routes: the page, one post, completion, the four feed commands and their errors."""

from __future__ import annotations

from datetime import date
from typing import Any

from tl_core import confidentiality
from tl_core.services.commands import Command
from tl_core.services.feed import PostToFeed, handle_post
from tl_core.services.links import (
    AcceptLink,
    AddLink,
    handle_accept_link,
    handle_add_link,
)
from tl_mod_correspondence.handlers.create import create_item
from tl_mod_correspondence.testing import CorrWorld
from tl_testkit.api.harness import SCOPE, Harness


def post(h: Harness, body: str, scope: str = SCOPE, **extra: object) -> str:
    response = h.client.post("/commands/PostToFeed", json={"scope": scope, "body": body, **extra})
    assert response.status_code == 200, response.text
    return response.json()["stream_id"]


def test_a_post_is_listed_with_its_author_and_the_token_actor(harness: Harness) -> None:
    post_id = post(harness, "Hello #hold")
    page = harness.client.get("/feed", params={"scope": SCOPE, "item_type": "post"})
    assert page.status_code == 200
    items = page.json()["items"]
    assert [(i["id"], i["actor"], i["summary"], i["importance"]) for i in items] == [
        (post_id, "user:alice", "Hello #hold", "high")
    ]
    assert page.json()["next_before"] is None


def test_the_body_cannot_set_the_actor(harness: Harness) -> None:
    response = harness.client.post(
        "/commands/PostToFeed", json={"scope": SCOPE, "body": "hi", "actor": "user:mallory"}
    )
    assert response.status_code == 422


def test_a_post_that_names_a_record_suggests_a_link_and_offers_a_constraint(
    harness: Harness,
) -> None:
    record_id = harness.create_record("P123-REC-0001", "Spool").stream_id
    created = harness.client.post(
        "/commands/PostToFeed", json={"scope": SCOPE, "body": "Spool #P123-REC-0001 on #hold"}
    )
    assert [e["event_type"] for e in created.json()["events"]] == ["Feed.Posted", "Link.Suggested"]
    page = harness.client.get("/feed", params={"scope": SCOPE, "record_id": record_id}).json()
    post_id = page["items"][0]["id"]
    assert page["labels"][record_id] == "P123-REC-0001"
    assert page["suggestions"][post_id][0]["kind"] == "constraint"


def test_parameters_are_validated(harness: Harness) -> None:
    for params in (
        {"scope": SCOPE, "limit": 0},
        {"scope": SCOPE, "limit": 201},
        {"scope": SCOPE, "item_type": "nope"},
        {"scope": SCOPE, "tag": "x" * 201},
        {"scope": ""},
        {},
    ):
        assert harness.client.get("/feed", params=params).status_code == 422, params
    bad = harness.client.get("/feed/complete", params={"scope": SCOPE, "sigil": "$"})
    assert bad.status_code == 422


def test_one_post_and_the_error_for_an_unknown_or_foreign_one(harness: Harness) -> None:
    post_id = post(harness, "mine")
    found = harness.client.get(f"/feed/posts/{post_id}", params={"scope": SCOPE})
    assert found.status_code == 200 and found.json()["summary"] == "mine"
    other = harness.client.get(f"/feed/posts/{post_id}", params={"scope": "project:P999"})
    assert other.status_code == 404 and other.json()["error"] == "post_not_found"
    missing = harness.client.post(
        "/commands/EditPost", json={"scope": SCOPE, "post_id": "01NOSUCH", "body": "x"}
    )
    assert missing.status_code == 404 and missing.json()["error"] == "post_not_found"


def test_service_errors_use_the_table(harness: Harness) -> None:
    company = harness.client.post("/commands/PostToFeed", json={"scope": "company", "body": "x"})
    assert company.status_code == 422 and company.json()["error"] == "invalid_scope"
    blank = harness.client.post("/commands/PostToFeed", json={"scope": SCOPE, "body": "  "})
    assert blank.status_code == 422 and blank.json()["error"] == "validation_error"
    post_id = post(harness, "to retract")
    done = harness.client.post(
        "/commands/RetractPost", json={"scope": SCOPE, "post_id": post_id, "reason": "mistake"}
    )
    assert done.status_code == 200
    again = harness.client.post(
        "/commands/EditPost", json={"scope": SCOPE, "post_id": post_id, "body": "x"}
    )
    assert again.status_code == 409 and again.json()["error"] == "post_retracted"


def test_reading_the_feed_needs_a_token(harness: Harness) -> None:
    anon = harness.client_for(None)
    for path in ("/feed", "/feed/complete", "/feed/posts/x"):
        assert anon.get(path, params={"scope": SCOPE}).status_code == 401, path


def test_pages_follow_next_before(harness: Harness) -> None:
    for n in range(3):
        post(harness, f"post {n}")
    first = harness.client.get("/feed", params={"scope": SCOPE, "item_type": "post", "limit": 2})
    assert [i["summary"] for i in first.json()["items"]] == ["post 2", "post 1"]
    rest = harness.client.get(
        "/feed",
        params={
            "scope": SCOPE,
            "item_type": "post",
            "limit": 2,
            "before_seq": first.json()["next_before"],
        },
    )
    assert [i["summary"] for i in rest.json()["items"]] == ["post 0"]


def test_only_the_author_edits_or_retracts_a_post_and_anyone_reacts(harness: Harness) -> None:
    post_id = post(harness, "mine")  # alice's token
    bob = harness.client_for("user:bob")
    edit = bob.post(
        "/commands/EditPost", json={"scope": SCOPE, "post_id": post_id, "body": "rewritten"}
    )
    assert edit.status_code == 403 and edit.json()["error"] == "not_post_author"
    retract = bob.post(
        "/commands/RetractPost", json={"scope": SCOPE, "post_id": post_id, "reason": "mine now"}
    )
    assert retract.status_code == 403 and retract.json()["error"] == "not_post_author"
    react = bob.post(
        "/commands/ReactToPost", json={"scope": SCOPE, "post_id": post_id, "reaction": "ack"}
    )
    assert react.status_code == 200
    page = harness.client.get("/feed", params={"scope": SCOPE, "item_type": "post"}).json()
    assert page["items"][0]["summary"] == "mine" and not page["items"][0]["retracted"]
    own = harness.client.post(
        "/commands/EditPost", json={"scope": SCOPE, "post_id": post_id, "body": "better"}
    )
    assert own.status_code == 200


def test_an_agent_cannot_claim_another_source_on_a_post(harness: Harness) -> None:
    from tl_api.tokens import add_token

    token = add_token(harness.settings.tokens_path, "agent:triage")
    agent = harness.client_for(None)
    agent.headers.update({"Authorization": f"Bearer {token}"})
    for claimed in ("tui", "cli", "mcp:someone-else", "sim:run1"):
        response = agent.post(
            "/commands/PostToFeed", json={"scope": SCOPE, "body": "hello", "source": claimed}
        )
        assert response.status_code == 200, response.text
        assert response.json()["events"][0]["source"] == "mcp:triage", claimed
    # a person keeps choosing their own source (tui, cli, api ...)
    mine = harness.client.post(
        "/commands/PostToFeed", json={"scope": SCOPE, "body": "hello", "source": "tui"}
    )
    assert mine.json()["events"][0]["source"] == "tui"
    # the agent's own edit and reaction are labelled the same way
    own = response.json()["stream_id"]
    react = agent.post(
        "/commands/ReactToPost",
        json={"scope": SCOPE, "post_id": own, "reaction": "ack", "source": "cli"},
    )
    assert react.json()["events"][0]["source"] == "mcp:triage"


CHANGE = {"changes": {"title": ["before", "after"]}}


def test_a_card_counts_records_and_leaves_out_what_the_reader_may_not_read(
    harness: Harness,
) -> None:
    items = CorrWorld(harness.db)
    open_id = items.forge_item("P123-COR-0001", subject="Open letter")
    secret = items.forge_item("P123-COR-0002", subject="Secret", confidentiality="restricted")
    for item_id in (open_id, open_id, secret):  # one burst, a hidden event last
        items.forge_item_event(item_id, "Record.Updated", CHANGE)
    body = harness.client_for("user:bob").get("/feed", params={"scope": SCOPE}).json()
    (card,) = [i for i in body["items"] if "updated" in i["summary"]]
    assert (card["summary"], card["event_count"]) == ("u updated a record", 1)
    assert card["record_ids"] == [open_id] and secret not in body["labels"]
    events = items.rows("SELECT seq FROM events WHERE event_type = 'Record.Updated' ORDER BY seq")
    assert card["seq"] == events[1]["seq"]


class _Cmd(Command):
    """A command carrier for seeding."""


def test_a_hidden_post_brings_no_linked_records_to_the_feed(parity_harness: Harness) -> None:
    """ADR-0016 (P2-READY S7): as the record filter, its id answers like one that never was."""
    h = parity_harness
    h.create_record("P123-REC-0001", "Spool")
    who: dict[str, Any] = {"actor": "user:seed", "source": "test", "scope": SCOPE}
    with confidentiality.system_view():
        with h.backend(False) as uow:
            secret = create_item(
                uow,
                _Cmd(**{**who, "actor": "user:clerk"}),  # its own card, apart from the spool's
                subject="SECRET",
                direction="in",
                medium="letter",
                received_via="manual",
                confidentiality="restricted",
                received_on=date.today().isoformat(),
                received=True,
            )
        with h.backend(False) as uow:
            body = f"see #P123-REC-0001 and #{secret.key}"
            made = handle_post(uow, PostToFeed(**who, body=body))
        suggested = [e.stream_id for e in made.events if e.event_type == "Link.Suggested"]
        assert len(suggested) == 2
        with h.backend(False) as uow:
            for link_id in suggested:  # only accepted links make a record a neighbour
                handle_accept_link(uow, AcceptLink(**who, link_id=link_id))

    def ask(record_id: str) -> tuple[int, bytes]:
        params = {"scope": SCOPE, "record_id": record_id, "include_linked": True}
        answer = h.client.get("/feed", params=params)
        return answer.status_code, answer.content

    unknown = ask("01NOSUCHRECORD0000000000000")
    assert unknown[0] == 200
    assert ask(made.stream_id) == unknown
    assert ask(secret.stream_id) == unknown


def test_key_detection_says_nothing_of_the_links_of_a_hidden_post(parity_harness: Harness) -> None:
    """F2 over HTTP: ``linked_to`` of a hidden record or post answers like an unknown id."""
    h = parity_harness
    open_id = h.create_record("P123-REC-0001", "Spool").stream_id
    who: dict[str, Any] = {"actor": "user:seed", "source": "test", "scope": SCOPE}
    with confidentiality.system_view():
        with h.backend(False) as uow:
            secret = create_item(
                uow,
                _Cmd(**who),
                subject="SECRET",
                direction="in",
                medium="letter",
                received_via="manual",
                confidentiality="restricted",
                received_on=date.today().isoformat(),
                received=True,
            )
        with h.backend(False) as uow:
            body = f"see #P123-REC-0001 and #{secret.key}"
            made = handle_post(uow, PostToFeed(**who, body=body))
        with h.backend(False) as uow:
            cmd = AddLink(**who, from_id=open_id, to_id=secret.stream_id, relation="references")
            handle_add_link(uow, cmd)

    def ask(linked_to: str) -> tuple[int, bytes]:
        body = {"scope": SCOPE, "text": "P123-REC-0001", "linked_to": linked_to}
        answer = h.client.post("/keys/detect", json=body)
        return answer.status_code, answer.content

    unknown = ask("01NOSUCHRECORD0000000000000")
    assert unknown[0] == 200
    assert unknown[1] and b'"link_status":null' in unknown[1]
    assert ask(made.stream_id) == unknown
    assert ask(secret.stream_id) == unknown
