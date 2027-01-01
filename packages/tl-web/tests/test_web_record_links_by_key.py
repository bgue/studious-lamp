"""The record page takes a record's key, and never says a lapsed permit is Active (P2-WEB A-S5).

Notices link ``/web/p/{project}/records/{KEY}``. The permit ledger is the permits testkit's
``World`` (SQLite, or Postgres under ``--adapters``); the distribution case uses the forms world of
``conftest.py``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.errors import body_for
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.auth import module_roles
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting
from tl_mod_permits import routes as permit_routes
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import PASSWORD, World, shared_provider
from tl_web import webroute
from tl_web.reads import WebReadClient

P = "P123"
OWN = "http://127.0.0.1"
AS_OF = datetime(2026, 3, 4, 5, 6, 59, tzinfo=UTC)
STAMP = "as of 2026-03-04 05:06 UTC"
#: Long past on any clock: the permit issued then is stored Active and shown Lapsed.
THEN = datetime(2020, 1, 5, 7, 0, tzinfo=UTC)
NOBODY = "P123-PTW-9999"


@dataclass
class Site:
    app: Any
    world: World
    htmlkit: Any

    def person(self, name: str) -> TestClient:
        client = TestClient(self.app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        token = answer.headers["set-cookie"].split(";")[0].partition("=")[2]
        client.headers["Cookie"] = f"tl_session={token}"
        return client

    def key(self, record: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))

    def header(self, page: str) -> str:
        """The state line of the record page."""
        found = self.htmlkit.parse(page).root.find(id="rec-header")
        assert found is not None
        return str(found.find_all("p")[0].text()).strip()


@pytest.fixture
def site(
    new_db: Callable[[], DbTarget],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    htmlkit: Any,
) -> Iterator[Site]:
    db = new_db()
    create_schema(db)
    world = World(db)
    factory = open_backend(db)
    tokens = tmp_path / "tokens.json"
    monkeypatch.setattr(permit_handlers, "now", lambda: world.at)
    monkeypatch.setattr(common_handlers, "now", lambda: world.at)
    monkeypatch.setattr(webroute, "page_now", lambda: AS_OF)
    with use_provider(shared_provider()):
        world.people()
        with open_uow(db) as uow:
            set_setting(
                uow, key="project.time_zone", layer="company", value="UTC",
                actor="user:sue", source="test", reason="test",
            )  # fmt: skip
        app = create_app(
            factory,
            settings=ApiSettings(db_path=db, tokens_path=tokens),
            tokens=TokenStore(tokens),
        )
        try:
            yield Site(app, world, htmlkit)
        finally:
            factory.close()


def lapsed_permit(site: Site) -> str:
    """An issued permit whose ``valid_until`` has passed: stored Active."""
    site.world.at = THEN
    permit = site.world.active(needed_from="2020-01-05", needed_until="2020-01-06")
    assert site.world.state(permit) == "Active"
    return permit


def without_the_word(monkeypatch: pytest.MonkeyPatch, actor: str) -> None:
    real = module_roles.holds_word

    def holds(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if holder.actor == actor else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", holds)


def url(record: str, project: str = P) -> str:
    return f"/web/p/{project}/records/{record}"


def test_a_lapsed_permit_does_not_read_active_on_the_record_page(site: Site) -> None:
    permit = lapsed_permit(site)
    sue = site.person("sue")
    by_id = sue.get(url(permit))
    by_key = sue.get(url(site.key(permit)), follow_redirects=True)
    for page in (by_id, by_key):
        assert page.status_code == 200
        assert site.header(page.text).startswith(f"Lapsed · {STAMP} · ")
        assert not re.search(r"\bActive\b", page.text)
        assert not re.search(r"\bStatus\b", page.text)  # no Details row
        # "since" is the time the stored state was entered: it must not stand beside Lapsed
        assert "since " not in site.header(page.text)


def test_no_tab_of_a_lapsed_permit_says_active_in_either_mode(site: Site) -> None:
    permit = lapsed_permit(site)
    ada = site.person("ada")
    for suffix in ("", "&mode=technical"):
        frame = ada.get(f"{url(permit)}?tab=details{suffix}")
        nav = site.htmlkit.parse(frame.text).root.find(id="rec-tabs")
        tabs = [a.get("href") for a in nav.find_all("a")]
        assert len(tabs) >= 5
        for tab in tabs:
            page = ada.get(url(permit) + tab)
            assert page.status_code == 200, tab
            assert site.header(page.text).startswith(f"Lapsed · {STAMP} · "), tab
            assert not re.search(r"\bActive\b", page.text), tab
    assert site.header(frame.text).startswith(f"Lapsed · {STAMP} · v")  # technical: the version


def test_a_permit_still_valid_reads_active_with_its_time(site: Site) -> None:
    site.world.at = datetime(2099, 1, 5, 7, 0, tzinfo=UTC)
    permit = site.world.active(needed_from="2099-01-05", needed_until="2099-01-06")
    page = site.person("sue").get(url(permit))
    assert site.header(page.text).startswith(f"Active · {STAMP} · ")
    assert " · since " in site.header(page.text)  # the stored state is the shown one


def test_a_reader_without_the_permits_word_reads_no_state_word(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = lapsed_permit(site)
    vera = site.person("vera")
    without_the_word(monkeypatch, "user:vera")
    page = vera.get(url(permit))
    assert page.status_code == 200
    assert not re.search(r"\b(Active|Lapsed|Status|as of)\b", page.text)
    assert "since " not in site.header(page.text)
    # the conformance mark must not stand alone: on a permit "✓ ok" would read as a live permit
    assert site.header(page.text).startswith("state not shown · ")


def test_a_permit_that_lapses_during_the_read_is_not_active_at_a_later_time(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = lapsed_permit(site)
    ends = datetime.fromisoformat(
        str(site.world.scalar("SELECT valid_until FROM cur_permits_permit WHERE id = :i", i=permit))
    )
    ends = ends if ends.tzinfo else ends.replace(tzinfo=UTC)
    first, second = ends - timedelta(milliseconds=5), ends + timedelta(milliseconds=5)
    ticks: list[datetime] = []

    def clock() -> datetime:
        ticks.append(second if ticks else first)
        return ticks[-1]

    monkeypatch.setattr(permit_routes, "utcnow", clock)
    monkeypatch.setattr(webroute, "page_now", clock)
    header = site.header(site.person("sue").get(url(permit)).text)
    assert len(ticks) >= 2
    assert header.startswith(f"Lapsed · as of {first:%Y-%m-%d %H:%M} UTC")


def test_a_failure_the_api_does_not_map_is_not_swallowed(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = lapsed_permit(site)
    boom = RuntimeError("boom")
    assert body_for(boom) is None

    def fail(self: WebReadClient, project: str, key: str) -> Any:
        raise boom

    monkeypatch.setattr(WebReadClient, "get_permit", fail)
    with pytest.raises(RuntimeError):
        site.person("sue").get(url(permit))


def test_a_key_redirects_to_the_id_with_only_the_known_tab_and_mode(site: Site) -> None:
    permit = lapsed_permit(site)
    key = site.key(permit)
    vera = site.person("vera")

    def to(query: str) -> str:
        answer = vera.get(url(key) + query)
        assert answer.status_code == 303, (query, answer.status_code)
        return str(answer.headers["location"])

    assert to("") == url(permit)
    assert to("?next=//x&mode=junk&depth=3") == url(permit)
    assert to("?tab=history") == f"{url(permit)}?tab=history"
    assert to("?mode=technical&x=y") == f"{url(permit)}?mode=technical"
    assert to("?tab=links&mode=technical") == f"{url(permit)}?tab=links&mode=technical"
    assert vera.get(url(key) + "?tab=nothing").status_code == 404


def same_answer(one: Any, two: Any) -> None:
    assert one.status_code == two.status_code == 404
    assert one.content == two.content
    assert dict(one.headers) == dict(two.headers)


def test_a_restricted_key_answers_as_an_unknown_one(site: Site) -> None:
    hidden = site.world.hidden_record()
    key = site.key(hidden)
    vera = site.person("vera")
    for query in ("", "?tab=history&mode=technical"):
        same_answer(vera.get(url(key) + query), vera.get(url(NOBODY) + query))
    assert site.person("dora").get(url(key)).headers["location"] == url(hidden)  # it does exist


def test_another_projects_key_is_the_one_404(site: Site) -> None:
    other = site.world.record("awp.IWP", "P999-IWP-0001", scope="project:P999")
    vera = site.person("vera")
    same_answer(vera.get(url("P999-IWP-0001")), vera.get(url(NOBODY)))
    assert vera.get(url("P999-IWP-0001", "P999")).headers["location"] == url(other, "P999")
    assert vera.get(url(other)).status_code == 404  # by id too, as before


def test_a_distribution_goes_to_my_forms_by_key_and_by_id(forms_world: Any) -> None:
    fw = forms_world
    made = fw.run(
        "boss", "DraftFormTemplate", scope="company", title="Pre-start",
        fields=[
            {
                "id": "topic", "text": "Topic", "kind": "text", "required": True, "unit": None,
                "min": None, "max": None, "choices": None, "fails_when": None,
                "section": None, "help": None, "visible_when": None,
            }
        ],
        form_code="daily-prestart",
    )  # fmt: skip
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=made.stream_id)
    sent = fw.run(
        "boss", "DistributeForm", form_code="daily-prestart", audience=["account:bob"],
        cadence="daily", due_time="06:30", surfaces=["web"],
        active_from=datetime.now(UTC).date(), heading="Pre-start is due",
    )  # fmt: skip
    bob = fw.world.web("bob").client
    mine = f"/web/forms/my?project={P}"
    with fw.world.backend(True) as uow:
        key = str(
            uow.conn()
            .execute(text("SELECT key FROM cur_core_record WHERE id = :i"), {"i": sent.stream_id})
            .scalar_one()
        )
    for record in (key, sent.stream_id):
        answer = bob.get(url(record) + "?tab=history&mode=technical")
        assert answer.status_code == 303 and answer.headers["location"] == mine
    assert bob.get(mine).status_code == 200
    assert bob.get(url(sent.stream_id, "P999")).status_code == 404
