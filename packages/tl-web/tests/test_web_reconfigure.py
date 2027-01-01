"""Preview a reconfigure, then apply it, on the web (P2-RT2A W6a): the page ``pages/step_confirm``
serves at ``/web/p/{project}/travelers/{key}/reconfiguration``.

The world and the sign-ins are those of the step confirm tests. A later version of the concrete pour
is published as a package of its own (as ``route/tests/test_reconfigure.py`` does), so a traveler
made on version 1 can be reconfigured to version 2. ``con`` holds the controller word of the route;
``uma`` reads the traveler and does not hold the word; ``bot`` is the agent.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, get_type_hints

import pytest
import yaml
from tl_adapters.db import DbTarget, create_schema
from tl_api.routes.route import RECONFIGURATION_ACTION
from tl_core.auth.errors import ForbiddenError
from tl_core.confidentiality import use_viewer, viewer_for
from tl_mod_assign.testing import PACKAGE, provider
from tl_mod_assign.walk_world import (
    MISSING_KEY,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_route.reconfigure import QuantityMove, RouteChange
from tl_mod_route.reconfigure_reads import KeptStep, ReconfigurationPreview
from tl_web.pages import step_confirm
from tl_web.reads import WebReadClient

Steps = list[dict[str, Any]]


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
OWN, P, Site, hidden = _AC.OWN, _AC.P, _AC.Site, _AC.hidden
PROJECT = "P123"

CANNOT = "this traveler cannot be reconfigured"
MOVED = "the route of this traveler changed; look at it again"
#: The command's access check: a person with neither the controller word nor the admin role.
NO_WORD = "control.command.ReconfigureTraveler needs the controller access word or the admin role"
AGAIN = "the traveler changed; preview again"
DONE = "Reconfigured"
HIDDEN_FIELD = re.compile(r'<input type="hidden" [^>]*>')
REASON = "new revision"


# --- versions ------------------------------------------------------------------------------------


def step(steps: Steps, key: str) -> dict[str, Any]:
    return next(s for s in steps if s["key"] == key)


def drop(*keys: str) -> Callable[[Steps], None]:
    def change(steps: Steps) -> None:
        steps[:] = [s for s in steps if s["key"] not in keys]
        for s in steps:
            if "after" in s:
                s["after"] = [a for a in s["after"] if a not in keys]

    return change


def reword(*keys: str) -> Callable[[Steps], None]:
    def change(steps: Steps) -> None:
        for key in keys:
            step(steps, key)["instruction"] = "Do it the new way."

    return change


def publish(schema_dir: Path, version: int, change: Callable[[Steps], None] | None = None) -> None:
    """Route version ``version`` (package ``1.<version - 1>.0``): version 1 with ``change``."""
    data = yaml.safe_load((schema_dir / f"{PACKAGE}.yaml").read_text(encoding="utf-8"))
    data["version"] = f"1.{version - 1}.0"
    route = data["routes"][0]
    route["version"] = version
    if change is not None:
        change(route["steps"])
    target = schema_dir / f"co.acme.routes@{data['version']}.yaml"
    target.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def both(steps: Steps) -> None:
    """Version 2: formwork (recorded by rob) is left out, embeds is dropped, cure is reworded.
    Rebar, open on the assignment, is reworded too but keeps its definition: kept, not changed."""
    drop("formwork", "embeds")(steps)
    reword("cure", "rebar")(steps)


# --- fixtures ------------------------------------------------------------------------------------


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> WalkWorld:
    db = new_db()
    create_schema(db)
    built = WalkWorld(db)
    built.people()
    built.editions()
    built.build()
    built.classify(monkeypatch)
    return built


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path) -> Any:
    return Site(world, tmp_path)


# --- helpers -------------------------------------------------------------------------------------


def key_of(w: WalkWorld, traveler: str = "") -> str:
    return w.key(traveler or w.open_traveler)


def page_url(w: WalkWorld, traveler: str = "", version: str = "") -> str:
    url = f"{P}/travelers/{key_of(w, traveler)}/reconfiguration"
    return f"{url}?target_version={version}" if version else url


def form_of(person: Any, w: WalkWorld, version: str = "2") -> dict[str, str]:
    """The hidden values of the rendered preview, the CSRF field left to the header."""
    form = hidden(person.get(page_url(w, version=version)).text)
    form.pop("csrf", None)
    return form


def status(answer: Any, text: str) -> bool:
    return f"! {text}" in answer.text


def visible(text: str) -> str:
    return HIDDEN_FIELD.sub("", text)


def preview_as(site: Any, name: str, w: WalkWorld, version: int = 2) -> ReconfigurationPreview:
    """The preview as ``name`` reads it (the read, not the page)."""
    principal = site.app.state.ctx.resolver.resolve(site.who(name).token)
    assert principal is not None
    with use_viewer(viewer_for(principal)):
        client = WebReadClient(site.app.state.ctx, principal)
        return client.preview_reconfiguration(PROJECT, key_of(w), version)


def traveler_version(w: WalkWorld, traveler: str = "") -> int:
    return int(w.traveler_row(traveler or w.open_traveler)["route_version"])


# --- the page ------------------------------------------------------------------------------------


def test_the_page_shows_the_preview_by_step_name_and_why_in_words(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    world.step("rob", world.open_traveler, "formwork")
    publish(schema_dir, 2, both)
    con = site.who("con")
    text = visible(con.get(page_url(world, version="2")).text)
    assert "Target version 2 of co.acme.routes@1.1.0" in text
    assert "Added: none" in text
    assert "Dropped: Embeds" in text
    assert "Changed: Cure" in text
    assert "Kept: Reinforcement (it was assigned); Formwork (work was recorded)" in text
    assert "Inspections to plan: none" in text and "Inspections to cancel: none" in text
    assert "This completes the traveler" not in text


def test_an_empty_list_says_none(site: Any, world: WalkWorld, schema_dir: Path) -> None:
    publish(schema_dir, 2)
    text = visible(site.who("con").get(page_url(world, version="2")).text)
    for line in (
        "Added: none",
        "Dropped: none",
        "Changed: none",
        "Kept: none",
        "Inspections to plan: none",
        "Inspections to cancel: none",
    ):
        assert line in text, line


def test_the_earned_lines_are_percents_or_a_dash_and_completion_is_said(
    site: Any, world: WalkWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(schema_dir, 2)
    text = visible(site.who("con").get(page_url(world, version="2")).text)
    assert re.search(r"Earned before: (-|\d+(\.\d+)?%)\n?", text), text
    assert re.search(r"Earned after: (-|\d+(\.\d+)?%)", text), text
    shown = ReconfigurationPreview(
        route_package="co.acme.routes@1.1.0",
        target_version=2,
        added=[],
        dropped=[],
        changed=[],
        kept=[KeptStep("formwork", "work")],
        inspections_to_plan=[],
        inspections_to_cancel=[],
        earned_before="1/4",
        earned_after="1/2",
        completes=True,
        delta_hash="a" * 64,
    )
    monkeypatch.setattr(WebReadClient, "preview_reconfiguration", lambda *_a, **_k: shown)
    text = visible(site.who("con").get(page_url(world, version="2")).text)
    assert "Earned before: 25%" in text and "Earned after: 50%" in text
    assert "This completes the traveler" in text
    assert "Kept: Formwork (work was recorded)" in text


def test_no_record_id_or_hash_is_in_the_visible_text(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    text = site.who("con").get(page_url(world, version="2")).text
    preview = preview_as(site, "con", world)
    assert preview.delta_hash in text  # the hidden field only
    assert preview.delta_hash not in visible(text)
    assert world.open_traveler not in text and str(world.open_assignment) not in text


def test_the_hidden_fields_are_the_rendered_preview(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    con = site.who("con")
    form = hidden(con.get(page_url(world, version="2")).text)
    assert form["target_version"] == "2"
    assert form["delta_hash"] == preview_as(site, "con", world).delta_hash


# --- the apply -----------------------------------------------------------------------------------


def test_apply_succeeds_and_moves_the_traveler_to_the_version(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    con = site.who("con")
    form = form_of(con, world)
    form["reason"] = REASON
    answer = con.post(page_url(world), form)
    assert answer.status_code == 200 and DONE in answer.text
    assert answer.headers["HX-Redirect"] == f"{P}/travelers/{key_of(world)}"
    assert traveler_version(world) == 2


def test_a_change_between_the_look_and_the_send_is_refused(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    con = site.who("con")
    form = form_of(con, world)
    world.step("rob", world.open_traveler, "rebar")  # the traveler moves on after the look
    before = site.ledger()
    form["reason"] = REASON
    answer = con.post(page_url(world), form)
    assert status(answer, AGAIN) and traveler_version(world) == 1
    assert site.ledger() == before


def test_a_person_without_the_word_is_refused_by_the_command(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    con, uma = site.who("con"), site.who("uma")
    form = form_of(con, world)
    form["reason"] = REASON
    before = site.ledger()
    answer = uma.post(page_url(world), form)
    assert answer.status_code == 403 and status(answer, NO_WORD)
    assert traveler_version(world) == 1 and site.ledger() == before


def test_a_refused_preview_shows_its_text(site: Any, world: WalkWorld, schema_dir: Path) -> None:
    publish(schema_dir, 2)
    world.call("con", "VoidTraveler", traveler_id=world.open_traveler, reason="wrong")
    answer = site.who("con").get(page_url(world, version="2"))
    assert answer.status_code == 409 and status(answer, CANNOT)


@pytest.mark.parametrize("query", ["abc", "0", "-1", "1.5", "\u0662", "9" * 5000])
def test_a_version_that_is_not_a_whole_number_answers_the_fixed_text(
    site: Any, world: WalkWorld, query: str
) -> None:
    answer = site.who("con").get(page_url(world, version=query))
    assert answer.status_code == 422 and status(answer, "the version is a whole number")


def test_a_form_without_the_hash_or_a_reason_is_refused_and_nothing_is_written(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    con = site.who("con")
    form = form_of(con, world)
    before = site.ledger()
    for fields in (
        {"target_version": form["target_version"], "reason": REASON},
        {"delta_hash": form["delta_hash"], "reason": REASON},
        {**form, "reason": " "},
    ):
        answer = con.post(page_url(world), fields)
        assert answer.status_code == 422 and "look at the preview again" in answer.text
    assert traveler_version(world) == 1 and site.ledger() == before


# --- the closed doors ----------------------------------------------------------------------------


def test_the_agent_is_refused_both_the_page_and_the_apply(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    bot = site.who("bot")
    before = site.ledger()
    form = {"target_version": "2", "delta_hash": "0" * 64, "reason": REASON}
    answers = [bot.get(page_url(world, version="2")), bot.post(page_url(world), form)]
    assert [a.status_code for a in answers] == [401, 401]
    assert site.ledger() == before


def test_every_post_needs_the_csrf_token(site: Any, world: WalkWorld, schema_dir: Path) -> None:
    publish(schema_dir, 2, both)
    con = site.who("con")
    before = site.ledger()
    form = form_of(con, world)
    form["reason"] = REASON
    answer = con.client.post(page_url(world), data=form, headers={"Origin": OWN})
    assert answer.status_code == 403 and "csrf_refused" in answer.text
    assert traveler_version(world) == 1 and site.ledger() == before


def test_a_hidden_traveler_answers_as_a_missing_one_on_get_and_post(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    publish(schema_dir, 2, both)
    person = site.who("rob")
    secret = world.key(world.secret_traveler)
    before = site.ledger()

    def get(key: str) -> Any:
        return person.get(f"{P}/travelers/{key}/reconfiguration?target_version=2")

    def post(key: str) -> Any:
        form = {"target_version": "2", "delta_hash": "0" * 64, "reason": REASON}
        return person.post(f"{P}/travelers/{key}/reconfiguration", form)

    unknown_get, hidden_get = get(MISSING_KEY), get(secret)
    assert unknown_get.status_code == 404
    assert_hidden_equals_missing(answer_of_response(hidden_get), answer_of_response(unknown_get))
    unknown_post, hidden_post = post(MISSING_KEY), post(secret)
    assert unknown_post.status_code == 404
    assert_hidden_equals_missing(answer_of_response(hidden_post), answer_of_response(unknown_post))
    assert site.ledger() == before


# --- a page that a reconfigure overtook (P2-RT2A S11 F1) ------------------------------------------


def record_form(person: Any, w: WalkWorld, traveler: str, step_key: str) -> dict[str, str]:
    page = person.get(f"{P}/travelers/{key_of(w, traveler)}").text
    form = hidden(page.split(f'/steps/{step_key}/record" hx-post', 1)[1].split("</form>", 1)[0])
    form.pop("csrf", None)
    return form


def test_a_record_posted_from_a_page_older_than_a_reconfigure_is_refused(
    site: Any, world: WalkWorld, schema_dir: Path
) -> None:
    traveler = world.open_traveler_on_new_item()
    uma = site.who("uma")
    form = record_form(uma, world, traveler, "formwork")
    url = f"{P}/travelers/{key_of(world, traveler)}/steps/formwork/record"
    publish(schema_dir, 2, reword("formwork"))
    con = site.who("con")
    applied = hidden(con.get(page_url(world, traveler, "2")).text)
    applied.pop("csrf", None)
    assert DONE in con.post(page_url(world, traveler), {**applied, "reason": REASON}).text
    before = site.ledger()
    answer = uma.post(url, form)
    assert answer.status_code == 409 and status(answer, MOVED)
    assert site.ledger() == before
    answer = uma.post(url, record_form(uma, world, traveler, "formwork"))
    assert answer.status_code == 200 and site.ledger() > before


# --- what differs (S11 F3) ------------------------------------------------------------------------


def test_the_page_names_the_parts_that_differ_and_the_quantities_that_move(
    site: Any, world: WalkWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(schema_dir, 2, both)
    con = site.who("con")
    text = visible(con.get(page_url(world, version="2")).text)
    assert "Differences: Cure (instruction)" in text and "Planned quantities: none" in text
    assert "Route: no change" in text
    shown = replace(
        preview_as(site, "con", world),
        quantities=[QuantityMove("formwork", "10", None, "m3")],
        route_changes=[RouteChange("strictness", "controlled", "strict")],
    )
    monkeypatch.setattr(WebReadClient, "preview_reconfiguration", lambda *_a, **_k: shown)
    text = visible(con.get(page_url(world, version="2")).text)
    assert "Planned quantities: Formwork 10 to - m3" in text
    assert "Route: strictness controlled to strict" in text


# --- the reads no agent has (S11 F5) --------------------------------------------------------------


def test_an_agent_reads_a_traveler_and_none_of_the_three_closed_reads(
    site: Any, world: WalkWorld
) -> None:
    for module in ("route", "assign"):
        world.grant("bot", module, "user")
    principal = site.app.state.ctx.resolver.resolve(site.who("bot").token)
    assert principal is not None
    with use_viewer(viewer_for(principal)):
        client = WebReadClient(site.app.state.ctx, principal)
        assert client.get_traveler(PROJECT, key_of(world)).row.key == key_of(world)
        assert client.list_assignments(PROJECT).total >= 0
        for read in (
            lambda: client.preview_reconfiguration(PROJECT, key_of(world)),
            lambda: client.list_reconfiguration_due(PROJECT),
            lambda: client.my_work_today(PROJECT),
        ):
            with pytest.raises(ForbiddenError):
                read()


def test_the_pages_guard_with_the_routes_closed_action() -> None:
    hint = get_type_hints(step_confirm.reconfigure_page, include_extras=True)["_actor"]
    assert hint.__metadata__[0].dependency.action == RECONFIGURATION_ACTION
    for page in (step_confirm.reconfiguration_due, step_confirm.apply_reconfiguration):
        assert get_type_hints(page, include_extras=True)["_actor"] == hint
