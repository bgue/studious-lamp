"""The confirm page of a done assignment and its POST (P2-RT1 T2c).

The world is the S4 walk world (``tl_mod_assign.walk_world.WalkWorld``): an open traveler and a
restricted one, an assignment of ``formwork`` and ``rebar`` on each, the people ``rob`` (assignee),
``dora`` (both words), ``ada`` (admin), ``uma`` (creates the travelers) and ``bot`` (the agent). The
web app runs over the same ledger; every request is a real HTTP request with the session cookie of
its reader. A refusal of the command is ``! <text>`` in the status line; nothing is caught here.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import create_schema
from tl_adapters.objectstore.fs import FsObjectStore
from tl_api.app import create_app
from tl_api.ratelimit import SourceLimiter
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.auth import accounts
from tl_core.confidentiality import use_viewer, viewer_for
from tl_core.files.service import FileService
from tl_mod_assign.errors import MSG_BOTH_WORDS, MSG_STATE
from tl_mod_assign.errors import MSG_DOER as ASSIGN_DOER
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import (
    SECRET_WORD,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_route.errors import MSG_DOER as ROUTE_DOER
from tl_mod_route.errors import MSG_FACT_CHANGED
from tl_web.pages import assignment_confirm
from tl_web.reads import WebReadClient

PROJECT = "P123"
P = f"/web/p/{PROJECT}"
OWN = "http://127.0.0.1"
SECRET = "web-secret-for-tests-0123456789abcdef-0123456789"  # 47 bytes, as conftest.py
REFUSED_FORM = "look at the page again, then confirm"
#: The command's access check: a person with neither the controller word nor the admin role.
NO_ACCESS_WORD = (
    "control.command.ConfirmAssignment needs the controller access word or the admin role"
)
CONFIRMED = "Confirmed"
NOT_WAITING = "This assignment is not waiting for confirmation."
FACT_LINE = re.compile(r'<input type="hidden" name="([a-z_0-9]+)" value="([^"]*)">')
#: One body row of the confirm table: name, traveler, state, quantity, recorded, done at.
CELL_ROW = re.compile(
    r"<tr><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td></tr>"
)


def expected_csrf(session_token: str, secret: str = SECRET) -> str:
    """The CSRF token of a session, derived as ``tl_web.csrf`` does (as conftest derives it)."""
    import base64
    import hashlib
    import hmac

    message = b"csrf|" + hashlib.sha256(session_token.encode()).hexdigest().encode()
    mac = hmac.new(secret.encode(), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode()


class Who:
    """A client with one cookie: a session token, or the agent token."""

    def __init__(self, app: Any, token: str) -> None:
        self.token = token
        self.client = TestClient(app, base_url=OWN, follow_redirects=False)
        self.client.headers["Cookie"] = f"tl_session={token}"

    def headers(self, **more: str) -> dict[str, str]:
        return {"Origin": OWN, "X-CSRF-Token": expected_csrf(self.token), **more}

    def get(self, url: str) -> Any:
        return self.client.get(url)

    def post(self, url: str, form: dict[str, str]) -> Any:
        return self.client.post(url, data=form, headers=self.headers())


class Site:
    """The walk world with a web app over its ledger, and a sign-in for each person."""

    def __init__(self, world: WalkWorld, root: Path) -> None:
        self.w = world
        self.backend = open_backend(world.db)
        store = FsObjectStore(root / "docs", secret=b"s")
        service = FileService(store, secret=b"s", scan_inline=True)
        self.settings = ApiSettings(db_path=world.db, tokens_path=root / "tokens.json")
        self.app = create_app(
            self.backend,
            settings=self.settings,
            tokens=TokenStore(self.settings.tokens_path),
            files_service=service,
            object_store=store,
            source_limiter=SourceLimiter(10_000),
        )
        with self.backend(False) as uow:
            bot = accounts.create_account(
                uow, username="bot", display_name="Bot", kind="agent", roles=["user"],
                password=None, by="svc:test",
            )  # fmt: skip
            _, self.agent_token = accounts.issue_agent_token(
                uow, account_id=bot.account_id, label="walk", expires_at=_later(), by="svc:test"
            )

    def who(self, name: str) -> Who:
        if name == "bot":
            return Who(self.app, self.agent_token)
        response = TestClient(self.app, base_url=OWN, follow_redirects=False).post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        token = response.headers.get("set-cookie", "").split(";")[0].partition("=")[2]
        assert response.status_code == 303 and token, f"sign-in of {name}"
        return Who(self.app, token)

    def read(self, name: str, key: str) -> Any:
        """The assignment as ``name`` reads it (the view, not the page)."""
        principal = self.app.state.ctx.resolver.resolve(self.who(name).token)
        assert principal is not None
        with use_viewer(viewer_for(principal)):
            return WebReadClient(self.app.state.ctx, principal).get_assignment(PROJECT, key)

    def lines(self, key: str) -> list[tuple[int, str, str]]:
        """``(line_no, traveler_key, step_key)`` of the step lines, as dora reads them."""
        return [
            (line.line_no, line.traveler_key, line.step_key)
            for line in self.read("dora", key).lines
            if line.kind == "step"
        ]

    def form_for(self, key: str, attempt: int = 1) -> dict[str, str]:
        """The values the page would post, from the ledger's own ids (no page read)."""
        form: dict[str, str] = {}
        for no, traveler_key, step_key in self.lines(key):
            traveler = str(
                self.w.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=traveler_key)
            )
            form[f"attempt_{no}"] = str(attempt)
            form[f"seen_{no}"] = ",".join(self.w.fact_ids(traveler, step_key, attempt))
        return form

    def ledger(self) -> int:
        return int(self.w.scalar("SELECT count(*) FROM events"))


def _later() -> datetime:
    return datetime.now(UTC) + timedelta(days=1)


def hidden(text: str) -> dict[str, str]:
    return dict(FACT_LINE.findall(text))


def rows(text: str) -> list[tuple[str, ...]]:
    return CELL_ROW.findall(text)


def refused(text: str, message: str) -> bool:
    """The status line of a refusal is ``! <message>`` (htmx puts it in ``#log-status``)."""
    return f"! {message}" in text


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[WalkWorld]:
    with provider(tmp_path):
        db = tmp_path / "tl.db"
        create_schema(db)
        built = WalkWorld(db)
        built.people()
        built.editions()
        built.build()
        built.classify(monkeypatch)
        yield built


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path) -> Site:
    return Site(world, tmp_path)


def done_open(w: WalkWorld) -> None:
    """``rob`` accepts the open assignment, records its two steps and says it is done."""
    w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)
    for key in ("formwork", "rebar"):
        w.step("rob", w.open_traveler, key, assignment_id=w.open_assignment)
    w.call("rob", "MarkAssignmentDone", assignment_id=w.open_assignment)


def pour_done(w: WalkWorld) -> tuple[str, str]:
    """A done assignment of ``pour`` (quantity 12) on a traveler whose gate is verified: ``rob``
    accepts it and records the pour. ``formwork`` and ``rebar`` take no quantity, so no later fact
    of theirs can disagree with what was seen; ``pour`` can (the stale view of case 4)."""
    item = w.scope_item()
    w.set_class(item, "internal")
    traveler = w.traveler("uma", item)
    w.verify_gate(traveler)
    lines = [{"kind": "step", "traveler_id": traveler, "step_key": "pour"}]
    made = w.call(
        "uma", "OfferAssignment", assignee_id="user:rob", window_start="2026-12-02",
        window_end="2026-12-03", lines=lines,
    )  # fmt: skip
    assignment = str(made.stream_id)
    w.call("rob", "AcceptAssignment", assignment_id=assignment)
    w.step("rob", traveler, "pour", quantity="12", assignment_id=assignment)
    w.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    return traveler, assignment


# --- 1. the controller sees the lines and confirms them -----------------------------------------


def test_the_controller_sees_each_step_line_and_confirms_what_was_seen(site: Site) -> None:
    w = site.w
    done_open(w)
    key = w.key(w.open_assignment)
    dora = site.who("dora")
    page = dora.get(f"{P}/assignments/{key}/confirm")
    assert page.status_code == 200
    assert page.text.count("done by 1") == 2
    table = rows(page.text)
    by_name = {r[0]: r for r in table}
    lines = [line for line in site.read("dora", key).lines if line.kind == "step"]
    assert len(table) == 2
    # the step names are the read's step names (the rebar step is named "reinforcement")
    assert set(by_name) == {line.step_name for line in lines}
    assert {n.lower() for n in by_name} == {"formwork", "reinforcement"}
    for line in lines:
        name, traveler, state, qty, recorded, done_at = by_name[line.step_name]
        assert traveler == line.traveler_key  # the traveler key, as the read gives it
        assert state == line.step_state  # the step state, as the read gives it
        assert qty == ""  # formwork and rebar carry no quantity
        assert recorded == "done by 1"
        assert done_at  # the done_at cell is filled
    assert "None" not in page.text
    fields = hidden(page.text)
    numbers = sorted(int(n) for n in re.findall(r'name="seen_(\d+)"', page.text))
    assert len(numbers) == 2
    seen = {fields[f"seen_{n}"] for n in numbers}
    assert seen == {
        ",".join(w.fact_ids(w.open_traveler, "formwork")),
        ",".join(w.fact_ids(w.open_traveler, "rebar")),
    }
    assert {fields[f"attempt_{n}"] for n in numbers} == {"1"}
    posted = {k: v for k, v in fields.items() if k != "csrf"}
    answer = dora.post(f"{P}/assignments/{key}/confirm", posted)
    assert answer.status_code == 200
    assert answer.headers["HX-Redirect"] == f"{P}/assignments/{key}"
    assert CONFIRMED in answer.text
    assert site.read("dora", key).row.state == "Confirmed"
    for step in ("formwork", "rebar"):
        assert w.step_state(w.open_traveler, step).lower() == "confirmed"


# --- 2. an assignment not yet done --------------------------------------------------------------


def test_an_assignment_not_yet_done_shows_no_form_and_a_forced_post_is_refused(
    site: Site,
) -> None:
    w = site.w
    traveler = w.open_traveler_on_new_item()
    offered = w.offer(traveler, to="rob")
    w.step("ria", traveler, "formwork")
    w.step("ria", traveler, "rebar")
    key = w.key(offered)
    page = site.who("dora").get(f"{P}/assignments/{key}/confirm")
    assert page.status_code == 200
    assert NOT_WAITING in page.text
    assert "seen_" not in page.text
    before = site.ledger()
    forced = site.who("dora").post(f"{P}/assignments/{key}/confirm", site.form_for(key))
    assert refused(forced.text, MSG_STATE)
    assert site.ledger() == before


# --- 3. refusals, each with the ledger unchanged ------------------------------------------------


def test_the_doer_and_the_assignee_are_refused(site: Site) -> None:
    w = site.w
    done_open(w)
    key = w.key(w.open_assignment)
    before = site.ledger()
    # ``rob`` has no confirming words: the command's access check refuses him first
    no_words = site.who("rob").post(f"{P}/assignments/{key}/confirm", site.form_for(key))
    assert refused(no_words.text, NO_ACCESS_WORD)
    assert site.ledger() == before
    # with both words he is the doer (and the assignee): the doer rule refuses him first
    w.grant("rob", "assign", "superuser")
    w.grant("rob", "route", "superuser")
    before = site.ledger()
    both = site.who("rob").post(f"{P}/assignments/{key}/confirm", site.form_for(key))
    assert refused(both.text, ASSIGN_DOER)
    assert site.ledger() == before


def test_a_doer_who_holds_both_words_is_refused_as_a_doer(site: Site) -> None:
    w = site.w
    w.grant("uma", "assign", "superuser")
    w.grant("uma", "route", "superuser")
    other = w.open_traveler_on_new_item()
    assigned = w.offer(other, to="ria")
    w.call("ria", "AcceptAssignment", assignment_id=assigned)
    for step in ("formwork", "rebar"):
        w.step("ria", other, step, assignment_id=assigned)
    # uma did one of the steps (a plain fact: only the assignee records under the assignment)
    w.step("uma", other, "formwork")
    w.call("ria", "MarkAssignmentDone", assignment_id=assigned)
    key = w.key(assigned)
    before = site.ledger()
    answer = site.who("uma").post(f"{P}/assignments/{key}/confirm", site.form_for(key))
    # the assign confirm runs the route's confirm checks, so the doer text is the route's
    assert refused(answer.text, ROUTE_DOER)
    assert site.ledger() == before


def test_a_controller_with_only_the_assign_word_is_refused_for_both_words(site: Site) -> None:
    w = site.w
    done_open(w)
    key = w.key(w.open_assignment)
    w.person("cfm", ("user",))
    w.grant("cfm", "assign", "superuser")
    w.grant("cfm", "route", "user")
    before = site.ledger()
    answer = site.who("cfm").post(f"{P}/assignments/{key}/confirm", site.form_for(key))
    assert refused(answer.text, MSG_BOTH_WORDS)
    assert site.ledger() == before


# --- 4. a stale view ----------------------------------------------------------------------------


def test_a_stale_view_is_refused_and_a_fresh_one_confirms(site: Site) -> None:
    w = site.w
    _traveler, assignment = pour_done(w)
    key = w.key(assignment)
    dora = site.who("dora")
    old_page = dora.get(f"{P}/assignments/{key}/confirm").text
    old = hidden(old_page)
    # the recorded quantity of the pour line is on the page; no cell reads None
    pour_rows = [r for r in rows(old_page) if r[3].startswith("12")]
    assert len(pour_rows) == 1
    assert "None" not in old_page
    # A fact that disagrees (another quantity) after the view. An agreeing fact would not make the
    # view stale: ``check_seen`` refuses only a fact that differs from every one that was seen.
    w.step("uma", _traveler, "pour", quantity="7")
    before = site.ledger()
    seen_only = {k: v for k, v in old.items() if k != "csrf"}
    stale = dora.post(f"{P}/assignments/{key}/confirm", seen_only)
    assert refused(stale.text, MSG_FACT_CHANGED)
    assert site.ledger() == before
    fresh_page = dora.get(f"{P}/assignments/{key}/confirm")
    assert "the facts disagree" in fresh_page.text
    fresh = {k: v for k, v in hidden(fresh_page.text).items() if k != "csrf"}
    assert fresh["seen_1"] != old["seen_1"]
    answer = dora.post(f"{P}/assignments/{key}/confirm", fresh)
    assert CONFIRMED in answer.text


def test_a_fact_recorded_while_the_page_is_read_is_shown_and_not_signed(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = site.w
    traveler, assignment = pour_done(w)
    url = f"{P}/assignments/{w.key(assignment)}/confirm"
    fact_ids = assignment_confirm._fact_ids  # pyright: ignore[reportPrivateUsage]
    late = [traveler]

    def between(client: Any, traveler_id: str, step_key: str, attempt: int) -> list[str]:
        ids = fact_ids(client, traveler_id, step_key, attempt)
        if step_key == "pour" and late:
            w.step("uma", late.pop(), "pour", quantity="7")
        return ids

    monkeypatch.setattr(assignment_confirm, "_fact_ids", between)
    dora = site.who("dora")
    text = dora.get(url).text
    assert not late and "the facts disagree" in text
    before = site.ledger()
    form = {k: v for k, v in hidden(text).items() if k != "csrf"}
    assert refused(dora.post(url, form).text, MSG_FACT_CHANGED)
    assert site.ledger() == before


# --- 5. a forged body ---------------------------------------------------------------------------


def test_a_forged_traveler_or_step_is_ignored_and_the_server_reads_its_own(site: Site) -> None:
    w = site.w
    done_open(w)
    key = w.key(w.open_assignment)
    form = site.form_for(key)
    form.update({"traveler_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9", "step_key": "pour"})
    answer = site.who("dora").post(f"{P}/assignments/{key}/confirm", form)
    assert CONFIRMED in answer.text
    assert site.read("dora", key).row.state == "Confirmed"


@pytest.mark.parametrize("mangle", ["missing_seen", "bad_attempt"])
def test_a_missing_or_non_number_field_answers_the_fixed_text(site: Site, mangle: str) -> None:
    w = site.w
    done_open(w)
    key = w.key(w.open_assignment)
    form = site.form_for(key)
    if mangle == "missing_seen":
        del form["seen_1"]
    else:
        form["attempt_x"] = "1"
        del form["attempt_1"]
    before = site.ledger()
    answer = site.who("dora").post(f"{P}/assignments/{key}/confirm", form)
    assert answer.status_code == 422
    assert refused(answer.text, REFUSED_FORM)
    assert "attempt_x" not in answer.text and "seen_1" not in answer.text
    assert site.ledger() == before


def test_no_token_or_a_wrong_one_is_refused_as_csrf(site: Site) -> None:
    w = site.w
    done_open(w)
    key = w.key(w.open_assignment)
    form = site.form_for(key)
    dora = site.who("dora")
    url = f"{P}/assignments/{key}/confirm"
    before = site.ledger()
    no_token = dora.client.post(url, data=form, headers={"Origin": OWN})
    wrong = dora.client.post(url, data=form, headers={"Origin": OWN, "X-CSRF-Token": "nope"})
    for answer in (no_token, wrong):
        assert answer.status_code == 403
        assert "csrf_refused" in answer.text
    assert site.ledger() == before


# --- 6. no record id on the page ----------------------------------------------------------------


def test_the_page_carries_no_record_id_and_no_actor_string(site: Site) -> None:
    w = site.w
    done_open(w)
    key = w.key(w.open_assignment)
    text = site.who("dora").get(f"{P}/assignments/{key}/confirm").text
    assert w.open_assignment not in text
    assert w.open_traveler not in text
    assert w.secret_traveler not in text
    assert "user:" not in text


# --- 7. the walk: the restricted line and the agent ---------------------------------------------


def test_a_restricted_assignment_answers_as_a_missing_one_to_a_plain_reader(site: Site) -> None:
    w = site.w
    hidden_key = w.key(w.secret_assignment)
    missing_key = hidden_key[:-4] + "9999"
    rob = site.who("rob")
    form = site.form_for(hidden_key)  # what a page of the restricted assignment would post
    for method in ("get", "post"):
        answers = []
        for key in (hidden_key, missing_key):
            url = f"{P}/assignments/{key}/confirm"
            if method == "get":
                response = rob.get(url)
            else:
                response = rob.post(url, form)
            answers.append(answer_of_response(response))
            assert SECRET_WORD not in response.text and hidden_key not in response.text
        assert_hidden_equals_missing(answers[0], answers[1], swap={hidden_key: missing_key})


@pytest.mark.parametrize("reader", ["dora", "ada"])
def test_a_controller_and_the_admin_read_the_restricted_confirm_page(
    site: Site, reader: str
) -> None:
    w = site.w
    key = w.key(w.secret_assignment)
    page = site.who(reader).get(f"{P}/assignments/{key}/confirm")
    assert page.status_code == 200
    assert NOT_WAITING in page.text  # the restricted assignment is offered, not done


def test_an_agent_token_behind_the_cookie_is_refused(site: Site) -> None:
    w = site.w
    key = w.key(w.open_assignment)
    answer = site.who("bot").get(f"{P}/assignments/{key}/confirm")
    assert answer.status_code == 401
