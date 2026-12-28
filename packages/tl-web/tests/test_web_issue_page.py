"""An issue on the web (P2-QUAL Q3b): its record page shows its status once, and its traveler page
offers no assignment (the post is refused for an issue's traveler). Other records are unchanged."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import sessions
from tl_mod_assign.testing import PASSWORD, RtWorld, write_package
from tl_mod_quality.testing import provider
from tl_testkit.api.harness import Harness

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
P = "/web/p/P123"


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
