"""The web's record-step route (P2-RT1 T1b): ``POST /web/p/{project}/travelers/{key}/steps/
{step_key}/record``.

The world is the S4 walk world (``tl_mod_assign.walk_world.WalkWorld``), copied from the route
tests of T0a rather than imported from them. A reader is signed in with the sign-in form's
session token (``sessions.sign_in``) and sends it as the ``tl_session`` cookie; the CSRF token is
the ``csrf-token`` meta of a page that same cookie fetched. SQLite only.
"""

from __future__ import annotations

import io
import json
import os
import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.routes.route import site_instant
from tl_core import sitetime
from tl_core.auth import accounts, sessions
from tl_core.files.uploads import PendingUploads
from tl_core.services.settings import ChangeSetting, handle_change_setting
from tl_mod_assign.testing import PASSWORD, provider, write_package
from tl_mod_assign.walk_world import (
    MISSING_KEY,
    SECRET_WORD,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_route import errors
from tl_mod_route.errors import (
    MSG_ASSIGNMENT_MISMATCH,
    MSG_EVIDENCE,
    MSG_INSPECTION_STEP,
    MSG_NOT_READY,
    MSG_TOO_LATE,
)
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import World as FormsWorld
from tl_testkit.forms.forms_world import two_fields
from tl_web import csrf
from tl_web.pages import steps

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
PROJECT = "P123"
PAGE = f"/web/p/{PROJECT}/models"
STEP_PATH = "/web/p/{project}/travelers/{key}/steps/{step_key}/record"
CREATED = "Step recorded"
BAD_QUANTITY = "the quantity must be a number such as 12.5"
CSRF_REFUSED = "csrf_refused"
META = re.compile(r'<meta name="csrf-token" content="([^"]+)"')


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
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


class Site:
    """The app over the walk ledger, with one signed-in session (and the agent token) per reader."""

    def __init__(self, w: WalkWorld, harness: Harness, tokens: dict[str, str]) -> None:
        self.w = w
        self.harness = harness
        self.tokens = tokens
        self.client = TestClient(harness.app, base_url=OWN, follow_redirects=False)

    def csrf_of(self, token: str) -> str:
        """The CSRF token of the session ``token``: the meta of a page it fetches."""
        page = self.client.get(PAGE, headers={"Cookie": f"tl_session={token}"})
        found = META.search(page.text)
        assert found is not None, page.status_code
        return found.group(1)

    def post(
        self,
        who: str,
        key: str,
        step: str,
        *,
        fields: dict[str, str] | None = None,
        token: str | None = None,
    ) -> Any:
        """A record-step post as ``who`` (a reader name) for traveler ``key``."""
        session = self.tokens[who] if token is None else token
        body = {"csrf": self.csrf_of(session), **self.seen(key, step), **(fields or {})}
        return self.client.post(
            STEP_PATH.format(project=PROJECT, key=key, step_key=step),
            data=body,
            headers={"Origin": OWN, "Cookie": f"tl_session={session}"},
        )

    def seen(self, key: str, step: str) -> dict[str, str]:
        """The two hidden values the traveler page renders for the step."""
        rows = self.w.rows(
            "SELECT t.route_hash AS h, s.attempt AS a FROM cur_route_traveler t "
            "JOIN cur_core_record r ON r.id = t.id LEFT JOIN cur_route_traveler_step s "
            "ON s.traveler_id = t.id AND s.step_key = :s WHERE r.key = :k ORDER BY s.attempt DESC",
            k=key,
            s=step,
        )
        found = rows[0] if rows else {"h": "0" * 64, "a": None}
        return {"route_hash": str(found["h"]), "attempt": str(found["a"] or 1)}

    def facts(self) -> list[dict[str, Any]]:
        rows = self.w.rows("SELECT payload FROM events WHERE event_type = :t", t="Step.Recorded")
        return [
            json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
            for r in rows
        ]

    def ledger(self) -> int:
        return int(self.w.scalar("SELECT COUNT(*) FROM events") or 0)


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Site]:
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    with harness.backend(False) as uow:
        bot = accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
        _, agent_token = accounts.issue_agent_token(
            uow,
            account_id=bot.account_id,
            label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        name: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for name in ("rob", "dora", "ada")
    }
    tokens["bot"] = agent_token
    try:
        yield Site(world, harness, tokens)
    finally:
        harness.close()


# --- the person who records is the one who is signed in ----------------------------------------


def test_rob_records_formwork_and_the_ledger_names_rob(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post(
        "rob",
        key,
        "formwork",
        fields={"recorded_by": "user:dora", "confirmed_by": "user:dora", "actor": "user:dora"},
    )
    assert sent.status_code == 200 and CREATED in sent.text
    assert sent.headers.get("HX-Refresh") == "true"
    assert "! " not in sent.text
    facts = site.facts()
    assert len(facts) == 1 and facts[0]["recorded_by"] == "user:rob"
    assert site.ledger() > before


# --- CSRF: a missing, a wrong or a foreign token writes nothing ----------------------------------


def test_a_missing_a_wrong_and_a_foreign_token_are_refused_and_write_nothing(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    path = STEP_PATH.format(project=PROJECT, key=key, step_key="formwork")
    headers = {"Origin": OWN, "Cookie": f"tl_session={site.tokens['rob']}"}
    missing = site.client.post(path, data={}, headers=headers)
    wrong = site.client.post(path, data={"csrf": "nope"}, headers=headers)
    foreign = site.client.post(
        path, data={"csrf": site.csrf_of(site.tokens["ada"])}, headers=headers
    )
    for sent in (missing, wrong, foreign):
        assert sent.status_code == 403 and CSRF_REFUSED in sent.text
    assert site.ledger() == before


# --- refusals reach the page as the status line; a hidden or unknown step is the 404 ------------


def test_a_step_that_is_not_ready_is_refused_and_writes_nothing(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post("rob", key, "pour")
    assert sent.status_code == 409  # the table's answer for a state refusal, as a status line
    assert sent.text.count(f"! {MSG_NOT_READY}") == 1
    assert site.ledger() == before


def test_a_gate_step_is_refused_with_its_text(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post("rob", key, "client-hold")
    assert f"! {MSG_INSPECTION_STEP}" in sent.text
    assert site.ledger() == before


def test_an_unknown_step_or_project_is_the_404_page(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    unknown_step = site.post("rob", key, "no-such-step")
    unknown_project = site.client.post(
        STEP_PATH.format(project="P999", key=key, step_key="formwork"),
        data={"csrf": site.csrf_of(site.tokens["rob"])},
        headers={"Origin": OWN, "Cookie": f"tl_session={site.tokens['rob']}"},
    )
    assert unknown_step.status_code == 404 and unknown_project.status_code == 404
    assert site.ledger() == before


# --- quantity and evidence -----------------------------------------------------------------------


def test_a_quantity_that_is_not_a_number_is_answered_without_the_value(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post("rob", key, "formwork", fields={"quantity": "12,5"})
    assert sent.status_code == 422
    assert f"! {BAD_QUANTITY}" in sent.text
    assert "12,5" not in sent.text
    assert site.ledger() == before


def test_a_pour_with_a_quantity_is_refused_for_evidence_on_the_web(
    site: Site, schema_dir: Path
) -> None:
    w = site.w
    write_package(schema_dir, {"form": "pour-record", "version": 1, "min_photos": 0})
    traveler = w.open_traveler_on_new_item()  # made under the package the pour now needs
    key = w.key(traveler)
    w.verify_gate(traveler)  # the pre-pour hold is verified: pour is ready
    before = site.ledger()
    sent = site.post("rob", key, "pour", fields={"quantity": "12.5"})
    assert f"! {MSG_EVIDENCE}" in sent.text
    assert site.ledger() == before


# --- the assignment checkbox ---------------------------------------------------------------------


def test_an_offered_assignment_is_refused_until_it_is_accepted(site: Site) -> None:
    w = site.w
    key = w.key(w.open_traveler)
    assignment_key = w.key(w.open_assignment)
    before = site.ledger()
    offered = site.post("rob", key, "formwork", fields={"assignment": assignment_key})
    assert f"! {MSG_ASSIGNMENT_MISMATCH}" in offered.text
    assert site.ledger() == before

    w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)
    accepted = site.post("rob", key, "formwork", fields={"assignment": assignment_key})
    assert CREATED in accepted.text
    fact = site.facts()[-1]
    assert fact["assignment_id"] == w.open_assignment


def test_a_person_who_is_not_the_assignee_cannot_tick_someone_elses_assignment(site: Site) -> None:
    w = site.w
    key = w.key(w.open_traveler)
    assignment_key = w.key(w.open_assignment)
    w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)
    before = site.ledger()
    sent = site.post("dora", key, "formwork", fields={"assignment": assignment_key})
    assert f"! {MSG_ASSIGNMENT_MISMATCH}" in sent.text
    assert site.ledger() == before


# --- the walk (D29): a hidden traveler answers as one that never existed -------------------------


def test_a_hidden_traveler_answers_like_a_missing_one_for_rob(site: Site) -> None:
    w = site.w
    hidden_key = w.key(w.secret_traveler)
    before = site.ledger()
    hidden = answer_of_response(site.post("rob", hidden_key, "formwork"))
    missing = answer_of_response(site.post("rob", MISSING_KEY, "formwork"))
    assert_hidden_equals_missing(hidden, missing, swap={hidden_key: MISSING_KEY})
    assert hidden.status == 404
    for answer in (hidden, missing):
        assert SECRET_WORD not in answer.body and hidden_key not in answer.body
    assert site.ledger() == before


@pytest.mark.parametrize("reader", ["dora", "ada"])
def test_a_reader_of_the_restricted_line_records_on_it(site: Site, reader: str) -> None:
    w = site.w
    key = w.key(w.secret_traveler)
    recorded = len(site.facts())
    sent = site.post(reader, key, "formwork")
    assert sent.status_code == 200 and CREATED in sent.text
    assert len(site.facts()) == recorded + 1


def test_an_agent_token_behind_the_cookie_is_the_existing_401(site: Site) -> None:
    w = site.w
    key = w.key(w.open_traveler)
    before = site.ledger()
    token = site.tokens["bot"]
    path = STEP_PATH.format(project=PROJECT, key=key, step_key="formwork")
    sent = site.client.post(
        path,
        data={"csrf": csrf.csrf_token(token, csrf.load_secret(os.environ))},
        headers={"Origin": OWN, "Cookie": f"tl_session={token}"},
    )
    assert sent.status_code == 401
    assert site.ledger() == before


# --- "Done on": the site's wall clock, and the 168 hour window with a photo (P2-RT2A S9) --------

ZONE = "Asia/Tokyo"  # nine hours east of UTC, all year
NOT_A_TIME = "that is not a date and time"
DONE_ON = 'name="done_on"'


def set_site_zone(site: Site) -> None:
    """Put the site of the walk in ``ZONE``."""
    change = partial(handle_change_setting, check_writer=False)
    with open_uow(site.w.db) as uow:
        change(
            uow,
            ChangeSetting(
                actor="user:ada", source="test", scope="company",
                key=sitetime.KEY_TIME_ZONE, layer="company", value=ZONE, reason="test",
                accept_risk=True,
            ),
        )  # fmt: skip


class Pour:
    """A traveler whose ``pour`` (a form and one photo) is ready, on a site in ``ZONE``."""

    def __init__(self, site: Site, schema_dir: Path) -> None:
        w = site.w
        self.site = site
        write_package(schema_dir, {"form": "pour-record", "version": 1, "min_photos": 1})
        self.traveler = w.open_traveler_on_new_item()
        w.verify_gate(self.traveler)
        self.key = w.key(self.traveler)
        forms = FormsWorld(w.db)
        template = forms.call(
            "ada", "DraftFormTemplate", title="Pour record", fields=two_fields(),
            form_code="pour-record",
        ).stream_id  # fmt: skip
        forms.call("ada", "PublishFormTemplate", template_id=template)
        self.submission = w.key(forms.submit("uma", str(template)).stream_id)
        set_site_zone(site)

    def upload(self, n: int, actor: str = "user:rob") -> str:
        body = (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01%08d" % n).ljust(120, b"x")
        with open_uow(self.site.w.db) as uow:
            return (
                PendingUploads(self.site.harness.app.state.ctx.objects)
                .receive(uow, actor=actor, project=PROJECT, source=io.BytesIO(body))
                .upload_id
            )

    def post(self, done_on: str, uploads: list[str]) -> Any:
        session = self.site.tokens["rob"]
        return self.site.client.post(
            STEP_PATH.format(project=PROJECT, key=self.key, step_key="pour"),
            data={
                "csrf": self.site.csrf_of(session),
                **self.site.seen(self.key, "pour"),
                "quantity": "12.5",
                "submission": self.submission,
                "upload_ids": uploads,
                "done_on": done_on,
            },
            headers={"Origin": OWN, "Cookie": f"tl_session={session}"},
        )

    def held(self) -> set[str]:
        return {r["id"] for r in self.site.w.rows("SELECT id FROM pending_upload")}


@pytest.fixture
def pour(site: Site, schema_dir: Path) -> Pour:
    return Pour(site, schema_dir)


def wall(age: timedelta) -> tuple[str, datetime]:
    """``age`` ago as the site's ``datetime-local`` value, and the instant it names."""
    instant = (datetime.now(UTC) - age).replace(second=0, microsecond=0)
    return instant.astimezone(ZoneInfo(ZONE)).strftime("%Y-%m-%dT%H:%M"), instant


def test_done_on_is_only_on_a_step_that_takes_photos(pour: Pour) -> None:
    session = pour.site.tokens["rob"]
    page = pour.site.client.get(
        f"/web/p/{PROJECT}/travelers/{pour.key}", headers={"Cookie": f"tl_session={session}"}
    ).text
    # formwork and rebar take no photos and pour does: every record form has the field
    assert f"{pour.key}/steps/formwork/record" in page
    forms = page.count('/record" hx-post')
    assert page.count('name="quantity"') == 1 and forms > 1
    assert page.count(DONE_ON) == forms and "Done on (leave empty for now)" in page
    for step in ("formwork", "pour"):
        form = page.split(f'/steps/{step}/record" hx-post', 1)[1].split("</form>", 1)[0]
        assert DONE_ON in form, step


def test_done_on_is_the_sites_wall_clock_and_reaches_back_100_hours_with_a_photo(
    pour: Pour,
) -> None:
    value, instant = wall(timedelta(hours=100))
    sent = pour.post(value, [pour.upload(1)])
    assert sent.status_code == 200 and CREATED in sent.text, sent.text
    done_at = pour.site.facts()[-1]["done_at"]
    assert datetime.fromisoformat(done_at.replace("Z", "+00:00")) == instant
    assert pour.held() == set()


@pytest.mark.parametrize(
    ("typed", "instant"),
    [
        ("2026-03-08T02:30", "2026-03-08T07:30:00+00:00"),  # skipped by the clock: 03:30 there
        ("2026-11-01T01:30", "2026-11-01T05:30:00+00:00"),  # shown twice: the first of the two
    ],
)
def test_a_time_the_clock_skips_or_repeats_has_one_instant(
    site: Site, monkeypatch: pytest.MonkeyPatch, typed: str, instant: str
) -> None:
    monkeypatch.setattr(sitetime, "zone_of", lambda conn, scope: ZoneInfo("America/Toronto"))
    found = site_instant(site.harness.app.state.ctx, PROJECT, typed)
    assert found == datetime.fromisoformat(instant)


def test_a_plain_step_recorded_with_done_on_yesterday_is_dated_yesterday(site: Site) -> None:
    set_site_zone(site)
    value, instant = wall(timedelta(hours=24))
    key = site.w.key(site.w.open_traveler)
    sent = site.post("rob", key, "formwork", fields={"done_on": value})
    assert sent.status_code == 200 and CREATED in sent.text, sent.text
    done_at = site.facts()[-1]["done_at"]
    assert datetime.fromisoformat(done_at.replace("Z", "+00:00")) == instant


def test_a_plain_step_done_on_older_than_the_late_window_is_refused_and_writes_nothing(
    site: Site,
) -> None:
    set_site_zone(site)
    value, _ = wall(timedelta(hours=100))  # a step with no photo has the 72 hour window
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post("rob", key, "formwork", fields={"done_on": value})
    assert sent.status_code == 422 and f"! {MSG_TOO_LATE}" in sent.text
    assert site.ledger() == before


def test_an_empty_done_on_is_now(pour: Pour) -> None:
    before = datetime.now(UTC) - timedelta(seconds=5)
    sent = pour.post("", [pour.upload(2)])
    assert CREATED in sent.text, sent.text
    done_at = pour.site.facts()[-1]["done_at"]
    assert datetime.fromisoformat(done_at.replace("Z", "+00:00")) >= before


@pytest.mark.parametrize(
    "value",
    [
        "yesterday",
        "2026-12-01",
        "2026-13-01T10:00",
        "2026-12-01T10:00Z",
        "0001-01-01T00:00",
    ],
)
def test_a_done_on_that_is_no_date_and_time_is_answered_without_the_value(
    pour: Pour, value: str
) -> None:
    upload_id = pour.upload(3)
    before = pour.site.ledger()
    sent = pour.post(value, [upload_id])
    assert sent.status_code == 422 and f"! {NOT_A_TIME}" in sent.text
    assert value not in sent.text
    assert pour.site.ledger() == before and pour.held() == {upload_id}


def test_a_refused_record_leaves_the_upload_held(pour: Pour) -> None:
    upload_id = pour.upload(4)
    before = pour.site.ledger()
    sent = pour.post(wall(timedelta(hours=200))[0], [upload_id])
    assert sent.status_code == 422 and f"! {MSG_TOO_LATE}" in sent.text
    assert pour.site.ledger() == before and pour.held() == {upload_id}
    assert pour.site.w.rows("SELECT * FROM cur_files") == []


def test_another_persons_upload_answers_as_before_at_any_age(pour: Pour) -> None:
    old = pour.post(wall(timedelta(hours=100))[0], [pour.upload(5, "user:uma")])
    now_ = pour.post("", [pour.upload(6, "user:uma")])
    assert (old.status_code, old.text) == (now_.status_code, now_.text)
    assert old.headers["X-Refusal-Reason"] == "upload_missing"
    assert pour.site.facts() == []


def test_over_http_no_photo_and_an_unknown_file_answer_alike(pour: Pour) -> None:
    """Sec-6 on the command route: the same status and body, whatever the cited id is."""

    def send(file_ids: list[str]) -> tuple[int, str]:
        got = pour.site.client.post(
            "/commands/RecordStep",
            json={
                "source": "api",
                "scope": f"project:{PROJECT}",
                "traveler_id": pour.traveler,
                "step_key": "rebar",
                "done_at": wall(timedelta(hours=100))[1].isoformat(),
                "evidence": {"file_ids": file_ids},
            },
            headers={"Authorization": f"Bearer {pour.site.tokens['rob']}"},
        )
        return got.status_code, got.text

    none = send([])
    assert none[0] == 422 and MSG_TOO_LATE in none[1]
    assert send(["01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"]) == none


def test_a_form_without_the_attempt_or_the_hash_or_with_another_writes_nothing(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    good = site.seen(key, "formwork")
    before = site.ledger()
    for wrong in (
        {"attempt": ""},
        {"route_hash": ""},
        {"attempt": "2"},
        {"route_hash": "0" * 64},
        {"route_hash": "x"},
    ):
        sent = site.post("rob", key, "formwork", fields={**good, **wrong})
        assert sent.status_code == 409 and f"! {errors.MSG_ROUTE_MOVED}" in sent.text, wrong
    assert site.ledger() == before


def test_the_page_renders_what_its_form_posts_back(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    page = site.client.get(
        f"/web/p/{PROJECT}/travelers/{key}",
        headers={"Cookie": f"tl_session={site.tokens['rob']}"},
    ).text
    form = page.split('/steps/formwork/record" hx-post', 1)[1].split("</form>", 1)[0]
    for name, value in site.seen(key, "formwork").items():
        assert f'name="{name}" value="{value}"' in form, name


def test_the_route_text_is_the_handlers() -> None:
    assert steps.MSG_ROUTE_MOVED == errors.MSG_ROUTE_MOVED
