"""The today page: ``GET /web/p/{project}/today`` (P2-WEB A-S1) and the links to it.

Two worlds. The seeded world (``fresh_world``) has real inspections and issues, and readers of
different clearance. The assignment walk world has a traveler and work that is in its window on any
day. Dates come from the site's today, never a fixed calendar day.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_api.routes.route import site_today
from tl_core import confidentiality as cf
from tl_core.auth import module_roles, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import require_command_access
from tl_core.modules import module_commands
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_quality.testing import provider as quality_provider
from tl_testkit.api.harness import Harness
from tl_testkit.quality.insp_world import QUESTIONS
from tl_web.reads import WebReadClient

P = "/web/p/P123"
TODAY = f"{P}/today"
SCOPE = "project:P123"
LINK = '<p class="tl-home"><a href="/web/p/P123/today">Today</a></p>'

INSPECTIONS = f"{P}/inspections?mine=true&day=today"
PERMITS = f"{P}/permits"
SCAFFOLDS = f"{P}/registers/scaffolds?list=due"
ISSUES = f"{P}/registers/issues?list=open"
MY_WORK = f"{P}/my-work"
FEED = f"{P}/feed"
TRAVELERS = f"{P}/travelers"
REGISTERS = f"{P}/registers"
PROPOSALS = f"{P}/proposals"
WEEKS = f"{P}/weeks"
LOOK_AHEAD = f"{P}/look-ahead"
COMMERCIAL = f"{P}/commercial"
SUBMISSIONS = f"{P}/submissions"
TAGS = f"{P}/tags"
MY_FORMS = "/web/forms/my?project=P123"
CHANNELS = "/web/me/channels"
#: Every entry, in the order of the spec.
ORDER = (
    INSPECTIONS, PERMITS, SCAFFOLDS, ISSUES, MY_WORK,
    FEED, TRAVELERS, REGISTERS, PROPOSALS, WEEKS, LOOK_AHEAD, COMMERCIAL, SUBMISSIONS, TAGS,
    MY_FORMS, CHANNELS,
)  # fmt: skip
NO_COUNT = (
    FEED, TRAVELERS, REGISTERS, PROPOSALS, WEEKS, LOOK_AHEAD, COMMERCIAL, SUBMISSIONS, TAGS,
    MY_FORMS, CHANNELS,
)  # fmt: skip


def entries(client: Any) -> dict[str, str]:
    """The entries of the today list, in page order: link to its text."""
    page = client.get(TODAY)
    assert page.status_code == 200, (page.status_code, page.text)
    found = re.search(r'<ul class="tl-today">(.*?)</ul>', page.text, re.S)
    assert found is not None
    body = found.group(1)
    assert "id=" not in body and "<form" not in body
    return {
        urljoin(TODAY, html.unescape(href)): html.unescape(label).strip()
        for href, label in re.findall(r'<a href="([^"]*)">([^<]*)</a>', body)
    }


def count_of(label: str) -> int:
    found = re.search(r": (\d+) items?(?: \(\d+ active\))?$", label)
    assert found is not None, label
    return int(found.group(1))


def rows_on(client: Any, htmlkit: Any, url: str) -> int:
    page = client.get(url)
    assert page.status_code == 200, (url, page.status_code)
    if url.split("?")[0] == MY_WORK:
        return page.text.count('<section class="tl-assignment">')
    return len(htmlkit.parse(page.text).log_rows())


def assert_counts_are_the_rows(client: Any, htmlkit: Any) -> dict[str, int]:
    shown = entries(client)
    assert [url for url in ORDER if url in shown] == list(shown)  # the order of the spec
    for url in NO_COUNT:
        assert url not in shown or not re.search(r"\d", shown[url]), shown[url]
    counts = {url: count_of(label) for url, label in shown.items() if url not in NO_COUNT}
    for url, count in counts.items():
        assert count == rows_on(client, htmlkit, url), url
    return counts


# --- the seeded world ----------------------------------------------------------------------------


def run(world: Any, who: str, name: str, **fields: Any) -> str:
    """A command as ``who``: the access word first, then the handler as the actor's viewer."""
    row = {c.name: c for c in module_commands()}[name]
    cmd = row.model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return str(row.handler(uow, cmd).stream_id)


@pytest.fixture
def routes(tmp_path: Path) -> Iterator[None]:
    """A schema package with a route for each kind of issue in force, so one can be raised."""
    directory = tmp_path / "routes"
    directory.mkdir()
    with quality_provider(directory):
        yield


class Site:
    def __init__(self, world: Any) -> None:
        self.world = world
        self.today = site_today(world.app.state.ctx, "P123")
        self.checklist = run(
            world, "bob", "CreateChecklist", title="Pre-check", questions=QUESTIONS
        )
        run(world, "boss", "PublishChecklist", checklist=self.checklist)

    def inspection(self, who: str, subject: str, inspector: str, days: int = 0) -> str:
        made = run(
            self.world, who, "PlanInspection", subject_id=self.world.ids[subject],
            title="Check", point="hold",
        )  # fmt: skip
        run(
            self.world, who, "ScheduleInspection", inspection=made, checklist=self.checklist,
            scheduled_for=(self.today + timedelta(days=days)).isoformat(),
            inspector=f"user:{inspector}",
        )  # fmt: skip
        return made


def test_counts_are_the_rows_of_the_linked_pages_for_two_readers(
    routes: None, fresh_world: Any, htmlkit: Any
) -> None:
    site = Site(fresh_world)
    site.inspection("bob", "open", "bob")
    site.inspection("bob", "open", "bob", days=-1)
    site.inspection("bob", "open", "bob", days=1)  # tomorrow: not counted
    site.inspection("bob", "open", "amy")
    run(fresh_world, "bob", "RaiseIssue", issue_type="ncr", title="Cracked", severity="minor")
    bob, amy = fresh_world.web("bob").client, fresh_world.web("amy").client
    before = assert_counts_are_the_rows(bob, htmlkit)
    assert before[INSPECTIONS] == 2 and before[ISSUES] == 1
    assert assert_counts_are_the_rows(amy, htmlkit)[INSPECTIONS] == 1

    # restricted inspections (a privileged subject): one for bob, who may not read it, one for amy
    site.inspection("ctl", "privileged", "bob")
    site.inspection("ctl", "privileged", "amy")
    assert assert_counts_are_the_rows(bob, htmlkit) == before
    assert assert_counts_are_the_rows(amy, htmlkit)[INSPECTIONS] == 2


def test_a_reader_without_the_word_gets_no_entry_and_no_count(
    fresh_world: Any, htmlkit: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    bob = fresh_world.web("bob").client
    assert set(entries(bob)) == set(ORDER)
    real = module_roles.holds_word

    def without(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if holder.actor == "user:bob" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", without)
    shown = entries(bob)
    for url in (INSPECTIONS, PERMITS, SCAFFOLDS, ISSUES):
        assert url not in shown, url
    assert MY_FORMS in shown and CHANNELS in shown


@pytest.mark.parametrize(
    ("read", "gone"),
    [
        ("list_inspections", INSPECTIONS),
        ("get_permit_board", PERMITS),
        ("my_work_today", MY_WORK),
        ("feed_page", FEED),
        ("list_travelers", TRAVELERS),
        ("list_proposals", PROPOSALS),
        ("list_weekly_plans", WEEKS),
        ("list_schedules", LOOK_AHEAD),
        ("list_commercial", COMMERCIAL),
        ("list_form_submissions", SUBMISSIONS),
        ("list_tags", TAGS),
    ],
)
def test_a_refused_read_leaves_out_its_entry_alone(
    fresh_world: Any, monkeypatch: pytest.MonkeyPatch, read: str, gone: str
) -> None:
    def refused(*args: Any, **kwargs: Any) -> Any:
        raise ForbiddenError("no")

    monkeypatch.setattr(WebReadClient, read, refused)
    shown = entries(fresh_world.web("bob").client)
    assert set(shown) == set(ORDER) - {gone}


def test_the_six_office_links_answer_200_for_bob(fresh_world: Any) -> None:
    bob = fresh_world.web("bob").client
    shown = entries(bob)
    for url in (PROPOSALS, WEEKS, LOOK_AHEAD, COMMERCIAL, SUBMISSIONS, TAGS):
        assert url in shown, url
        page = bob.get(url)
        assert page.status_code == 200, (url, page.status_code)


def test_refused_registers_leave_out_the_register_entries(
    fresh_world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*args: Any, **kwargs: Any) -> Any:
        raise ForbiddenError("no")

    monkeypatch.setattr(WebReadClient, "list_registers", refused)
    shown = entries(fresh_world.web("bob").client)
    assert set(shown) == set(ORDER) - {SCAFFOLDS, ISSUES, REGISTERS}


def test_a_register_not_listed_for_the_reader_has_no_entry_and_is_not_read(
    fresh_world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed, paged = WebReadClient.list_registers, WebReadClient.list_register
    asked: list[str] = []

    def only_scaffolds(self: Any, project: str) -> Any:
        asked.append("registers")
        return [s for s in listed(self, project) if s.slug == "scaffolds"]

    def page(self: Any, project: str, slug: str, **kwargs: Any) -> Any:
        asked.append(slug)
        return paged(self, project, slug, **kwargs)

    monkeypatch.setattr(WebReadClient, "list_registers", only_scaffolds)
    monkeypatch.setattr(WebReadClient, "list_register", page)
    shown = entries(fresh_world.web("bob").client)
    assert set(shown) == set(ORDER) - {ISSUES}
    assert asked == ["registers", "scaffolds"]  # each list once


@pytest.mark.parametrize(
    ("total", "said"), [(1, "1 item"), (500, "500 items"), (501, "500+ items")]
)
def test_a_count_cut_at_500_says_so(
    fresh_world: Any, monkeypatch: pytest.MonkeyPatch, total: int, said: str
) -> None:
    class Page:
        def __init__(self) -> None:
            self.total = total

    monkeypatch.setattr(WebReadClient, "list_register", lambda *a, **k: Page())
    shown = entries(fresh_world.web("bob").client)
    assert shown[ISSUES] == f"Open issues: {said}"
    assert shown[SCAFFOLDS] == f"Scaffold inspections due: {said}"


def test_a_cut_inspection_list_says_so(fresh_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from tl_web.pages import today

    monkeypatch.setattr(today.inspections, "listed", lambda *a, **k: ([object()] * 500, True))
    shown = entries(fresh_world.web("bob").client)
    assert shown[INSPECTIONS] == "Inspections today: 500+ items"


def test_another_error_is_not_swallowed(fresh_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("broken read")

    monkeypatch.setattr(WebReadClient, "my_work_today", broken)
    with pytest.raises(RuntimeError, match="broken read"):
        fresh_world.web("bob").client.get(TODAY)


def test_a_bad_project_is_the_one_404(fresh_world: Any) -> None:
    bob = fresh_world.web("bob").client
    unknown = bob.get("/web/nowhere")
    page = bob.get("/web/p/-x/today")
    assert page.status_code == 404 and page.content == unknown.content


def assert_links_today(client: Any, url: str) -> None:
    page = client.get(url)
    assert page.status_code == 200, (url, page.status_code)
    content = page.text.split("<main>", 1)[1].lstrip()
    assert content.startswith(LINK) or content.split("\n", 1)[1].lstrip().startswith(LINK), url
    assert page.text.count('class="tl-home"') == 1, url


def test_log_record_registers_and_forms_pages_link_today(fresh_world: Any) -> None:
    bob = fresh_world.web("bob").client
    for url in (
        f"{P}/rfis",
        f"{P}/registers/issues",
        REGISTERS,
        f"{P}/records/{fresh_world.ids['open']}",
        MY_FORMS,
    ):
        assert_links_today(bob, url)


def test_the_models_page_holds_no_today_link(fresh_world: Any) -> None:
    page = fresh_world.web("bob").client.get(f"{P}/models")
    assert page.status_code == 200 and "tl-home" not in page.text
    viewer = Path(__file__).resolve().parents[1] / "src" / "tl_web" / "templates" / "viewer.html"
    assert "today" not in viewer.read_text(encoding="utf-8")


# --- the walk world: work, travelers --------------------------------------------------------------


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def walk_db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def work(walk_db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    made = WalkWorld(walk_db)
    made.people()
    made.editions()
    made.build()
    made.classify(monkeypatch)
    return made


@pytest.fixture
def signed(
    work: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[str], TestClient]]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=work.db)

    def client(who: str) -> TestClient:
        token = sessions.sign_in(harness.backend, username=who, password=PASSWORD)[1]
        return TestClient(
            harness.app,
            base_url="http://127.0.0.1",
            follow_redirects=False,
            headers={"Cookie": f"tl_session={token}"},
        )

    try:
        yield client
    finally:
        harness.close()


def test_my_work_counts_and_the_work_and_traveler_pages_link_today(
    work: WalkWorld, signed: Callable[[str], TestClient], htmlkit: Any
) -> None:
    offered = work.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2000-01-01",
        window_end="2999-12-31",
        lines=[{"kind": "step", "traveler_id": work.open_traveler, "step_key": "embeds"}],
    )
    rob, ada = signed("rob"), signed("ada")
    assert assert_counts_are_the_rows(rob, htmlkit)[MY_WORK] == 1
    assert assert_counts_are_the_rows(ada, htmlkit)[MY_WORK] == 0
    for url in (
        MY_WORK,
        f"{P}/assignments/{work.key(str(offered.stream_id))}",
        TRAVELERS,
        f"{TRAVELERS}/{work.key(work.open_traveler)}",
    ):
        assert_links_today(rob, url)
