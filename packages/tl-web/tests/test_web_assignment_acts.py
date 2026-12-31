"""Accept, mark done and offer on the web (P2-RT1 T2b): the routes of ``pages/assignment_acts``.

The world is ``tl_mod_assign.walk_world.WalkWorld`` (the S4 harness): an open scope item and a
restricted one, a traveler and an assignment on each. The people are ``rob`` (the assignee),
``dora`` (a document controller, who reads the restricted line), ``ada`` (an admin) and ``uma``
(who made the travelers); ``bot`` is the agent, whose token behind the cookie is refused. Every
write goes through the commands; a refusal is the handler's own text as a status line.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import accounts, sessions
from tl_core.auth.errors import ForbiddenError
from tl_mod_assign.errors import (
    MSG_LINES_NOT_RECORDED,
    MSG_NOT_ASSIGNEE,
    MSG_STATE,
    MSG_STEP_ON_ASSIGNMENT,
    MSG_UNKNOWN_ASSIGNEE,
    MSG_WINDOW,
)
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import (
    MISSING_KEY,
    SECRET_WORD,
    Answer,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_testkit.api.harness import Harness
from tl_web import csrf
from tl_web.reads import WebReadClient

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
PROJECT = "P123"
NO_LINE = "! check the dates and pick at least one step"
CSRF_META = re.compile(r'name="csrf-token" content="([^"]+)"')
FROM_PAGE: Any = object()
OPTION = re.compile(r'<option value="(user:[a-z]+)">([^<]*)</option>')
STEP_BOX = re.compile(r'<input type="checkbox" name="step" value="([a-z]+)"')
IDS = {"rob": "user:rob", "dora": "user:dora", "ada": "user:ada", "uma": "user:uma"}


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


class Web:
    """The web over the world: one session cookie (or the agent's token) per reader."""

    def __init__(self, harness: Harness, tokens: dict[str, str]) -> None:
        self.harness = harness
        self.tokens = tokens

    def client(self, who: str) -> TestClient:
        client = TestClient(self.harness.app, base_url=OWN, follow_redirects=False)
        client.headers["Cookie"] = f"tl_session={self.tokens[who]}"
        return client

    def csrf(self, who: str) -> str:
        """The CSRF token of the page (the agent holds no page: its token is computed the same)."""
        if who == "bot":
            return csrf.csrf_token(self.tokens[who], self.harness.app.state.web_secret)
        found = CSRF_META.search(self.client(who).get(f"/web/p/{PROJECT}/models").text)
        assert found is not None
        return found.group(1)

    def get(self, who: str, path: str) -> Any:
        return self.client(who).get(path)

    def post(self, who: str, path: str, data: dict[str, str], *, token: Any = FROM_PAGE) -> Any:
        """A POST as ``who``; the token is the page's unless one is given (``None``: no field)."""
        fields = dict(data)
        if token is FROM_PAGE:
            fields["csrf"] = self.csrf(who)
        elif token is not None:
            fields["csrf"] = token
        return self.client(who).post(path, data=fields, headers={"Origin": OWN})


@pytest.fixture
def web(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Web]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    with harness.backend(False) as uow:
        bot = accounts.create_account(
            uow,
            username="bot",
            display_name="Bot",
            kind="agent",
            roles=["user"],
            password=None,
            by="svc:test",
        )
        _, agent_token = accounts.issue_agent_token(
            uow,
            account_id=bot.account_id,
            label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        name: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for name in ("rob", "dora", "uma", "ada")
    }
    tokens["bot"] = agent_token
    try:
        yield Web(harness, tokens)
    finally:
        harness.close()


def assignment_path(world: WalkWorld, record: str, verb: str) -> str:
    return f"/web/p/{PROJECT}/assignments/{world.key(record)}/{verb}"


def offer_path(world: WalkWorld, traveler: str) -> str:
    return f"/web/p/{PROJECT}/travelers/{world.key(traveler)}/offer"


def count(world: WalkWorld, event: str) -> int:
    return int(world.scalar("SELECT count(*) FROM events WHERE event_type = :e", e=event))


def offered(world: WalkWorld) -> dict[str, dict[str, Any]]:
    """The ``Assignment.Offered`` events by stream id (the assignment), each with its payload."""
    rows = world.rows(
        "SELECT stream_id, payload FROM events WHERE event_type = 'Assignment.Offered'"
    )
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        value = row["payload"]
        out[str(row["stream_id"])] = json.loads(value) if isinstance(value, str) else value
    return out


def offer_fields(traveler_key_step: str, **more: str) -> dict[str, str]:
    base = {
        "assignee": "user:rob",
        "window_start": "2026-12-04",
        "window_end": "2026-12-05",
        "shift": "",
        "place": "",
        "step": traveler_key_step,
    }
    return {**base, **more}


# --- accept and done -----------------------------------------------------------------------


def test_the_assignee_accepts_and_a_second_person_or_a_second_accept_is_refused(
    web: Web, world: WalkWorld
) -> None:
    before = count(world, "Assignment.Accepted")
    path = assignment_path(world, world.open_assignment, "accept")
    sent = web.post("rob", path, {})
    assert sent.status_code == 200 and sent.text.strip().endswith("Accepted</div>")
    assert "! " not in sent.text and sent.headers["HX-Refresh"] == "true"
    assert count(world, "Assignment.Accepted") == before + 1

    second = world.offer(world.open_traveler_on_new_item(), to="rob")
    refused = web.post("dora", assignment_path(world, second, "accept"), {})
    assert f"! {MSG_NOT_ASSIGNEE}" in refused.text

    again = web.post("rob", path, {})
    assert f"! {MSG_STATE}" in again.text
    assert count(world, "Assignment.Accepted") == before + 1


def test_done_needs_both_lines_recorded_then_marks_the_assignment_done(
    web: Web, world: WalkWorld
) -> None:
    web.post("rob", assignment_path(world, world.open_assignment, "accept"), {})
    path = assignment_path(world, world.open_assignment, "done")

    refused = web.post("rob", path, {})
    assert f"! {MSG_LINES_NOT_RECORDED}" in refused.text
    assert count(world, "Assignment.Done") == 0

    world.step("rob", world.open_traveler, "formwork", assignment_id=world.open_assignment)
    world.step("rob", world.open_traveler, "rebar", assignment_id=world.open_assignment)
    done = web.post("rob", path, {})
    assert done.status_code == 200 and done.text.strip().endswith("Marked done</div>")
    assert done.headers["HX-Refresh"] == "true"
    assert count(world, "Assignment.Done") == 1


# --- the offer page ------------------------------------------------------------------------


def test_the_offer_page_lists_the_steps_that_can_be_offered_and_no_actor_id_as_text(
    web: Web, world: WalkWorld
) -> None:
    fresh = world.open_traveler_on_new_item()
    page = web.get("uma", offer_path(world, fresh))
    assert page.status_code == 200
    assert sorted(STEP_BOX.findall(page.text)) == ["embeds", "formwork", "rebar"]
    assert 'name="window_start"' in page.text and 'name="window_end"' in page.text

    names = OPTION.findall(page.text)
    assert names and all(name and not name.startswith("user:") for _, name in names)
    for actor in IDS.values():
        assert page.text.count(actor) == page.text.count(f'value="{actor}"')

    # formwork and rebar are on the open assignment, so only embeds is listed
    open_page = web.get("uma", offer_path(world, world.open_traveler))
    assert STEP_BOX.findall(open_page.text) == ["embeds"]
    assert "user:rob" not in re.sub(r'value="[^"]*"', "", open_page.text)
    refused = web.post("uma", offer_path(world, world.open_traveler), offer_fields("formwork"))
    assert f"! {MSG_STEP_ON_ASSIGNMENT}" in refused.text


# --- offer ---------------------------------------------------------------------------------


def test_uma_offers_embeds_and_the_offer_is_one_event_with_one_line(
    web: Web, world: WalkWorld
) -> None:
    before = count(world, "Assignment.Offered")
    known = set(offered(world))
    sent = web.post("uma", offer_path(world, world.open_traveler), offer_fields("embeds"))
    assert sent.status_code == 200 and sent.text.strip().endswith("Work offered</div>")
    assert "! " not in sent.text
    assert count(world, "Assignment.Offered") == before + 1

    new = set(offered(world)) - known
    assert len(new) == 1
    (assignment,) = new
    event = offered(world)[assignment]
    assert event["lines"] == [
        {"kind": "step", "traveler_id": world.open_traveler, "step_key": "embeds"}
    ]
    assert event["offered_by"] == "user:uma"
    assert sent.headers["HX-Redirect"] == f"/web/p/{PROJECT}/assignments/{world.key(assignment)}"


def test_the_offer_refusals_are_status_lines_and_change_nothing(web: Web, world: WalkWorld) -> None:
    path = offer_path(world, world.open_traveler)
    before = count(world, "Assignment.Offered")
    cases = [
        (offer_fields("formwork"), f"! {MSG_STEP_ON_ASSIGNMENT}"),
        (
            offer_fields("embeds", window_start="2026-12-05", window_end="2026-12-04"),
            f"! {MSG_WINDOW}",
        ),
        (offer_fields("embeds", assignee="user:nobody"), f"! {MSG_UNKNOWN_ASSIGNEE}"),
    ]
    no_step = offer_fields("embeds")
    del no_step["step"]
    cases.append((no_step, NO_LINE))
    for fields, text in cases:
        sent = web.post("uma", path, fields)
        assert text in sent.text, sent.text
        assert count(world, "Assignment.Offered") == before


def test_a_forged_field_changes_nothing_and_a_bad_token_is_refused(
    web: Web, world: WalkWorld
) -> None:
    path = offer_path(world, world.open_traveler)
    before = count(world, "Assignment.Offered")
    known = set(offered(world))
    forged = web.post("uma", path, offer_fields("embeds", offered_by="user:dora"))
    assert "Work offered" in forged.text
    assert count(world, "Assignment.Offered") == before + 1
    new = set(offered(world)) - known
    assert len(new) == 1
    (assignment,) = new
    assert offered(world)[assignment]["offered_by"] == "user:uma"

    for token in (None, "not-the-token"):
        sent = web.post("uma", path, offer_fields("embeds"), token=token)
        assert sent.status_code == 403 and "csrf_refused" in sent.text
    assert count(world, "Assignment.Offered") == before + 1


# --- offer to a crew, and the steps already on open work (P2-RT2A T2) ----------------------


def form_crew(world: WalkWorld, name: str, *members: str) -> str:
    """A crew of ``members``; the first is its foreman."""
    fields = {
        "name": name,
        "members": ",".join(f"user:{m}" for m in members),
        "foreman": f"user:{members[0]}",
    }
    return str(world.run("dora", "FormCrew", fields).stream_id)


def crew_options(page: str) -> list[tuple[str, str]]:
    return re.findall(r'<option value="crew:([^"]*)">([^<]*)</option>', page)


def test_the_form_lists_the_active_crews_by_key_and_name_and_no_record_id(
    web: Web, world: WalkWorld
) -> None:
    live = form_crew(world, "Concrete A", "rob", "dora")
    dead = form_crew(world, "Gone B", "ria")
    world.call("dora", "DisbandCrew", crew=dead)

    page = web.get("uma", offer_path(world, world.open_traveler)).text
    key = world.key(live)
    assert crew_options(page) == [(key, f"{key} Concrete A")]
    assert '<optgroup label="People">' in page and '<optgroup label="Crews">' in page
    assert "Gone B" not in page and world.key(dead) not in page
    assert live not in page and dead not in page


def test_who_may_not_read_crews_still_gets_the_form(
    web: Web, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    crew = form_crew(world, "Concrete A", "rob")

    def refused(*_: object, **__: object) -> None:
        raise ForbiddenError("assign.view")

    monkeypatch.setattr(WebReadClient, "list_register", refused)
    path = offer_path(world, world.open_traveler)
    page = web.get("uma", path)
    assert page.status_code == 200 and crew_options(page.text) == []
    before = world.count("events")
    sent = web.post("uma", path, offer_fields("embeds", assignee=f"crew:{world.key(crew)}"))
    assert f"! {MSG_UNKNOWN_ASSIGNEE}" in sent.text and world.count("events") == before


def test_posting_a_crew_key_makes_a_crew_assignment(web: Web, world: WalkWorld) -> None:
    crew = form_crew(world, "Concrete A", "rob", "dora")
    known = set(offered(world))
    fields = offer_fields("embeds", assignee=f"crew:{world.key(crew)}")
    sent = web.post("uma", offer_path(world, world.open_traveler), fields)
    assert sent.text.strip().endswith("Work offered</div>"), sent.text
    (assignment,) = set(offered(world)) - known
    event = offered(world)[assignment]
    assert (event["assignee_kind"], event["assignee_id"]) == ("crew", crew)
    assert crew not in sent.text and crew not in sent.headers["HX-Redirect"]


def test_an_unknown_a_disbanded_and_an_uncleared_crew_answer_one_text_and_write_nothing(
    web: Web, world: WalkWorld
) -> None:
    uncleared = form_crew(world, "Concrete A", "rob")  # rob may not read the restricted line
    dead = form_crew(world, "Gone B", "ria")
    world.call("dora", "DisbandCrew", crew=dead)
    path = offer_path(world, world.secret_traveler)
    before = world.count("events")
    replies = [
        web.post("dora", path, offer_fields("embeds", assignee=f"crew:{key}"))
        for key in ("P123-CRW-9999", world.key(dead), world.key(uncleared))
    ]
    assert f"! {MSG_UNKNOWN_ASSIGNEE}" in replies[0].text
    assert len({(r.status_code, r.text) for r in replies}) == 1
    assert world.count("events") == before


def test_a_step_on_open_work_is_not_listed_until_the_work_is_declined_or_cancelled(
    web: Web, world: WalkWorld
) -> None:
    path = offer_path(world, world.open_traveler)
    assignment = world.open_assignment  # Offered: formwork and rebar, to rob
    every = ["embeds", "formwork", "rebar"]

    def listed() -> list[str]:
        return sorted(STEP_BOX.findall(web.get("uma", path).text))

    assert listed() == ["embeds"]
    refused = web.post("uma", path, offer_fields("formwork"))  # the page is not trusted
    assert f"! {MSG_STEP_ON_ASSIGNMENT}" in refused.text

    counter = {"window_start": "2026-12-07", "window_end": "2026-12-08", "reason": "later"}
    world.call("rob", "CounterAssignment", assignment_id=assignment, **counter)
    assert listed() == ["embeds"]
    world.call("rob", "DeclineAssignment", assignment_id=assignment, reason="no")
    assert listed() == every

    again = world.offer(world.open_traveler)
    assert listed() == ["embeds"]
    world.call("uma", "CancelAssignment", assignment_id=again, reason="withdrawn")
    assert listed() == every


# --- the walk: a restricted line answers as one that never existed (D29) -------------------


def _reply(web: Web, who: str, method: str, path: str) -> Answer:
    if method == "GET":
        return answer_of_response(web.get(who, path))
    return answer_of_response(web.post(who, path, offer_fields("embeds")))


def test_the_restricted_line_answers_as_a_missing_key_and_the_agent_is_refused(
    web: Web, world: WalkWorld
) -> None:
    secret_key = world.key(world.secret_traveler)
    secret_assignment = world.key(world.secret_assignment)
    routes = [
        ("POST", f"/web/p/{PROJECT}/assignments/{{k}}/accept", "secret_assignment"),
        ("POST", f"/web/p/{PROJECT}/assignments/{{k}}/done", "secret_assignment"),
        ("GET", f"/web/p/{PROJECT}/travelers/{{k}}/offer", "secret_traveler"),
        ("POST", f"/web/p/{PROJECT}/travelers/{{k}}/offer", "secret_traveler"),
    ]
    keys = {"secret_assignment": secret_assignment, "secret_traveler": secret_key}
    for method, template, kind in routes:
        hidden = _reply(web, "rob", method, template.format(k=keys[kind]))
        missing = _reply(web, "rob", method, template.format(k=MISSING_KEY))
        assert_hidden_equals_missing(hidden, missing)
        for text in (SECRET_WORD, secret_key, secret_assignment, world.secret_traveler):
            assert text not in hidden.body

    for who in ("dora", "ada"):
        page = web.get(who, f"/web/p/{PROJECT}/travelers/{secret_key}/offer")
        assert page.status_code == 200 and "embeds" in page.text

    for method, template, kind in routes:
        path = template.format(k=keys[kind])
        sent = _reply(web, "bot", method, path)
        assert sent.status == 401, sent


# --- offer again and the history lines (P2-RT2A S10) ----------------------------------------

LINE = re.compile(r"<dt>([^<]+)</dt><dd>([^<]*)</dd>")
MINUTE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")
NEW_LINES = {
    "Declined reason",
    "Proposed days",
    "Proposed shift",
    "Counter reason",
    "On the way",
    "On site",
    "Missed reason",
    "Replaces",
}


def history(web: Web, world: WalkWorld, who: str, assignment: str) -> dict[str, str]:
    page = web.get(who, f"/web/p/{PROJECT}/assignments/{world.key(assignment)}")
    assert page.status_code == 200
    return dict(LINE.findall(page.text))


def new_offer(world: WalkWorld, known: set[str]) -> str:
    (assignment,) = set(offered(world)) - known
    return assignment


def test_offer_again_replaces_the_declined_work_and_the_old_crew_cannot_confirm_it(
    web: Web, world: WalkWorld
) -> None:
    crew = form_crew(world, "Concrete A", "rob", "dora")
    traveler = world.open_traveler_on_new_item()
    known = set(offered(world))
    web.post(
        "uma",
        offer_path(world, traveler),
        offer_fields("formwork", assignee=f"crew:{world.key(crew)}"),
    )
    old = new_offer(world, known)
    old_page = f"/web/p/{PROJECT}/assignments/{world.key(old)}"
    assert "Offer again" not in web.get("uma", old_page).text
    world.call("rob", "DeclineAssignment", assignment_id=old, reason="no")
    link = f"{offer_path(world, traveler)}?from={world.key(old)}"
    assert f'<a href="{link}">Offer again</a>' in web.get("uma", old_page).text

    form = web.get("uma", link).text
    assert f"Replaces {world.key(old)}" in form
    assert f'<input type="hidden" name="replaces" value="{world.key(old)}">' in form
    assert old not in form and traveler not in form and crew not in form
    assert "Replaces" not in web.get("uma", offer_path(world, traveler)).text

    known = set(offered(world))
    fields = offer_fields("formwork", assignee="user:ria", replaces=world.key(old))
    sent = web.post("uma", offer_path(world, traveler), fields)
    assert sent.text.strip().endswith("Work offered</div>"), sent.text
    new = new_offer(world, known)
    assert offered(world)[new]["reassigned_from"] == old
    assert history(web, world, "uma", new)["Replaces"] == world.key(old)

    world.call("ria", "AcceptAssignment", assignment_id=new)
    world.step("ria", traveler, "formwork", assignment_id=new)
    world.call("ria", "MarkAssignmentDone", assignment_id=new)
    seen = [
        {
            "traveler_id": traveler,
            "step_key": "formwork",
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, "formwork"),
        }
    ]
    with pytest.raises(ForbiddenError):  # dora was of the crew that had it first
        world.call("dora", "ConfirmAssignment", assignment_id=new, seen=seen)


def test_replacing_work_that_still_stands_is_refused_by_the_command(
    web: Web, world: WalkWorld
) -> None:
    before = count(world, "Assignment.Offered")
    fields = offer_fields("embeds", replaces=world.key(world.open_assignment))
    sent = web.post("uma", offer_path(world, world.open_traveler), fields)
    assert f"! {MSG_STATE}" in sent.text and count(world, "Assignment.Offered") == before


def test_a_hidden_source_answers_as_a_missing_one_on_get_and_post(
    web: Web, world: WalkWorld
) -> None:
    world.call("dora", "CancelAssignment", assignment_id=world.secret_assignment, reason="x")
    secret = world.key(world.secret_assignment)
    path = offer_path(world, world.open_traveler)
    before = world.count("events")
    for method in ("GET", "POST"):
        replies = []
        for key in (secret, MISSING_KEY):
            if method == "GET":
                sent = web.get("rob", f"{path}?from={key}")
            else:
                sent = web.post("rob", path, offer_fields("embeds", replaces=key))
            replies.append(answer_of_response(sent))
        assert_hidden_equals_missing(*replies)
        assert replies[0].status == 404 and secret not in replies[0].body
    assert world.count("events") == before
    assert web.get("bot", f"{path}?from={secret}").status_code == 401
    assert web.post("bot", path, offer_fields("embeds", replaces=secret)).status_code == 401


def test_replaces_is_shown_only_to_who_may_read_the_source(web: Web, world: WalkWorld) -> None:
    world.call("dora", "CancelAssignment", assignment_id=world.secret_assignment, reason="x")
    known = set(offered(world))
    fields = offer_fields("embeds", replaces=world.key(world.secret_assignment))
    web.post("dora", offer_path(world, world.open_traveler), fields)
    new = new_offer(world, known)
    assert history(web, world, "dora", new)["Replaces"] == world.key(world.secret_assignment)
    assert "Replaces" not in history(web, world, "rob", new)
    page = web.get("rob", f"/web/p/{PROJECT}/assignments/{world.key(new)}")
    assert world.key(world.secret_assignment) not in page.text


def test_each_new_history_line_shows_only_when_it_is_set(web: Web, world: WalkWorld) -> None:
    def shown(assignment: str) -> dict[str, str]:
        lines = history(web, world, "uma", assignment)
        return {k: v for k, v in lines.items() if k in NEW_LINES}

    known = set(offered(world))
    fields = offer_fields("embeds", window_start="2020-01-06", window_end="2020-01-07")
    web.post("uma", offer_path(world, world.open_traveler), fields)
    worked = new_offer(world, known)
    assert shown(worked) == {}
    world.call(
        "rob",
        "CounterAssignment",
        assignment_id=worked,
        window_start="2020-01-08",
        window_end="2020-01-09",
        shift="<night>",
        reason="<b>later</b>",
    )
    countered = {
        "Proposed days": "2020-01-08 to 2020-01-09",
        "Proposed shift": "&lt;night&gt;",
        "Counter reason": "&lt;b&gt;later&lt;/b&gt;",
    }
    assert shown(worked) == countered
    world.call("uma", "AnswerCounter", assignment_id=worked, accept=False)
    world.call("rob", "AcceptAssignment", assignment_id=worked)
    after_answer = shown(worked)
    world.call("rob", "MarkOnTheWay", assignment_id=worked)
    way = shown(worked)
    assert set(way) == set(after_answer) | {"On the way"} and MINUTE.fullmatch(way["On the way"])
    world.call("rob", "MarkOnSite", assignment_id=worked)
    assert MINUTE.fullmatch(shown(worked)["On site"])
    world.call("uma", "MarkMissed", assignment_id=worked, reason="nobody came")
    assert shown(worked)["Missed reason"] == "nobody came"

    declined = world.open_assignment
    world.call("rob", "DeclineAssignment", assignment_id=declined, reason="too wet")
    assert shown(declined) == {"Declined reason": "too wet"}
