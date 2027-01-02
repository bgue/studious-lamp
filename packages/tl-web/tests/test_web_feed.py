"""The feed page ``/web/p/{project}/feed`` (P2-WEB A-S3): read only, and nothing hidden on it."""

from __future__ import annotations

import dataclasses
import re
from typing import Any

import pytest
from tl_core.auth.errors import ForbiddenError
from tl_mod_correspondence.testing import CorrWorld
from tl_web import present
from tl_web.reads import WebReadClient

FEED = "/web/p/P123/feed"
SCRIPT = "<script>alert(1)</script> see http://example.com/x"
OLDER = re.compile(r'href="(/web/p/P123/feed\?[^"]*before=\d+)"')


def post(world: Any, name: str, body: str, **more: Any) -> str:
    done = world.api(name).post(
        "/commands/PostToFeed", json={"scope": "project:P123", "body": body, **more}
    )
    assert done.status_code == 200, done.text
    return str(done.json()["stream_id"])


def react(world: Any, name: str, post_id: str, reaction: str) -> None:
    done = world.api(name).post(
        "/commands/ReactToPost",
        json={"scope": "project:P123", "post_id": post_id, "reaction": reaction},
    )
    assert done.status_code == 200, done.text


def pages(client: Any, url: str = FEED) -> list[str]:
    """The page at ``url`` and every older one."""
    found: list[str] = []
    while url:
        response = client.get(url)
        assert response.status_code == 200, (url, response.status_code)
        found.append(response.text)
        older = OLDER.search(response.text)
        url = older.group(1).replace("&amp;", "&") if older else ""
        assert len(found) < 20
    return found


def articles(htmlkit: Any, html: str) -> list[Any]:
    return htmlkit.parse(html).root.find_all("article")


@pytest.fixture(scope="module")
def posts(world: Any) -> dict[str, str]:
    """Posts on the module's world: a planted one, and hidden ones with reactions."""
    ids = {"planted": post(world, "bob", SCRIPT, importance="high")}
    react(world, "amy", ids["planted"], "ack")
    react(world, "ctl", ids["planted"], "+1")
    hidden = f"RESTSECRET post on #{world.numbers['restricted_rfi']}"
    ids["hidden"] = post(world, "ctl", hidden, importance="high")
    react(world, "boss", ids["hidden"], "resolved")
    mixed = f"MIXEDSECRET #{world.numbers['open']} and #{world.numbers['privileged']}"
    ids["mixed"] = post(world, "ctl", mixed)
    return ids


def test_no_reader_sees_any_marker_of_a_record_they_may_not_read(
    world: Any, walk: Any, k: Any, posts: dict[str, str]
) -> None:
    targets = walk.targets(world)
    for name in k.READERS:
        may = set(k.MAY_READ[name])
        client = world.web(name).client
        if name == "bot":  # the web is for people: the agent gets no page at all
            assert client.get(FEED).status_code == 401
            continue
        text = "".join(pages(client) + pages(client, FEED + "?type=post"))
        for target in targets.values():
            if target.is_file or target.readable_by(may):
                continue
            for marker in target.markers:
                assert marker not in text, (name, target.kind, marker)
        if "restricted" not in may:
            assert "RESTSECRET" not in text and "resolved 1" not in text, name
        else:
            assert "RESTSECRET" in text and "resolved 1" in text, name
        if "privileged" not in may:
            assert "MIXEDSECRET" not in text, name
        # the check is not empty: an open record is there, linked and named
        assert f'href="/web/p/P123/records/{world.ids["open"]}"' in text, name
        assert world.numbers["open"] in text, name


def test_one_article_per_item_the_reader_may_read(
    world: Any, htmlkit: Any, posts: dict[str, str]
) -> None:
    for name in ("bob", "ctl"):
        page = world.reads(name).feed_page("project:P123")
        html = world.web(name).client.get(FEED).text
        assert len(articles(htmlkit, html)) == len(page.items) == 50, name


def test_after_a_closed_card_a_hidden_post_and_card_change_nothing(fresh_world: Any) -> None:
    client = fresh_world.web("bob").client
    post(fresh_world, "bob", "seen")
    before = client.get(FEED).text
    hidden = post(fresh_world, "ctl", f"on #{fresh_world.numbers['restricted_rfi']}")
    react(fresh_world, "boss", hidden, "ack")
    fresh_world.corr.forge_technical(
        "P123-RFI-0099", scope="project:P123", subject="GAPSECRET", state="Draft",
        confidentiality="restricted",
    )  # fmt: skip
    assert client.get(FEED).text == before


def test_a_planted_post_is_text_and_no_link_is_made_of_it(
    world: Any, htmlkit: Any, posts: dict[str, str]
) -> None:
    html = world.web("bob").client.get(FEED + "?type=post").text
    assert SCRIPT not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert 'href="http' not in html
    (planted,) = [a for a in articles(htmlkit, html) if "alert(1)" in a.text()]
    text = planted.text()
    assert "High importance" in text and "+1 1 · ack 1" in text and "Bob" in text
    assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC", text)


def test_no_technical_id_for_a_plain_user(world: Any, htmlkit: Any, posts: dict[str, str]) -> None:
    labels = present.load_labels(
        present.as_client(world.reads("bob")), "project:P123", ("core.Record",)
    )
    shown = [htmlkit.parse(h).visible_text() for h in pages(world.web("bob").client)]
    text = "\n".join(shown)
    assert "created a record" in text and "processed a file" in text
    assert "svc:" not in text and "ctl created" not in text
    # the world's planted post holds none; usernames are not names
    assert present.find_technical(text, labels) == []


def test_type_filters_and_keeps_itself_on_the_older_link(
    world: Any, htmlkit: Any, posts: dict[str, str]
) -> None:
    client = world.web("ctl").client
    cards = pages(client, FEED + "?type=card")
    assert len(cards) > 1 and "type=card" in OLDER.search(cards[0]).group(1)  # type: ignore[union-attr]
    assert not any("OPENTOKEN note" in page for page in cards)
    only_posts = "".join(pages(client, FEED + "?type=post"))
    assert "OPENTOKEN note" in only_posts and "created a record" not in only_posts
    plain = client.get(FEED).text
    assert client.get(FEED + "?type=zzqq").text == plain
    assert client.get(FEED + "?q=zzqq").text == plain


def test_older_pages_do_not_repeat_and_junk_before_is_ignored(
    world: Any, htmlkit: Any, posts: dict[str, str]
) -> None:
    client = world.web("ctl").client
    first, second = pages(client)[:2]
    assert first != second
    seen = [a.text() for a in articles(htmlkit, first)]
    assert [a.text() for a in articles(htmlkit, second)] != seen
    for junk in ("zz", "-1", "1e3", "%205", "9" * 30, "%D9%A1", ""):
        response = client.get(f"{FEED}?before={junk}")
        assert response.status_code == 200 and response.text == first, junk
    assert "Nothing older." in client.get(f"{FEED}?before=1").text


def test_a_record_without_a_label_shows_nothing(
    world: Any, posts: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = WebReadClient.feed_page
    unlabelled = world.ids["open"]

    def without(self: Any, *args: Any, **kwargs: Any) -> Any:
        page = real(self, *args, **kwargs)
        labels = {k: v for k, v in page.labels.items() if k != unlabelled}
        return dataclasses.replace(page, labels=labels)

    client = world.web("bob").client
    assert any(unlabelled in page for page in pages(client))
    monkeypatch.setattr(WebReadClient, "feed_page", without)
    assert not any(unlabelled in page for page in pages(client))


def test_the_first_line_links_today_and_the_page_has_no_form_to_post(
    world: Any, htmlkit: Any
) -> None:
    html = world.web("bob").client.get(FEED).text
    assert (
        html.split("<main>")[1]
        .lstrip()
        .startswith('<p class="tl-home"><a href="/web/p/P123/today">Today</a></p>')
    )
    assert "<textarea" not in html and "tl-card" not in html


def test_a_bad_project_and_a_refusal_are_the_one_404(
    world: Any, k: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = world.web("bob").client
    missing = client.get("/web/nowhere-at-all")
    assert missing.status_code == 404
    bad = client.get("/web/p/bad%20id/feed")
    assert (bad.status_code, bad.text) == (404, missing.text)

    def refuse(self: Any, *args: Any, **kwargs: Any) -> Any:
        raise ForbiddenError("no")

    monkeypatch.setattr(WebReadClient, "feed_page", refuse)
    refused = client.get(FEED)
    assert (refused.status_code, refused.text) == (404, missing.text)


def test_a_card_counts_the_records_each_reader_may_read(
    fresh_world: Any, htmlkit: Any, k: Any
) -> None:
    world = fresh_world
    items = CorrWorld(world.target)
    change = {"changes": {"title": ["before", "after"]}}
    # one burst: the open letter twice and the restricted RFI once
    for kind in ("open", "open", "restricted_rfi"):
        items.forge_item_event(world.ids[kind], "Record.Updated", change)
    for name, line in (("bob", "updated a record"), ("ctl", "updated 2 records")):
        html = "".join(pages(world.web(name).client))
        (card,) = [a.text() for a in articles(htmlkit, html) if "updated" in a.text()]
        assert line in card, (name, card)
        assert (world.numbers["restricted_rfi"] in card) == (name == "ctl")
