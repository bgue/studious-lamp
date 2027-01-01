"""Check, refuse and void on the web (P2-REGISTER S10): the step confirm page, its two POSTs and
the void form of the traveler page. The world and the sign-ins are those of the assignment confirm
tests; each run is on the ledger of the adapter under test."""

from __future__ import annotations

import hashlib
import html
import importlib.util
import io
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.confidentiality import system_view
from tl_core.files.service import CompleteUpload, RegisterUpload
from tl_core.modules import ConfidentialSource, confidential_sources
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.errors import MSG_CONFIRM_ASSIGNMENT
from tl_mod_assign.testing import PACKAGE, provider
from tl_mod_assign.walk_world import (
    MISSING_KEY,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_route.errors import (
    MSG_DOER,
    MSG_FACT_CHANGED,
    MSG_NOT_DONE,
    MSG_SHEET_ENDED,
    MSG_SIGN,
    MSG_TRAVELER_STATE,
)
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.quality.punch_world import SCOPE
from tl_web.pages import step_confirm


def _assignment_confirm() -> Any:
    """The assignment confirm tests, loaded by path (test modules are not importable by name)."""
    name = "s10_web_assignment_confirm"
    if name not in sys.modules:
        path = Path(__file__).with_name("test_web_assignment_confirm.py")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


_AC = _assignment_confirm()
OWN, P, Site, Who, hidden = _AC.OWN, _AC.P, _AC.Site, _AC.Who, _AC.hidden

NOT_WAITING = "This step is not waiting for confirmation."
#: The command's access check for a person with neither the controller word nor the admin role.
NO_WORD = "control.command.{} needs the controller access word or the admin role"
CHECK_LINK = re.compile(r'<a href="([^"]*/confirm)">Check</a>')


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[WalkWorld]:
    with provider(tmp_path):
        db = new_db()
        create_schema(db)
        built = WalkWorld(db)
        built.people()
        built.editions()
        built.build()
        built.classify(monkeypatch)
        yield built


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path) -> Any:
    return Site(world, tmp_path)


def traveler_url(w: WalkWorld, traveler: str = "") -> str:
    return f"{P}/travelers/{w.key(traveler or w.open_traveler)}"


def step_url(w: WalkWorld, step: str, act: str = "confirm") -> str:
    return f"{traveler_url(w)}/steps/{step}/{act}"


def record(w: WalkWorld, step: str = "formwork", who: str = "rob", **more: Any) -> None:
    w.step(who, w.open_traveler, step, **more)


def status(answer: Any, text: str) -> bool:
    return f"! {text}" in answer.text


def look(person: Any, w: WalkWorld, step: str = "formwork") -> dict[str, str]:
    """The hidden values of the confirm form, the CSRF field left to the header."""
    form = hidden(person.get(step_url(w, step)).text)
    form.pop("csrf", None)
    return form


def end_the_assignment(w: WalkWorld) -> None:
    """The walk's own assignment holds formwork: while it is open, the step is confirmed with it."""
    w.call("dora", "CancelAssignment", assignment_id=w.open_assignment, reason="free")


def test_the_page_shows_the_recorded_step_and_the_confirm_goes_back(
    site: Any, world: WalkWorld
) -> None:
    record(world)
    dora = site.who("dora")
    page = dora.get(traveler_url(world)).text
    assert CHECK_LINK.findall(page) == [step_url(world, "formwork")]
    text = dora.get(step_url(world, "formwork")).text
    assert "Formwork" in text and "attempt 1" in text and "done by 1" in text
    assert "facts disagree" not in text and "user:" not in text
    form = look(dora, world)
    assert form["attempt"] == "1"
    assert form["seen"].split(",") == world.fact_ids(world.open_traveler, "formwork")
    assert status(dora.post(step_url(world, "formwork"), form), MSG_CONFIRM_ASSIGNMENT)
    assert world.step_state(world.open_traveler, "formwork") == "done"
    end_the_assignment(world)
    answer = dora.post(step_url(world, "formwork"), form)
    assert answer.status_code == 200 and "Confirmed" in answer.text
    assert answer.headers["HX-Redirect"] == traveler_url(world)
    assert world.step_state(world.open_traveler, "formwork") == "confirmed"


def test_a_step_in_another_state_is_not_waiting(site: Any, world: WalkWorld) -> None:
    dora = site.who("dora")
    text = dora.get(step_url(world, "rebar")).text
    assert NOT_WAITING in text and "<form class" not in text
    assert CHECK_LINK.findall(dora.get(traveler_url(world)).text) == []
    assert dora.get(step_url(world, "no-such-step")).status_code == 404


def test_quantity_and_disagreement_are_shown(site: Any, world: WalkWorld) -> None:
    world.verify_gate(world.open_traveler)
    record(world, "pour", quantity="12")
    record(world, "pour", "ria", quantity="10")
    text = site.who("dora").get(step_url(world, "pour")).text
    assert "m3" in text and "done by 2" in text and "the facts disagree" in text


@pytest.mark.parametrize("act", ["confirm", "refuse"])
def test_the_doer_is_refused_and_nothing_is_written(site: Any, world: WalkWorld, act: str) -> None:
    record(world, who="dora")
    dora = site.who("dora")
    form = look(dora, world)
    if act == "refuse":
        form = {"attempt": form["attempt"], "reason": "Not square"}
    before = site.ledger()
    assert status(dora.post(step_url(world, "formwork", act), form), MSG_DOER)
    assert site.ledger() == before


def test_the_author_of_the_check_sheet_is_refused(site: Any, world: WalkWorld) -> None:
    forms = Forms(world.db)
    sheet = str(forms.submit("dora", forms.template()).stream_id)
    record(world, evidence={"submission_id": sheet})
    dora = site.who("dora")
    before = site.ledger()
    assert status(dora.post(step_url(world, "formwork"), look(dora, world)), MSG_DOER)
    assert site.ledger() == before


def test_a_fact_recorded_after_the_look_refuses_the_send(site: Any, world: WalkWorld) -> None:
    world.verify_gate(world.open_traveler)
    record(world, "pour", quantity="12")
    dora = site.who("dora")
    seen = look(dora, world, "pour")
    record(world, "pour", "ria", quantity="10")
    before = site.ledger()
    assert status(dora.post(step_url(world, "pour"), seen), MSG_FACT_CHANGED)
    assert site.ledger() == before


def test_a_fact_recorded_while_the_page_is_read_is_shown_and_not_signed(
    site: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.verify_gate(world.open_traveler)
    record(world, "pour", quantity="12")
    fact_ids = step_confirm._fact_ids  # pyright: ignore[reportPrivateUsage]

    def between(*args: Any) -> list[str]:
        ids = fact_ids(*args)
        record(world, "pour", "ria", quantity="10")
        return ids

    monkeypatch.setattr(step_confirm, "_fact_ids", between)
    dora = site.who("dora")
    text = dora.get(step_url(world, "pour")).text
    assert "done by 2" in text and "the facts disagree" in text
    form = {k: v for k, v in hidden(text).items() if k != "csrf"}
    before = site.ledger()
    assert status(dora.post(step_url(world, "pour"), form), MSG_FACT_CHANGED)
    assert site.ledger() == before


def test_a_check_sheet_returned_after_the_look_refuses_the_send(
    site: Any, world: WalkWorld
) -> None:
    forms = Forms(world.db)
    sheet = str(forms.submit("uma", forms.template()).stream_id)
    record(world, evidence={"submission_id": sheet})
    dora = site.who("dora")
    seen = look(dora, world)
    forms.call("ada", "ReturnFormSubmission", submission_id=sheet, note="Wrong area")
    before = site.ledger()
    assert status(dora.post(step_url(world, "formwork"), seen), MSG_SHEET_ENDED)
    assert site.ledger() == before


@pytest.mark.parametrize("act", ["confirm", "refuse"])
def test_a_step_that_names_a_sign_word_asks_for_it(
    site: Any, world: WalkWorld, tmp_path: Path, act: str
) -> None:
    package = tmp_path / "schema" / f"{PACKAGE}.yaml"
    data = yaml.safe_load(package.read_text("utf-8"))
    steps = [s for r in data["routes"] for s in r["steps"] if s["key"] == "formwork"]
    assert steps
    for step in steps:
        step["sign"] = "quality.verify"  # dora holds it, but it is no word of the subject's module
    package.write_text(yaml.safe_dump(data, sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(tmp_path / "schema")):
        world.open_traveler = world.open_traveler_on_new_item()  # made on the route as it is now
        record(world)
        dora = site.who("dora")
        form = look(dora, world)
        if act == "refuse":
            form = {"attempt": form["attempt"], "reason": "Not square"}
        before = site.ledger()
        assert status(dora.post(step_url(world, "formwork", act), form), MSG_SIGN)
        assert site.ledger() == before


@pytest.mark.parametrize("act", ["confirm", "refuse"])
def test_the_attempt_is_the_one_that_was_looked_at(site: Any, world: WalkWorld, act: str) -> None:
    record(world)
    dora = site.who("dora")
    old = look(dora, world)
    world.call(
        "con", "RefuseStep", traveler_id=world.open_traveler, step_key="formwork",
        attempt=1, reason="Again",
    )  # fmt: skip
    record(world)
    if act == "refuse":
        old = {"attempt": old["attempt"], "reason": "Not square"}
    before = site.ledger()
    assert status(dora.post(step_url(world, "formwork", act), old), MSG_NOT_DONE)
    assert site.ledger() == before


def test_refuse_fails_the_attempt_with_the_reason(site: Any, world: WalkWorld) -> None:
    record(world)
    dora = site.who("dora")
    attempt = look(dora, world)["attempt"]
    url = step_url(world, "formwork", "refuse")
    before = site.ledger()
    for reason in ("   ", "x" * 301):
        answer = dora.post(url, {"attempt": attempt, "reason": reason})
        assert answer.status_code == 422 and status(answer, "give a reason")
    assert dora.post(url, {"reason": "Not square"}).status_code == 422
    assert site.ledger() == before
    answer = dora.post(url, {"attempt": attempt, "reason": "Not square"})
    assert answer.status_code == 200 and "Refused" in answer.text
    assert answer.headers["HX-Redirect"] == traveler_url(world)
    assert world.step_rows(world.open_traveler)[("formwork", 1)]["refused_reason"] == "Not square"


def test_a_confirm_form_that_is_not_the_pages_is_refused(site: Any, world: WalkWorld) -> None:
    record(world)
    dora = site.who("dora")
    url = step_url(world, "formwork")
    before = site.ledger()
    for form in ({}, {"attempt": "x", "seen": "a"}, {"attempt": "1", "seen": ""}):
        answer = dora.post(url, form)
        assert answer.status_code == 422 and status(answer, "look at the page again")
    assert site.ledger() == before


def test_the_void_form_is_closed_and_voids(site: Any, world: WalkWorld) -> None:
    dora = site.who("dora")
    url = f"{traveler_url(world)}/void"
    page = dora.get(traveler_url(world)).text
    assert "<details><summary>Void traveler</summary>" in page
    assert "The steps confirmed on it stop counting." in page and f'action="{url}"' in page
    before = site.ledger()
    assert status(dora.post(url, {"reason": " "}), "give a reason")
    assert status(site.who("rob").post(url, {"reason": "Revised"}), NO_WORD.format("VoidTraveler"))
    assert site.ledger() == before
    answer = dora.post(url, {"reason": "Revised"})
    assert answer.status_code == 200 and answer.headers["HX-Redirect"] == traveler_url(world)
    assert world.state(world.open_traveler) == "Void"
    assert "Void traveler" not in dora.get(traveler_url(world)).text
    assert status(dora.post(url, {"reason": "Revised"}), MSG_TRAVELER_STATE)


def test_a_person_without_the_word_is_refused_by_the_command(site: Any, world: WalkWorld) -> None:
    record(world)
    rob, uma = site.who("rob"), site.who("uma")
    form = look(uma, world)
    before = site.ledger()
    assert status(uma.post(step_url(world, "formwork"), form), NO_WORD.format("ConfirmStep"))
    refuse = {"attempt": "1", "reason": "No"}
    assert status(
        rob.post(step_url(world, "formwork", "refuse"), refuse), NO_WORD.format("RefuseStep")
    )
    assert site.ledger() == before


def posts(w: WalkWorld) -> list[tuple[str, dict[str, str]]]:
    seen = ",".join(w.fact_ids(w.open_traveler, "formwork"))
    return [
        (step_url(w, "formwork"), {"attempt": "1", "seen": seen}),
        (step_url(w, "formwork", "refuse"), {"attempt": "1", "reason": "No"}),
        (f"{traveler_url(w)}/void", {"reason": "No"}),
    ]


@pytest.mark.parametrize("index", [0, 1, 2])
def test_every_post_needs_the_csrf_token(site: Any, world: WalkWorld, index: int) -> None:
    record(world)
    url, form = posts(world)[index]
    dora = site.who("dora")
    before = site.ledger()
    answer = dora.client.post(url, data=form, headers={"Origin": OWN})
    assert answer.status_code == 403 and "csrf_refused" in answer.text
    assert site.ledger() == before


def test_an_agent_token_uses_none_of_the_pages(site: Any, world: WalkWorld) -> None:
    record(world)
    bot = site.who("bot")
    before = site.ledger()
    answers = [bot.get(step_url(world, "formwork"))]
    answers += [bot.post(url, form) for url, form in posts(world)]
    assert [a.status_code for a in answers] == [401, 401, 401, 401]
    assert site.ledger() == before


@pytest.mark.parametrize("door", ["look", "confirm", "refuse", "void"])
def test_a_hidden_traveler_answers_as_an_unknown_key(
    site: Any, world: WalkWorld, door: str
) -> None:
    world.step("dora", world.secret_traveler, "formwork")
    secret = world.key(world.secret_traveler)
    rob = site.who("rob")

    def call(key: str) -> Any:
        base = f"{P}/travelers/{key}"
        step = f"{base}/steps/formwork"
        if door == "look":
            return rob.get(f"{step}/confirm")
        if door == "void":
            return rob.post(f"{base}/void", {"reason": "No"})
        form = {"attempt": "1", "seen": "a", "reason": "No"}
        return rob.post(f"{step}/{door}", form)

    before = site.ledger()
    unknown = call(MISSING_KEY)
    hidden_answer = call(secret)
    assert unknown.status_code == 404
    assert_hidden_equals_missing(answer_of_response(hidden_answer), answer_of_response(unknown))
    cross = rob.get(
        f"/web/p/P999/travelers/{world.key(world.open_traveler)}/steps/formwork/confirm"
    )
    assert cross.status_code in (403, 404) and "Formwork" not in cross.text
    assert site.ledger() == before


# --- the links to what was done (P2-READY S4) ----------------------------------------------------

SHEET_TABLE = "test_sheet_class"


def attach(site: Any, traveler: str, name: str) -> str:
    """A scanned photo of ``traveler``, as the record step attaches one (its id)."""
    files = site.app.state.ctx.files
    data = b"\xff\xd8\xff " + name.encode()
    base: dict[str, Any] = {"actor": "user:rob", "source": "test", "scope": SCOPE}
    declared = RegisterUpload(
        **base, record_id=traveler, filename=name, content_type="image/jpeg", size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )  # fmt: skip
    with system_view(), open_uow(site.w.db) as uow:
        ticket = files.register_upload(uow, declared, by_module=True)
        done = CompleteUpload(**base, upload_id=ticket.upload_id)
        return files.complete_upload(uow, done, io.BytesIO(data), by_module=True).file_id


def recorded_with_evidence(site: Any, w: WalkWorld, photos: tuple[str, ...] = ("a.jpg",)) -> str:
    """``formwork`` recorded by rob under his assignment with a check sheet and photos; the
    sheet's key."""
    w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)
    forms = Forms(w.db)
    sheet = str(forms.submit("uma", forms.template()).stream_id)
    files = [attach(site, w.open_traveler, name) for name in photos]
    record(
        w,
        assignment_id=w.open_assignment,
        evidence={"submission_id": sheet, "file_ids": files},
    )
    return w.key(sheet)


def link(text: str, words: str) -> str | None:
    found = re.search(rf'<a href="([^"]*)">{re.escape(words)}</a>', text)
    return None if found is None else html.unescape(found.group(1))


def follow(person: Any, url: str | None) -> Any:
    assert url is not None
    answer = person.get(url)
    if answer.status_code == 303:
        answer = person.get(answer.headers["location"])
    assert answer.status_code == 200, (url, answer.status_code)
    return answer


def test_the_check_page_links_to_the_sheet_the_photos_and_the_assignment(
    site: Any, world: WalkWorld
) -> None:
    sheet = recorded_with_evidence(site, world, ("a.jpg", "b.jpg"))
    assignment = world.key(world.open_assignment)
    dora = site.who("dora")
    text = dora.get(step_url(world, "formwork")).text

    to_sheet = link(text, f"Check sheet {sheet}")
    assert to_sheet == f"{P}/submissions?sel={sheet}"
    assert f'data-number="{sheet}" data-open="" aria-selected="true"' in follow(dora, to_sheet).text

    to_photos = link(text, "Files (2), in the traveler's files")
    assert to_photos == f"{P}/records/{world.key(world.open_traveler)}?tab=files"
    listed = follow(dora, to_photos).text
    assert "a.jpg" in listed and "b.jpg" in listed

    to_assignment = link(text, assignment)
    assert to_assignment == f"{P}/records/{assignment}"
    assert assignment in follow(dora, to_assignment).text


def test_the_links_keep_the_mode(site: Any, world: WalkWorld) -> None:
    sheet = recorded_with_evidence(site, world)
    ada = site.who("ada")
    traveler = ada.get(f"{traveler_url(world)}?mode=technical").text
    check = link(traveler, "Check")
    assert check == f"{step_url(world, 'formwork')}?mode=technical"
    text = ada.get(check).text
    for words in (
        f"Check sheet {sheet}",
        "Files (1), in the traveler's files",
        world.key(world.open_assignment),
    ):
        for page in (traveler, text):
            url = link(page, words)
            assert url is not None and url.endswith("mode=technical"), words
            assert "mode=technical" in str(follow(ada, url).url), words
    assert link(text, f"Traveler {world.key(world.open_traveler)}") == (
        f"{traveler_url(world)}?mode=technical"
    )
    other = ada.get(f"{step_url(world, 'formwork')}?mode=%22%3E").text
    assert "mode=" not in other


def test_a_step_without_evidence_has_no_evidence_link(site: Any, world: WalkWorld) -> None:
    end_the_assignment(world)
    record(world)
    text = site.who("dora").get(step_url(world, "formwork")).text
    assert "Check sheet" not in text and "Files (" not in text


def test_a_hidden_sheet_has_no_link_and_is_not_named(
    site: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    sheet = recorded_with_evidence(site, world)
    row = world.rows("SELECT id FROM cur_core_record WHERE key = :k", k=sheet)[0]
    with open_uow(world.db) as uow:
        uow.conn().execute(text(f"CREATE TABLE {SHEET_TABLE} (id TEXT PRIMARY KEY, cls TEXT)"))
        uow.conn().execute(
            text(f"INSERT INTO {SHEET_TABLE} (id, cls) VALUES (:i, 'restricted')"), {"i": row["id"]}
        )
    source = ConfidentialSource(
        record_types=frozenset({"forms.Submission"}),
        table=SHEET_TABLE,
        id_column="id",
        class_column="cls",
    )
    before = list(confidential_sources())
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*before, source])
    for url in (step_url(world, "formwork"), traveler_url(world)):
        low = site.who("rob").get(url).text  # not the author of the sheet
        assert "Check sheet" not in low and sheet not in low
        assert link(low, "Files (1), in the traveler's files") is not None
        assert link(site.who("dora").get(url).text, f"Check sheet {sheet}") is not None


def test_the_check_page_shows_the_evidence_of_both_recorders(site: Any, world: WalkWorld) -> None:
    end_the_assignment(world)
    forms = Forms(world.db)
    template = forms.template()
    sheets = []
    for who in ("rob", "ria"):
        sheet = str(forms.submit("uma", template).stream_id)
        file_id = attach(site, world.open_traveler, f"{who}.jpg")
        record(world, who=who, evidence={"submission_id": sheet, "file_ids": [file_id]})
        sheets.append(world.key(sheet))
    dora = site.who("dora")
    for url in (step_url(world, "formwork"), traveler_url(world)):
        text = dora.get(url).text
        for key in sheets:
            assert link(text, f"Check sheet {key}") == f"{P}/submissions?sel={key}", url
        assert text.index(f"Check sheet {sheets[0]}") < text.index(f"Check sheet {sheets[1]}")
        assert link(text, "Files (2), in the traveler's files") is not None
