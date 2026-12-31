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
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.constraints.commands import RaiseConstraint
from tl_core.constraints.handlers import handle_raise_constraint
from tl_mod_assign.errors import (
    MSG_LINES_NOT_RECORDED,
    MSG_NOT_ASSIGNEE,
    MSG_NOT_DECIDER,
    MSG_NOT_OFFERER,
    MSG_NOT_PAST,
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
from tl_testkit.quality.punch_world import SCOPE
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


# --- decline, counter and answer a counter (P2-RT2A T3a) ------------------------------------

BAD = "! fill in every marked field"
LOOK = "! look at the page again, then answer"
MOVED = "! the work has moved on: look at the page again"
PROPOSAL = {"window_start": "2026-12-07", "window_end": "2026-12-08", "shift": "night"}


def answered(world: WalkWorld) -> list[dict[str, Any]]:
    """The ``Assignment.CounterAnswered`` payloads, in order."""
    rows = world.rows(
        "SELECT payload FROM events WHERE event_type = 'Assignment.CounterAnswered' ORDER BY seq"
    )
    return [
        json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"] for r in rows
    ]


def counter_open(world: WalkWorld, **more: str) -> None:
    fields = {**PROPOSAL, "reason": "later", **more}
    world.call("rob", "CounterAssignment", assignment_id=world.open_assignment, **fields)


def test_the_assignee_declines_with_a_reason_and_without_one_nothing_is_written(
    web: Web, world: WalkWorld
) -> None:
    path = assignment_path(world, world.open_assignment, "decline")
    before = count(world, "Assignment.Declined")
    refused = web.post("rob", path, {})
    assert refused.status_code == 422 and BAD in refused.text
    assert count(world, "Assignment.Declined") == before

    sent = web.post("rob", path, {"reason": "too wet"})
    assert sent.status_code == 200 and sent.text.strip().endswith("Declined</div>")
    assert sent.headers["HX-Refresh"] == "true"
    assert count(world, "Assignment.Declined") == before + 1
    assert history(web, world, "uma", world.open_assignment)["Declined reason"] == "too wet"


def test_the_assignee_counters_with_days_shift_and_reason_and_a_bad_date_is_refused(
    web: Web, world: WalkWorld
) -> None:
    path = assignment_path(world, world.open_assignment, "counter")
    before = count(world, "Assignment.Countered")
    bad_day = {**PROPOSAL, "window_start": "not a day", "reason": "later"}
    refused = web.post("rob", path, bad_day)
    assert refused.status_code == 422 and BAD in refused.text
    assert count(world, "Assignment.Countered") == before

    sent = web.post("rob", path, {**PROPOSAL, "reason": "later"})
    assert sent.status_code == 200 and sent.text.strip().endswith("Counter sent</div>")
    assert count(world, "Assignment.Countered") == before + 1
    shown = history(web, world, "uma", world.open_assignment)
    assert shown["Proposed days"] == "2026-12-07 to 2026-12-08"
    assert shown["Proposed shift"] == "night" and shown["Counter reason"] == "later"


def test_an_empty_shift_on_a_counter_is_no_shift(web: Web, world: WalkWorld) -> None:
    fresh = world.offer(world.open_traveler_on_new_item(), to="rob")
    path = assignment_path(world, fresh, "counter")
    fields = {**PROPOSAL, "shift": "", "reason": "later"}
    assert web.post("rob", path, fields).status_code == 200
    shown = history(web, world, "uma", fresh)
    assert shown["Proposed days"] == "2026-12-07 to 2026-12-08"
    assert "Proposed shift" not in shown


def test_the_answer_form_shows_the_proposed_days_and_shift_and_carries_the_days(
    web: Web, world: WalkWorld
) -> None:
    counter_open(world, shift="night")
    page = web.get("uma", f"/web/p/{PROJECT}/assignments/{world.key(world.open_assignment)}").text
    assert "Proposed: 2026-12-07 to 2026-12-08, shift night. later" in page
    assert '<input type="hidden" name="window_start" value="2026-12-07">' in page
    assert '<input type="hidden" name="window_end" value="2026-12-08">' in page
    assert 'name="accept" value="yes"' in page and 'name="accept" value="no"' in page
    assert "Accept the change" in page and "Keep the offer" in page


def test_answer_yes_accepts_the_new_window_and_answer_no_restores_offered(
    web: Web, world: WalkWorld
) -> None:
    counter_open(world)
    path = assignment_path(world, world.open_assignment, "answer")
    yes = {"accept": "yes", "window_start": "2026-12-07", "window_end": "2026-12-08"}
    sent = web.post("uma", path, yes)
    assert sent.status_code == 200 and sent.text.strip().endswith("Counter accepted</div>")
    assert answered(world)[-1]["accept"] is True
    assert answered(world)[-1]["window_start"] == "2026-12-07"

    other = world.offer(world.open_traveler_on_new_item(), to="rob")
    world.call("rob", "CounterAssignment", assignment_id=other, **PROPOSAL, reason="later")
    no = {"accept": "no", "window_start": "2026-12-07", "window_end": "2026-12-08"}
    sent = web.post("uma", assignment_path(world, other, "answer"), no)
    assert sent.text.strip().endswith("Counter rejected</div>")
    assert answered(world)[-1]["accept"] is False
    back = web.get("rob", f"/web/p/{PROJECT}/assignments/{world.key(other)}").text
    assert ", Offered</p>" in back and 'name="accept" value="yes"' not in back


def test_a_stale_proposal_is_refused_and_a_missing_or_odd_answer_is_look_again(
    web: Web, world: WalkWorld
) -> None:
    counter_open(world)
    path = assignment_path(world, world.open_assignment, "answer")
    before = count(world, "Assignment.CounterAnswered")
    stale = {"accept": "yes", "window_start": "2026-12-09", "window_end": "2026-12-10"}
    sent = web.post("uma", path, stale)
    assert f"! {MSG_STATE}" in sent.text
    assert count(world, "Assignment.CounterAnswered") == before

    for fields in (
        {"accept": "yes", "window_start": "", "window_end": ""},
        {"accept": "yes", "window_start": "2026-12-07"},
        {"window_start": "2026-12-07", "window_end": "2026-12-08"},
        {"accept": "maybe", "window_start": "2026-12-07", "window_end": "2026-12-08"},
        {"accept": "true", "window_start": "2026-12-07", "window_end": "2026-12-08"},
    ):
        sent = web.post("uma", path, fields)
        assert sent.status_code == 422 and LOOK in sent.text, fields
        assert count(world, "Assignment.CounterAnswered") == before


def test_the_new_acts_are_refused_to_others_the_agent_and_without_csrf_and_hidden_is_missing(
    web: Web, world: WalkWorld
) -> None:
    open_key = world.key(world.open_assignment)
    secret_key = world.key(world.secret_assignment)
    answer = {"accept": "yes", "window_start": "2026-12-07", "window_end": "2026-12-08"}
    for verb, fields, event in (
        ("decline", {"reason": "no"}, "Assignment.Declined"),
        ("counter", {**PROPOSAL, "reason": "no"}, "Assignment.Countered"),
    ):
        before = count(world, event)
        path = f"/web/p/{PROJECT}/assignments/{open_key}/{verb}"
        sent = web.post("dora", path, fields)  # a third user, on work offered to rob
        assert f"! {MSG_NOT_ASSIGNEE}" in sent.text, (verb, sent.text)
        assert count(world, event) == before

    counter_open(world)  # now countered: the offerer's answer, refused to the assignee
    answered_before = count(world, "Assignment.CounterAnswered")
    sent = web.post("rob", f"/web/p/{PROJECT}/assignments/{open_key}/answer", answer)
    assert f"! {MSG_NOT_DECIDER}" in sent.text
    assert count(world, "Assignment.CounterAnswered") == answered_before

    for verb, fields in (
        ("decline", {"reason": "no"}),
        ("counter", {**PROPOSAL, "reason": "no"}),
        ("answer", answer),
    ):
        path = f"/web/p/{PROJECT}/assignments/{open_key}/{verb}"
        assert web.post("bot", path, fields).status_code == 401
        no_token = web.post("rob", path, fields, token=None)
        assert no_token.status_code == 403 and "csrf_refused" in no_token.text

    for verb, fields in (
        ("decline", {"reason": "no"}),
        ("counter", {**PROPOSAL, "reason": "no"}),
        ("answer", answer),
    ):
        hidden = answer_of_response(
            web.post("rob", f"/web/p/{PROJECT}/assignments/{secret_key}/{verb}", fields)
        )
        missing = answer_of_response(
            web.post("rob", f"/web/p/{PROJECT}/assignments/{MISSING_KEY}/{verb}", fields)
        )
        assert_hidden_equals_missing(hidden, missing)
        assert secret_key not in hidden.body


def test_my_work_shows_decline_and_counter_for_offered_work_to_the_assignee_only(
    web: Web, world: WalkWorld
) -> None:
    key = world.key(world.open_assignment)
    mine = web.get("rob", f"/web/p/{PROJECT}/my-work?today=2026-12-02").text
    assert f"/assignments/{key}/accept" in mine
    assert f"/assignments/{key}/decline" in mine
    assert f"/assignments/{key}/counter" in mine
    assert f"/assignments/{key}/answer" not in mine

    theirs = web.get("uma", f"/web/p/{PROJECT}/assignments/{key}").text
    assert "/decline" not in theirs and "/counter" not in theirs and "/accept" not in theirs


# --- on the way, on site and missed (P2-RT2A T3b) --------------------------------------------

GUARD = (
    "cannot on_the_way {key}: no_open_blocking_constraints: "
    "open blocking constraints for phase start: {raised}"
)
VERBS = ("on-the-way", "on-site", "missed")


def missed_fields(reason: str = "nobody came") -> dict[str, str]:
    return {"reason": reason}


def offer_future(world: WalkWorld, traveler: str) -> str:
    """An offer to rob of ``formwork`` with a window that has not ended (the clock is real)."""
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2099-01-02",
        window_end="2099-01-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    return str(made.stream_id)


def raise_start_constraint(world: WalkWorld, assignment: str) -> str:
    """An open blocking constraint of the start phase on ``assignment``, raised by an admin."""
    cmd = RaiseConstraint(
        actor="user:ada",
        source="test",
        scope=SCOPE,
        subject=assignment,
        phase="start",
        severity="blocking",
        category="other",
        owner="user:ada",
    )
    with open_uow(world.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            return str(handle_raise_constraint(uow, cmd).stream_id)


def test_the_assignee_marks_on_the_way_then_on_site_and_the_buttons_follow_the_state(
    web: Web, world: WalkWorld
) -> None:
    key = world.key(world.open_assignment)
    page = f"/web/p/{PROJECT}/assignments/{key}"
    before = count(world, "Assignment.OnTheWay")
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    shown = web.get("rob", page).text
    assert f"/assignments/{key}/on-the-way" in shown and f"/assignments/{key}/on-site" in shown
    assert f"/assignments/{key}/done" in shown and f"/assignments/{key}/missed" not in shown

    sent = web.post("rob", assignment_path(world, world.open_assignment, "on-the-way"), {})
    assert sent.status_code == 200 and sent.text.strip().endswith("On the way</div>")
    assert sent.headers["HX-Refresh"] == "true"
    assert count(world, "Assignment.OnTheWay") == before + 1
    shown = web.get("rob", page).text
    assert f"/assignments/{key}/on-the-way" not in shown and f"/assignments/{key}/on-site" in shown

    sent = web.post("rob", assignment_path(world, world.open_assignment, "on-site"), {})
    assert sent.text.strip().endswith("On site</div>")
    assert count(world, "Assignment.OnSite") == 1
    shown = web.get("rob", page).text
    assert f"/assignments/{key}/on-site" not in shown and f"/assignments/{key}/done" in shown


def test_an_open_start_constraint_refuses_on_the_way_and_writes_nothing(
    web: Web, world: WalkWorld
) -> None:
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    raised = raise_start_constraint(world, world.open_assignment)
    before = count(world, "Assignment.OnTheWay")
    path = assignment_path(world, world.open_assignment, "on-the-way")
    sent = web.post("rob", path, {})
    text = GUARD.format(key=world.key(world.open_assignment), raised=world.key(raised))
    assert f"! {text}" in sent.text, sent.text
    assert count(world, "Assignment.OnTheWay") == before


def test_mark_missed_is_shown_to_the_offerer_after_the_last_day_and_never_to_the_assignee(
    web: Web, world: WalkWorld
) -> None:
    key = world.key(world.open_assignment)
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    assert "/missed" not in web.get("rob", f"/web/p/{PROJECT}/assignments/{key}").text
    offerer = web.get("uma", f"/web/p/{PROJECT}/assignments/{key}").text
    assert f'action="/web/p/{PROJECT}/assignments/{key}/missed"' in offerer
    assert 'name="reason" required maxlength="300"' in offerer and "Mark missed" in offerer

    future = offer_future(world, world.open_traveler_on_new_item())
    world.call("rob", "AcceptAssignment", assignment_id=future)
    later = web.get("uma", f"/web/p/{PROJECT}/assignments/{world.key(future)}").text
    assert "/missed" not in later


def test_missed_with_a_reason_ends_it_and_without_one_nothing_is_written(
    web: Web, world: WalkWorld
) -> None:
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    path = assignment_path(world, world.open_assignment, "missed")
    before = count(world, "Assignment.Missed")
    refused = web.post("uma", path, {"reason": ""})
    assert refused.status_code == 422 and BAD in refused.text
    refused = web.post("uma", path, {})
    assert refused.status_code == 422 and BAD in refused.text
    assert count(world, "Assignment.Missed") == before

    sent = web.post("uma", path, missed_fields())
    assert sent.status_code == 200 and sent.text.strip().endswith("Marked missed</div>")
    assert sent.headers["HX-Refresh"] == "true"
    assert count(world, "Assignment.Missed") == before + 1
    assert history(web, world, "uma", world.open_assignment)["Missed reason"] == "nobody came"


def test_posting_missed_early_answers_the_window_text_and_writes_nothing(
    web: Web, world: WalkWorld
) -> None:
    future = offer_future(world, world.open_traveler_on_new_item())
    world.call("rob", "AcceptAssignment", assignment_id=future)
    before = count(world, "Assignment.Missed")
    sent = web.post("uma", assignment_path(world, future, "missed"), missed_fields())
    assert f"! {MSG_NOT_PAST}" in sent.text and count(world, "Assignment.Missed") == before


def test_on_the_way_on_site_and_missed_are_refused_and_hidden_is_missing(
    web: Web, world: WalkWorld
) -> None:
    open_key = world.key(world.open_assignment)
    secret_key = world.key(world.secret_assignment)
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    before = count(world, "Assignment.OnTheWay")
    # a third user (dora) is not the assignee; the assignee (rob) is not the offerer or a controller
    for verb, who, refusal in (
        ("on-the-way", "dora", MSG_NOT_ASSIGNEE),
        ("on-site", "dora", MSG_NOT_ASSIGNEE),
        ("missed", "rob", MSG_NOT_DECIDER),
    ):
        fields = missed_fields() if verb == "missed" else {}
        path = f"/web/p/{PROJECT}/assignments/{open_key}/{verb}"
        sent = web.post(who, path, fields)
        assert f"! {refusal}" in sent.text, (verb, sent.text)
    assert count(world, "Assignment.OnTheWay") == before
    assert count(world, "Assignment.Missed") == 0

    for verb in VERBS:
        fields = missed_fields() if verb == "missed" else {}
        path = f"/web/p/{PROJECT}/assignments/{open_key}/{verb}"
        assert web.post("bot", path, fields).status_code == 401
        no_token = web.post("rob", path, fields, token=None)
        assert no_token.status_code == 403 and "csrf_refused" in no_token.text

        hidden = answer_of_response(
            web.post("rob", f"/web/p/{PROJECT}/assignments/{secret_key}/{verb}", fields)
        )
        missing = answer_of_response(
            web.post("rob", f"/web/p/{PROJECT}/assignments/{MISSING_KEY}/{verb}", fields)
        )
        assert_hidden_equals_missing(hidden, missing)
        assert secret_key not in hidden.body
    assert count(world, "Assignment.OnTheWay") == before
    assert count(world, "Assignment.Missed") == 0


# --- cancel (P2-RT2A T9) --------------------------------------------------------------------------


def test_the_offerer_cancels_with_a_reason_and_without_one_nothing_is_written(
    web: Web, world: WalkWorld
) -> None:
    key = world.key(world.open_assignment)
    page = f"/web/p/{PROJECT}/assignments/{key}"
    assert f'action="{page}/cancel"' in web.get("uma", page).text
    assert f'action="{page}/cancel"' not in web.get("rob", page).text  # the assignee declines
    before = count(world, "Assignment.Cancelled")
    refused = web.post("uma", f"{page}/cancel", {"state": "Offered", "reason": ""})
    assert refused.status_code == 422 and BAD in refused.text
    refused = web.post("rob", f"{page}/cancel", {"state": "Offered", "reason": "no"})
    assert f"! {MSG_NOT_OFFERER}" in refused.text
    assert count(world, "Assignment.Cancelled") == before

    for state in ({}, {"state": "Accepted"}):  # not what the page showed: look again
        moved = web.post("uma", f"{page}/cancel", {**state, "reason": "rained off"})
        assert moved.status_code == 409 and MOVED in moved.text
    assert count(world, "Assignment.Cancelled") == before

    sent = web.post("uma", f"{page}/cancel", {"state": "Offered", "reason": "rained off"})
    assert sent.status_code == 200 and sent.text.strip().endswith("Cancelled</div>")
    assert count(world, "Assignment.Cancelled") == before + 1
    assert history(web, world, "uma", world.open_assignment)["Cancel reason"] == "rained off"
    assert f'action="{page}/cancel"' not in web.get("uma", page).text


def test_cancel_is_shown_beside_confirm_on_done_work_and_not_on_site(
    web: Web, world: WalkWorld
) -> None:
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "work", "text": "Sweep"}],
    )
    work = str(made.stream_id)
    page = f"/web/p/{PROJECT}/assignments/{world.key(work)}"
    for command in ("AcceptAssignment", "MarkOnSite"):
        world.call("rob", command, assignment_id=work)
    assert f"{page}/cancel" not in web.get("uma", page).text
    world.call("rob", "MarkAssignmentDone", assignment_id=work)
    shown = web.get("uma", page).text
    assert f"{page}/confirm" in shown and f"{page}/cancel" in shown


def test_cancel_is_closed_to_the_agent_without_csrf_and_hidden_is_missing(
    web: Web, world: WalkWorld
) -> None:
    base, why = f"/web/p/{PROJECT}/assignments", {"state": "Offered", "reason": "no"}
    path = f"{base}/{world.key(world.open_assignment)}/cancel"
    assert web.post("bot", path, why).status_code == 401
    assert web.post("uma", path, why, token=None).status_code == 403
    hidden, missing = (
        answer_of_response(web.post("rob", f"{base}/{key}/cancel", why))
        for key in (world.key(world.secret_assignment), MISSING_KEY)
    )
    assert_hidden_equals_missing(hidden, missing)
