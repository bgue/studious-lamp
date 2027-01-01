"""A step recorded on the web with its form submission and a photo (P2-RT2A U5).

The world is the S4 walk world (``tl_mod_assign.walk_world.WalkWorld``), set up as
``test_web_record_step.py`` does; the submissions are made by the forms commands on the same
ledger. The ``pour`` step takes ``pour-record`` version 1 and one photo. SQLite only.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.auth import sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.files.photo_attach import UPLOAD_MISSING
from tl_core.files.uploads import PendingUploads
from tl_mod_assign.testing import PASSWORD, provider, write_package
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_forms import routes as forms_routes
from tl_mod_route.errors import MSG_EVIDENCE
from tl_mod_route.handlers import step as step_handler
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import World as FormsWorld
from tl_testkit.forms.forms_world import two_fields
from tl_web.pages import steps
from tl_web.reads import WebReadClient

OWN = "http://127.0.0.1"
PROJECT = "P123"
FORM = "pour-record"
META = re.compile(r'<meta name="csrf-token" content="([^"]+)"')
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"


def jpeg(n: int) -> bytes:
    return (JPEG + b"%08d" % n).ljust(120, b"x")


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
def world(db: DbTarget, schema_dir: Path, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    write_package(schema_dir, {"form": FORM, "version": 1, "min_photos": 1})
    return w


class Site:
    """The app over the walk ledger, a traveler whose ``pour`` is ready, and the forms."""

    def __init__(self, w: WalkWorld, harness: Harness) -> None:
        self.w = w
        self.harness = harness
        self.client = TestClient(harness.app, base_url=OWN, follow_redirects=False)
        self.tokens: dict[str, str] = {}
        self.forms = FormsWorld(w.db)
        self.traveler = w.open_traveler_on_new_item()
        w.verify_gate(self.traveler)
        self.key = w.key(self.traveler)

    def cookie(self, who: str) -> dict[str, str]:
        if who not in self.tokens:
            signed = sessions.sign_in(self.harness.backend, username=who, password=PASSWORD)
            self.tokens[who] = signed[1]
        return {"Origin": OWN, "Cookie": f"tl_session={self.tokens[who]}"}

    def page(self, who: str) -> str:
        got = self.client.get(f"/web/p/{PROJECT}/travelers/{self.key}", headers=self.cookie(who))
        assert got.status_code == 200
        return got.text

    def template(self, form_code: str = FORM, **more: Any) -> str:
        made = self.forms.call(
            "ada", "DraftFormTemplate", title="Pour record", fields=two_fields(),
            form_code=form_code, **more,
        )  # fmt: skip
        self.forms.call("ada", "PublishFormTemplate", template_id=made.stream_id)
        return str(made.stream_id)

    def submission(self, template: str, who: str = "uma", **more: Any) -> tuple[str, str]:
        """``(record id, key)`` of a new submitted form."""
        made = self.forms.submit(who, template, **more)
        return str(made.stream_id), self.w.key(made.stream_id)

    def upload(self, body: bytes, actor: str = "user:rob") -> str:
        ctx = self.harness.app.state.ctx
        with open_uow(self.w.db) as uow:
            got = PendingUploads(ctx.objects).receive(
                uow, actor=actor, project=PROJECT, source=io.BytesIO(body)
            )
        return got.upload_id

    def post(
        self,
        who: str = "rob",
        *,
        submission: str | None = None,
        uploads: list[str] | None = None,
        step: str = "pour",
        **more: str,
    ) -> Any:
        headers = self.cookie(who)
        page = self.client.get(f"/web/p/{PROJECT}/models", headers=headers)
        found = META.search(page.text)
        assert found is not None
        seen = self.w.rows(
            "SELECT t.route_hash AS h, s.attempt AS a FROM cur_route_traveler t "
            "JOIN cur_core_record r ON r.id = t.id JOIN cur_route_traveler_step s "
            "ON s.traveler_id = t.id AND s.step_key = :s WHERE r.key = :k ORDER BY s.attempt DESC",
            k=self.key,
            s=step,
        )
        data: dict[str, Any] = {"csrf": found.group(1), "quantity": "12.5"}
        if seen:
            data.update(route_hash=str(seen[0]["h"]), attempt=str(seen[0]["a"]))
        data.update(more)
        if submission is not None:
            data["submission"] = submission
        if uploads is not None:
            data["upload_ids"] = uploads
        return self.client.post(
            f"/web/p/{PROJECT}/travelers/{self.key}/steps/{step}/record",
            data=data,
            headers=headers,
        )

    def facts(self) -> list[dict[str, Any]]:
        rows = self.w.rows("SELECT payload FROM events WHERE event_type = :t", t="Step.Recorded")
        return [
            json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
            for r in rows
        ]

    def ledger(self) -> int:
        return int(self.w.scalar("SELECT COUNT(*) FROM events") or 0)

    def files(self) -> list[dict[str, Any]]:
        return self.w.rows("SELECT * FROM cur_files")

    def held(self) -> set[str]:
        return {r["id"] for r in self.w.rows("SELECT id FROM pending_upload")}


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path) -> Iterator[Site]:
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    try:
        yield Site(world, harness)
    finally:
        harness.close()


def options(page: str) -> list[tuple[str, str]]:
    """The ``(value, label)`` of the submission picker, without the blank first entry."""
    found = re.search(r'<select id="s-\d+" name="submission">(.*?)</select>', page, re.DOTALL)
    assert found is not None
    return [
        (v, t) for v, t in re.findall(r'<option value="([^"]*)">([^<]*)</option>', found[1]) if v
    ]


def masked(page: str) -> str:
    page = META.sub("", page)
    return re.sub(r'(name="(?:csrf|idempotency_key)" value=")[^"]*"', r'\1"', page)


def assert_nothing_written(site: Site, sent: Any, ledger: int, held: set[str], text: str) -> None:
    assert sent.status_code == 422, sent.text
    assert f"! {text}" in sent.text
    assert site.ledger() == ledger and site.files() == [] and site.held() == held


# --- the page --------------------------------------------------------------------------------


def test_the_ready_step_has_the_picker_the_photo_field_and_a_key_per_render(site: Site) -> None:
    _, key = site.submission(site.template())
    first, second = site.page("rob"), site.page("rob")
    assert [v for v, _ in options(first)] == [key]
    assert re.fullmatch(rf"{key}, submitted \d{{4}}-\d\d-\d\d", options(first)[0][1])
    assert 'data-photo data-max="10" data-upload-url="/web/uploads/p/P123"' in first
    keys = [re.findall(r'name="idempotency_key" value="([^"]+)"', p) for p in (first, second)]
    assert keys[0] and len(set(keys[0] + keys[1])) == len(keys[0] + keys[1])


def test_the_picker_offers_the_form_version_submitted_and_not_voided_subject_first(
    site: Site,
) -> None:
    template = site.template()
    other = site.template("other-form")
    _, plain = site.submission(template)
    subject = str(
        site.w.scalar("SELECT subject_id FROM cur_route_traveler WHERE id = :i", i=site.traveler)
    )
    _, about = site.submission(template, subject_id=subject)
    _, later = site.submission(template)
    voided, _ = site.submission(template)
    site.forms.call("ada", "VoidFormSubmission", submission_id=voided, reason="wrong")
    site.forms.save("uma", template)  # a draft has no submitted date
    site.submission(other)
    revised = str(site.forms.call("ada", "ReviseFormTemplate", template_id=template).stream_id)
    site.forms.call("ada", "PublishFormTemplate", template_id=revised)
    _, newer = site.submission(revised)  # version 2 of the form: the step takes version 1
    assert newer
    values = [v for v, _ in options(site.page("rob"))]
    assert values[0] == about and sorted(values[1:]) == sorted([plain, later])


def test_the_picker_offers_at_most_fifty(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    from tl_web.pages import travelers

    template = site.template()
    for _ in range(3):
        site.submission(template)
    monkeypatch.setattr(travelers, "MAX_OPTIONS", 2)
    page = site.page("rob")
    assert len(options(page)) == 2


@pytest.mark.parametrize("record_type", ["completions.System", "engineering.Tag"])
def test_on_a_subsystem_or_a_tag_only_the_sheets_about_it_are_listed_and_taken(
    site: Site, monkeypatch: pytest.MonkeyPatch, record_type: str
) -> None:
    """The traveler's subject is told to be of that type: the list and the post then leave out
    every sheet about another record."""
    template = site.template()
    subject = str(
        site.w.scalar("SELECT subject_id FROM cur_route_traveler WHERE id = :i", i=site.traveler)
    )
    _, other = site.submission(template)
    _, about = site.submission(template, subject_id=subject)
    assert {v for v, _ in options(site.page("rob"))} == {about, other}
    read = WebReadClient.get_record_by_id

    def as_type(client: WebReadClient, record_id: str) -> dict[str, Any] | None:
        found = read(client, record_id)
        if found is None or record_id != subject:
            return found
        return {**found, "type": record_type}

    monkeypatch.setattr(WebReadClient, "get_record_by_id", as_type)
    assert [v for v, _ in options(site.page("rob"))] == [about]
    upload_id = site.upload(jpeg(30))
    before, held = site.ledger(), site.held()
    sent = site.post(submission=other, uploads=[upload_id])
    assert_nothing_written(site, sent, before, held, MSG_EVIDENCE)
    assert "Step recorded" in site.post(submission=about, uploads=[upload_id]).text


# --- the record ------------------------------------------------------------------------------


def test_a_pour_with_a_submission_and_a_photo_is_recorded(site: Site) -> None:
    submission_id, key = site.submission(site.template())
    upload_id = site.upload(jpeg(1))
    sent = site.post(submission=key, uploads=[upload_id, upload_id])
    assert sent.status_code == 200 and "Step recorded" in sent.text, sent.text
    assert sent.headers["HX-Refresh"] == "true"
    (file,) = site.files()
    assert file["record_id"] == site.traveler and file["slot"] is None
    assert file["status"] == "available" and file["uploaded_by"] == "user:rob"
    (fact,) = site.facts()
    assert fact["evidence"] == {
        "submission_id": submission_id,
        "file_ids": [file["file_id"]],
        "lot_ids": [],
    }
    assert site.held() == set()


def test_the_web_text_is_the_handlers() -> None:
    assert steps.MSG_EVIDENCE == MSG_EVIDENCE


@pytest.mark.parametrize("case", ["no-submission", "no-photo", "wrong-form", "unknown-key"])
def test_evidence_that_is_missing_or_does_not_fit_writes_nothing(site: Site, case: str) -> None:
    _, key = site.submission(site.template())
    _, wrong = site.submission(site.template("other-form"))
    upload_id = site.upload(jpeg(2))
    before, held = site.ledger(), site.held()
    posted: dict[str, Any] = {"submission": key, "uploads": [upload_id]}
    if case == "no-submission":
        del posted["submission"]
    elif case == "no-photo":
        del posted["uploads"]
    elif case == "wrong-form":
        posted["submission"] = wrong
    else:
        posted["submission"] = "P123-FRM-9999"
    assert_nothing_written(site, site.post(**posted), before, held, MSG_EVIDENCE)


def test_an_unknown_key_runs_nothing(site: Site) -> None:
    """No attach: the answer is the evidence text even beside a lost upload, and the photo's bytes
    are never written to the object store."""
    site.submission(site.template())
    body = jpeg(14)
    upload_id = site.upload(body)
    store = site.harness.app.state.ctx.objects
    stored = set(store.iter_keys())
    before, held = site.ledger(), site.held()
    for uploads in ([upload_id], ["0" * 26]):
        sent = site.post(submission="P123-FRM-9999", uploads=uploads)
        assert_nothing_written(site, sent, before, held, MSG_EVIDENCE)
    assert set(store.iter_keys()) == stored


def test_nothing_posted_is_the_handlers_refusal(site: Site) -> None:
    before = site.ledger()
    assert_nothing_written(site, site.post(), before, set(), MSG_EVIDENCE)


def test_a_refused_step_leaves_no_file_and_the_upload_usable(site: Site) -> None:
    """The handler refuses after the attach (the quantity is missing): the unit rolls back."""
    _, key = site.submission(site.template())
    upload_id = site.upload(jpeg(3))
    before = site.ledger()
    sent = site.post(submission=key, uploads=[upload_id], quantity="")
    assert "! " in sent.text and "Step recorded" not in sent.text
    assert site.ledger() == before and site.files() == [] and site.held() == {upload_id}
    again = site.post(submission=key, uploads=[upload_id])
    assert "Step recorded" in again.text, again.text


@pytest.mark.parametrize("case", ["another-account", "released", "another-project"])
def test_an_upload_that_is_not_available_refuses_the_whole_record(site: Site, case: str) -> None:
    _, key = site.submission(site.template())
    good = site.upload(jpeg(4))
    bad = site.upload(jpeg(5), actor="user:uma" if case == "another-account" else "user:rob")
    ctx = site.harness.app.state.ctx
    if case == "released":
        with open_uow(site.w.db) as uow:
            PendingUploads(ctx.objects).release(uow, [bad])
    if case == "another-project":
        with open_uow(site.w.db) as uow:
            uow.conn().execute(
                text("UPDATE pending_upload SET project_id = 'P999' WHERE id = :i"), {"i": bad}
            )
    before, held = site.ledger(), site.held()
    sent = site.post(submission=key, uploads=[good, bad])
    assert_nothing_written(site, sent, before, held, UPLOAD_MISSING)
    assert sent.headers["X-Refusal-Reason"] == "upload_missing"


@pytest.mark.parametrize("uploads", [["nope"], [f"{n:026d}" for n in range(11)]])
def test_a_bad_id_and_more_than_ten_ids_are_refused(site: Site, uploads: list[str]) -> None:
    _, key = site.submission(site.template())
    before = site.ledger()
    sent = site.post(submission=key, uploads=uploads)
    assert_nothing_written(site, sent, before, set(), steps.BAD_PHOTOS)


def test_a_server_with_no_file_store_says_so(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    _, key = site.submission(site.template())
    upload_id = site.upload(jpeg(6))
    before = site.ledger()
    monkeypatch.setattr(site.harness.app.state.ctx, "files", None)
    sent = site.post(submission=key, uploads=[upload_id])
    assert sent.status_code == 503 and "file storage is not configured" in sent.text
    assert site.ledger() == before


@pytest.mark.parametrize("by_header", [False, True])
def test_a_retried_post_writes_once_and_answers_the_first_result(
    site: Site, by_header: bool
) -> None:
    _, key = site.submission(site.template())
    upload_id = site.upload(jpeg(7))
    if by_header:  # the header wins: the two form keys differ and the posts are still one write
        site.client.headers["Idempotency-Key"] = "retry-1"
    forms = ("form-1", "form-2") if by_header else ("retry-1", "retry-1")
    first = site.post(submission=key, uploads=[upload_id], idempotency_key=forms[0])
    after_first = site.ledger()
    second = site.post(submission=key, uploads=[upload_id], idempotency_key=forms[1])
    assert first.status_code == 200 and "Step recorded" in first.text, first.text
    assert (second.status_code, second.text) == (first.status_code, first.text)
    assert site.ledger() == after_first
    assert len(site.facts()) == 1 and len(site.files()) == 1


def test_a_step_without_a_form_records_as_before_and_ignores_evidence_fields(site: Site) -> None:
    upload_id = site.upload(jpeg(8))
    sent = site.post(step="formwork", quantity="", submission="P123-FRM-9999", uploads=[upload_id])
    assert "Step recorded" in sent.text, sent.text
    assert site.facts()[0]["evidence"] is None
    assert site.files() == [] and site.held() == {upload_id}


# --- what a reader may not see ---------------------------------------------------------------


def test_the_picker_and_the_post_treat_a_hidden_submission_as_a_missing_one(site: Site) -> None:
    template = site.template(answer_class="restricted")
    world_without = masked(site.page("rob"))
    _, hidden = site.submission(template)
    page = site.page("rob")
    assert masked(page) == world_without
    assert options(page) == [] and hidden not in page
    assert [v for v, _ in options(site.page("dora"))] == [hidden]
    upload_id = site.upload(jpeg(9))
    before, held = site.ledger(), site.held()
    for_hidden = site.post(submission=hidden, uploads=[upload_id])
    for_unknown = site.post(submission="P123-FRM-9999", uploads=[upload_id])
    assert (for_hidden.status_code, for_hidden.text) == (
        for_unknown.status_code,
        for_unknown.text,
    )
    assert_nothing_written(site, for_hidden, before, held, MSG_EVIDENCE)


def test_a_restricted_submission_is_refused_on_an_open_traveler_even_for_its_reader(
    site: Site,
) -> None:
    """The handler reads the evidence as the lowest reader of the traveler."""
    _, hidden = site.submission(site.template(answer_class="restricted"))
    upload_id = site.upload(jpeg(10), actor="user:dora")
    before, held = site.ledger(), site.held()
    sent = site.post("dora", submission=hidden, uploads=[upload_id])
    assert_nothing_written(site, sent, before, held, MSG_EVIDENCE)


def test_a_reader_without_forms_view_gets_no_options_and_still_records_a_plain_step(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The role table gives every account ``forms.view``, so the forms read is made to refuse."""
    _, key = site.submission(site.template())
    assert options(site.page("rob"))

    def refuse(*_: Any, **__: Any) -> None:
        raise ForbiddenError("you do not hold forms.view")

    monkeypatch.setattr(forms_routes, "_require_view", refuse)
    page = site.page("rob")
    assert options(page) == [] and key not in page
    before = site.ledger()
    upload_id = site.upload(jpeg(11))
    sent = site.post(submission=key, uploads=[upload_id])
    assert_nothing_written(site, sent, before, {upload_id}, MSG_EVIDENCE)
    plain = site.post(step="formwork", quantity="")
    assert "Step recorded" in plain.text, plain.text


def test_a_traveler_only_named_accounts_read_takes_no_evidence(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No scope item is privileged yet (D22), so the handler's audience is made to be nobody."""
    _, key = site.submission(site.template())
    upload_id = site.upload(jpeg(13))
    monkeypatch.setattr(step_handler, "evidence_audience", lambda *_: None)
    before = site.ledger()
    sent = site.post(submission=key, uploads=[upload_id])
    assert_nothing_written(site, sent, before, {upload_id}, MSG_EVIDENCE)


def test_the_page_holds_no_record_id(site: Site) -> None:
    submission_id, _ = site.submission(site.template())
    page = site.page("rob")
    assert options(page)
    assert submission_id not in page and site.traveler not in page


def test_a_rejected_scan_is_upload_missing(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    from tl_core.files.scan import ScanResult

    class Refuse:
        def scan(self, data: Any, **_: Any) -> ScanResult:
            return ScanResult(clean=False, reason="no", report={})

    _, key = site.submission(site.template())
    upload_id = site.upload(jpeg(12))
    monkeypatch.setattr(site.harness.app.state.ctx.files, "_scanner", Refuse())
    before = site.ledger()
    sent = site.post(submission=key, uploads=[upload_id])
    assert_nothing_written(site, sent, before, {upload_id}, UPLOAD_MISSING)


# --- fix round 1 -----------------------------------------------------------------------------


def step_key_of(page: str) -> str:
    found = re.search(r'name="idempotency_key" value="([^"]+)"', page)
    assert found is not None
    return found[1]


def test_a_lost_photo_is_answered_with_a_fresh_photo_field_and_the_page_records(
    site: Site,
) -> None:
    """F1: the dead upload id leaves the form; the same page (same key, same submission) goes on."""
    _, key = site.submission(site.template())
    page = site.page("rob")
    wrapper = re.search(r'<span id="(photos-\d+)">\s*<span class="tl-photo">', page)
    assert wrapper is not None
    once = step_key_of(page)
    lost = site.upload(jpeg(20))
    with open_uow(site.w.db) as uow:
        PendingUploads(site.harness.app.state.ctx.objects).release(uow, [lost])
    sent = site.post(submission=key, uploads=[lost], idempotency_key=once)
    assert sent.status_code == 422 and f"! {UPLOAD_MISSING}" in sent.text
    fresh = sent.text.split(f'<span id="{wrapper[1]}" hx-swap-oob="true">')
    assert len(fresh) == 2, sent.text
    number = wrapper[1].rsplit("-", 1)[1]
    assert f'id="f-photo-{number}" data-photo' in fresh[1]
    assert 'data-upload-url="/web/uploads/p/P123"' in fresh[1]
    assert "<span data-photo-ids></span>" in fresh[1] and lost not in sent.text
    assert "submission" not in fresh[1]  # the picker is not swapped
    again = site.post(submission=key, uploads=[site.upload(jpeg(21))], idempotency_key=once)
    assert "Step recorded" in again.text, again.text


def test_the_same_key_with_one_more_photo_is_a_changed_request(site: Site) -> None:
    """F4: the upload ids are part of what the key covers."""
    _, key = site.submission(site.template())
    first, more = site.upload(jpeg(22)), site.upload(jpeg(23))
    sent = site.post(submission=key, uploads=[first], idempotency_key="one-render-key")
    assert "Step recorded" in sent.text, sent.text
    before = site.ledger()
    changed = site.post(submission=key, uploads=[first, more], idempotency_key="one-render-key")
    assert changed.status_code == 409 and "Step recorded" not in changed.text, changed.text
    assert site.ledger() == before and len(site.files()) == 1 and more in site.held()
    same = site.post(submission=key, uploads=[first], idempotency_key="one-render-key")
    assert same.status_code == 200 and "Step recorded" in same.text, same.text
    assert site.ledger() == before


def test_the_picker_is_newest_first_before_the_cut(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F3: the list's own order is by id ascending inside one instant; the picker is not."""
    from tl_web.pages import travelers

    template = site.template()
    made = [site.submission(template) for _ in range(3)]
    stamp = "2026-01-05T08:00:00+00:00"
    with open_uow(site.w.db) as uow:
        uow.conn().execute(text("UPDATE cur_forms_submission SET submitted_on = :s"), {"s": stamp})
    newest = [key for _, key in sorted(made, reverse=True)]
    assert [v for v, _ in options(site.page("rob"))] == newest
    monkeypatch.setattr(travelers, "MAX_OPTIONS", 2)
    assert [v for v, _ in options(site.page("rob"))] == newest[:2]


def test_the_empty_picker_names_the_form_the_same_for_every_reader(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F6: nothing to choose, and the page says which form is wanted."""
    note = re.compile(r'<p class="tl-note">This step needs a submitted form:.*?</p>', re.DOTALL)
    template = site.template()
    empty = note.findall(site.page("rob"))
    assert empty == [
        '<p class="tl-note">This step needs a submitted form: pour-record, version 1. '
        '<a href="/web/forms/my?project=P123">My forms</a></p>'
    ]
    site.submission(template)
    assert note.findall(site.page("rob")) == []

    def refuse(*_: Any, **__: Any) -> Any:
        raise ForbiddenError("you do not hold forms.view")

    monkeypatch.setattr(forms_routes, "list_form_submissions", refuse)
    assert note.findall(site.page("rob")) == empty
