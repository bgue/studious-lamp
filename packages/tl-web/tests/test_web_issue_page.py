"""An issue on the web (P2-QUAL Q3b): its record page shows its status once, and its traveler page
offers no assignment (the post is refused for an issue's traveler). Other records are unchanged."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import sessions
from tl_mod_assign.testing import PASSWORD, RtWorld, write_package
from tl_mod_quality.testing import PACKAGE, provider
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
P = "/web/p/P123"


SHIPPED = Path(__file__).parents[3] / "schema/fixtures/packages/co.acme.quality-routes@1.0.0.yaml"
#: kind, the steps waived to get to the one recorded, its form, and the step that follows it.
TWICE = [
    ("car", ("root-cause",), "actions", "car-actions", "actions-done"),
    ("ncr", ("disposition", "correct"), "verify", "ncr-verify", "close"),
]


def ready(schema_dir: Path, new_db: Callable[[], DbTarget], case: tuple[Any, ...]) -> Any:
    """An issue of the shipped routes whose next record is ``case``'s step, its form sent."""
    kind, waived, _, code, _ = case
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    shutil.copy(SHIPPED, schema_dir / SHIPPED.name)
    target = new_db()
    create_schema(target)
    world = RtWorld(target)
    world.people()
    world.editions()
    title = {"issue_type": kind, "title": "Cracked", "severity": "minor"}
    issue = str(world.call("uma", "RaiseIssue", **title).stream_id)
    for key in waived:
        world.call("con", "WaiveIssueStep", issue=issue, step=key, reason="n/a")
    if code is None:  # a step that asks for no evidence
        return world, issue
    forms = Forms(world.db)
    package = yaml.safe_load(SHIPPED.read_text("utf-8"))
    (fields,) = [f["fields"] for f in package["forms"] if f["form_code"] == code]
    values = {"choice": lambda f: f["choices"][0], "date": lambda f: "2026-12-01"}
    values["yes_no_na"] = lambda f: "yes"
    given = [
        answer(f["id"], values.get(f["kind"], lambda f: "Done")(f)) for f in fields if f["required"]
    ]
    template = forms.template(fields=fields, form_code=code)
    forms.submit("rob", template, answers=given, subject_id=issue)
    return world, issue


def states(world: RtWorld, issue: str) -> dict[str, str]:
    sql = "SELECT traveler_id FROM cur_quality_issue WHERE id = :i"
    traveler = world.scalar(sql, i=issue)
    return {key: str(view.state) for key, view in world.views(traveler, "con").items()}


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        write_package(directory)  # the pour route: the control of the traveler page
        yield directory


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    return made


@dataclass
class Web:
    harness: Harness
    client: TestClient
    cookies: dict[str, str]

    def get(self, who: str, url: str) -> Any:
        found = self.client.get(url, headers={"Cookie": f"tl_session={self.cookies[who]}"})
        assert found.status_code == 200, (who, url, found.status_code)
        return found.text


@pytest.fixture
def web(world: RtWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Web]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    cookies = {
        name: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for name in ("uma", "ada")
    }
    try:
        yield Web(harness, TestClient(harness.app, base_url=OWN, follow_redirects=False), cookies)
    finally:
        harness.close()


def raised(world: RtWorld) -> str:
    made = world.call("uma", "RaiseIssue", issue_type="ncr", title="Cracked", severity="minor")
    return str(made.stream_id)


@pytest.mark.parametrize(("who", "query"), [("uma", ""), ("ada", "?mode=technical")])
def test_an_issue_page_shows_its_status_once(
    world: RtWorld, web: Web, htmlkit: Any, who: str, query: str
) -> None:
    issue = raised(world)
    body = web.get(who, f"{P}/records/{issue}{query}")
    doc = htmlkit.parse(body)
    panel = doc.root.find(class_="tl-panel-text").text()
    named = [term.text() for term in doc.root.find_all("dt")]
    assert named.count("Status") + sum(x.startswith("Status") for x in panel.splitlines()) == 1
    assert "Status —" not in " ".join(panel.split())
    state = doc.by_id("rec-header").find("p").text()
    assert "—" not in state and not state.startswith("·")


def test_a_record_that_is_no_issue_keeps_its_status_line(
    world: RtWorld, web: Web, htmlkit: Any
) -> None:
    item = world.scope_item()
    doc = htmlkit.parse(web.get("uma", f"{P}/records/{item}"))
    panel = doc.root.find(class_="tl-panel-text").text()
    assert any(x.startswith("Status") for x in panel.splitlines())
    assert doc.by_id("rec-header").find("p").text().startswith("—")


def test_an_issue_traveler_page_offers_no_assignment(world: RtWorld, web: Web) -> None:
    issue = raised(world)
    keys = "SELECT key FROM cur_core_record WHERE id = :i"
    found = world.rows("SELECT traveler_id FROM cur_quality_issue WHERE id = :i", i=issue)
    number = world.scalar(keys, i=found[0]["traveler_id"])
    other = world.scalar(keys, i=world.traveler())
    assert "Offer work" not in web.get("uma", f"{P}/travelers/{number}")
    assert "Offer work" in web.get("uma", f"{P}/travelers/{other}")


def recorded(world: RtWorld, issue: str, who: str) -> None:
    world.call(who, "RecordIssueStep", issue=issue, step="fix")


def test_a_sign_from_a_page_drawn_before_a_new_fact_is_refused_as_stale(
    world: RtWorld, web: Web, htmlkit: Any
) -> None:
    issue = raised(world)
    recorded(world, issue, "rob")
    _, token = sessions.sign_in(web.harness.backend, username="con", password=PASSWORD)
    web.cookies["con"] = token
    url = f"{P}/records/{issue}/do/SignIssueStep"
    drawn = web.get("con", f"{url}/form")
    assert "recorded by Rob at " in drawn
    form = htmlkit.parse(drawn)
    assert "traveler_version" in form.field_names()
    carried = {
        e.attrs["name"]: e.attrs.get("value", "")
        for e in form.root.find_all("input")
        if e.attrs.get("type") == "hidden" and e.attrs.get("name") in ("step", "traveler_version")
    }
    assert set(carried) == {"step", "traveler_version"}
    recorded(world, issue, "ria")  # after the page was drawn
    events = world.count("events")

    (csrf,) = [
        e.attrs["value"]
        for e in form.root.find_all("input")
        if e.attrs.get("type") == "hidden" and e.attrs.get("name") not in carried
    ]

    def send(values: dict[str, str]) -> Any:
        headers = {"Cookie": f"tl_session={token}", "Origin": OWN, "X-CSRF-Token": csrf}
        return web.client.post(url, data=values, headers=headers)

    stale = send(carried)
    assert stale.status_code == 409 and "changed since it was read" in stale.text
    assert world.count("events") == events
    again = htmlkit.parse(web.get("con", f"{url}/form"))
    fresh = {
        e.attrs["name"]: e.attrs.get("value", "")
        for e in again.root.find_all("input")
        if e.attrs.get("type") == "hidden" and e.attrs.get("name") in carried
    }
    assert send(fresh).status_code == 200 and world.count("events") > events


@pytest.mark.parametrize("case", TWICE, ids=["car", "ncr"])
def test_the_same_record_form_sent_twice_records_one_step(
    schema_dir: Path,
    new_db: Callable[[], DbTarget],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    htmlkit: Any,
    case: tuple[Any, ...],
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    step, after = case[2], case[4]
    world, issue = ready(schema_dir, new_db, case)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    try:
        token = sessions.sign_in(harness.backend, username="rob", password=PASSWORD)[1]
        client = TestClient(harness.app, base_url=OWN, follow_redirects=False)
        url = f"{P}/records/{issue}/do/RecordIssueStep"
        drawn = client.get(f"{url}/form", headers={"Cookie": f"tl_session={token}"})
        assert drawn.status_code == 200 and f"({step})" in drawn.text
        hidden = {
            e.attrs["name"]: e.attrs.get("value", "")
            for e in htmlkit.parse(drawn.text).root.find_all("input")
            if e.attrs.get("type") == "hidden"
        }
        assert hidden.get("step") == step
        csrf = hidden.pop("csrf")
        headers = {"Cookie": f"tl_session={token}", "Origin": OWN, "X-CSRF-Token": csrf}
        assert client.post(url, data=hidden, headers=headers).status_code == 200
        events = world.count("events")
        again = client.post(url, data=hidden, headers=headers)
        assert again.status_code == 409, again.text
        assert world.count("events") == events
        assert (states(world, issue)[step], states(world, issue)[after]) == ("done", "ready")
    finally:
        harness.close()


def test_a_record_form_drawn_before_a_refusal_writes_nothing(
    schema_dir: Path,
    new_db: Callable[[], DbTarget],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    htmlkit: Any,
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    waived = ("disposition", "correct", "verify")
    world, issue = ready(schema_dir, new_db, ("ncr", waived, "close", None, None))
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    try:
        token = sessions.sign_in(harness.backend, username="rob", password=PASSWORD)[1]
        client = TestClient(harness.app, base_url=OWN, follow_redirects=False)
        url = f"{P}/records/{issue}/do/RecordIssueStep"
        drawn = client.get(f"{url}/form", headers={"Cookie": f"tl_session={token}"})
        hidden = {
            e.attrs["name"]: e.attrs.get("value", "")
            for e in htmlkit.parse(drawn.text).root.find_all("input")
            if e.attrs.get("type") == "hidden"
        }
        assert hidden["step"] == "close" and hidden["traveler_version"]
        csrf = hidden.pop("csrf")
        headers = {"Cookie": f"tl_session={token}", "Origin": OWN, "X-CSRF-Token": csrf}
        assert client.post(url, data=hidden, headers=headers).status_code == 200
        world.call("con", "RefuseIssueStep", issue=issue, step="close", reason="Not yet")
        events = world.count("events")
        again = client.post(url, data=hidden, headers=headers)
        assert again.status_code == 409 and "changed since it was read" in again.text
        assert world.count("events") == events and states(world, issue)["close"] == "ready"
    finally:
        harness.close()
