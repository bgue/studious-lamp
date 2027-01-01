"""The inspection log page on the web: ``GET /web/p/{project}/inspections`` (P2-WEB A-T03).

The columns and cells are the terminal's (``tl_tui.inspection_text``). The dates are relative to
the site's today (``site_today``), never a fixed calendar day. The world is the module's seeded
world (``world``): inspections are planned and scheduled by real commands, one of them on a
privileged subject that the plain reader may not read.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import text
from tl_api.routes.route import site_today
from tl_core import confidentiality as cf
from tl_core.auth import module_roles
from tl_core.auth.module_roles import normalise_word, require_command_access
from tl_core.modules import module_commands
from tl_mod_quality.insp_views import InspectionPage, InspectionRow
from tl_testkit.quality.insp_world import QUESTIONS
from tl_web import present, routers
from tl_web.log import LOGS
from tl_web.pages.inspections import InspectionWebLog, listed
from tl_web.reads import WebReadClient

P = "/web/p/P123"
PAGE = f"{P}/inspections"
SCOPE = "project:P123"
RESTRICTED = "Restricted inspection"
RECORD_OFFER = "RecordInspectionResult"
AMY = "user:amy"
BOB = "user:bob"


def run(world: Any, who: str, name: str, **fields: Any) -> Any:
    """A command as ``who``: the access word first, then the handler as the actor's viewer."""
    row = {c.name: c for c in module_commands()}[name]
    cmd = row.model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return row.handler(uow, cmd)


def key_of(world: Any, record: str) -> str:
    with world.backend(True) as uow:
        return str(
            uow.conn()
            .execute(text("SELECT key FROM cur_core_record WHERE id = :i"), {"i": record})
            .scalar_one()
        )


class IW:
    """The inspections of the module's world: ids and keys by name, and today's day."""

    def __init__(self, world: Any) -> None:
        self.world = world
        self.today: date = site_today(world.app.state.ctx, "P123")
        self.ids: dict[str, str] = {}
        self.keys: dict[str, str] = {}
        checklist = str(
            run(world, "bob", "CreateChecklist", title="Pre-check", questions=QUESTIONS).stream_id
        )
        run(world, "boss", "PublishChecklist", checklist=checklist)
        self.checklist = checklist
        self.make("yesterday", "bob", world.ids["open"], scheduled=-1, inspector=BOB)
        self.make("due", "bob", world.ids["open"], scheduled=0, inspector=BOB)
        self.make("later", "bob", world.ids["open"], scheduled=1, inspector=BOB)
        self.make("amys", "bob", world.ids["open"], scheduled=0, inspector=AMY)
        self.make("planned", "bob", world.ids["open"], scheduled=None, inspector=None)
        self.make(
            "restricted", "ctl", world.ids["privileged"], scheduled=0, inspector=AMY,
            title=RESTRICTED,
        )  # fmt: skip
        for name in self.ids:
            self.keys[name] = key_of(world, self.ids[name])

    def make(
        self,
        name: str,
        who: str,
        subject: str,
        *,
        scheduled: int | None,
        inspector: str | None,
        title: str | None = None,
    ) -> None:
        item = str(
            run(
                self.world, who, "PlanInspection", subject_id=subject,
                title=title or f"Inspection {name}", point="hold",
            ).stream_id
        )  # fmt: skip
        if scheduled is not None:
            run(
                self.world, who, "ScheduleInspection", inspection=item,
                checklist=self.checklist,
                scheduled_for=(self.today + timedelta(days=scheduled)).isoformat(),
                inspector=inspector,
            )  # fmt: skip
        self.ids[name] = item


@pytest.fixture(scope="module")
def iw(world: Any) -> IW:
    return IW(world)


def labels_for(world: Any, name: str) -> Any:
    return present.load_labels(present.as_client(world.reads(name)), "project:P123")


def listed_keys(world: Any, name: str, **query: Any) -> set[str]:
    """The keys the page lists for ``name``, from the reads (the same rows as the page)."""
    rows, _ = listed(
        world.reads(name),
        "P123",
        actor=f"user:{name}",
        mine=query.get("mine", False),
        today=query.get("today"),
        state=query.get("state"),
    )
    return {r.key for r in rows}


def refuse_the_word(monkeypatch: pytest.MonkeyPatch, actor: str, word: str) -> None:
    """``actor`` holds no ``word`` it could derive from its account roles."""
    real = module_roles.holds_word

    def without(conn: Any, holder: Any, **kwargs: Any) -> bool:
        if holder.actor == actor and kwargs.get("word") == normalise_word(word):
            return False
        return real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", without)


def test_the_page_is_mounted_and_registered() -> None:
    import tl_web.pages.inspections as inspections

    assert any(r is inspections.router for r in routers.page_routers())
    assert LOGS["inspections"] is InspectionWebLog
    assert InspectionWebLog.SLUG == "inspections" and InspectionWebLog.HIDE_FORBIDDEN is True


def test_the_columns_and_cells_are_the_terminals(iw: IW, htmlkit: Any) -> None:
    world = iw.world
    for reader in ("bob", "ctl"):
        doc = htmlkit.parse(world.web(reader).client.get(PAGE).text)
        assert doc.regions() == list(htmlkit.LOG_REGIONS)
        headers = doc.headers("log-table")
        assert headers[:2] == ["Number", "Title"] and "State" in headers
        assert set(headers) <= set(present.inspection_text.INSPECTION_COLUMNS)
        rows = world.reads(reader).list_inspections("P123", limit=500).rows
        labels = labels_for(world, reader)
        by_key = {r.key: r for r in rows}
        shown = [r.get("data-number") for r in doc.log_rows()]
        assert shown == [r.key for r in rows]  # the same rows, in the order the reads give
        full = [present.inspection_text.inspection_cells(by_key[k], labels) for k in shown]
        assert doc.rows("log-table") == htmlkit.project_cells(
            headers, present.inspection_text.INSPECTION_COLUMNS, full
        )


def test_the_state_filter_narrows_and_a_state_that_is_not_one_is_absent(
    iw: IW, htmlkit: Any
) -> None:
    web = iw.world.web("bob").client
    planned = htmlkit.parse(web.get(PAGE, params={"state": "Planned"}).text)
    assert [r.get("data-number") for r in planned.log_rows()] == [iw.keys["planned"]]
    assert planned.status() == "1 of 1 inspection, state Planned"
    for bad in ("planned", "Nope", ""):
        doc = htmlkit.parse(web.get(PAGE, params={"state": bad}).text)
        assert iw.keys["planned"] in [r.get("data-number") for r in doc.log_rows()], bad


def test_mine_is_the_viewers_own_inspections(iw: IW, htmlkit: Any) -> None:
    doc = htmlkit.parse(iw.world.web("bob").client.get(PAGE, params={"mine": "true"}).text)
    shown = {r.get("data-number") for r in doc.log_rows()}
    assert shown == {iw.keys["yesterday"], iw.keys["due"], iw.keys["later"]}
    assert iw.keys["amys"] not in shown and iw.keys["planned"] not in shown


def test_day_today_is_the_scheduled_ones_due_or_overdue_and_not_tomorrows(
    iw: IW, htmlkit: Any
) -> None:
    doc = htmlkit.parse(iw.world.web("bob").client.get(PAGE, params={"day": "today"}).text)
    shown = {r.get("data-number") for r in doc.log_rows()}
    assert iw.keys["yesterday"] in shown, "yesterday's undone inspection is lost"
    assert iw.keys["due"] in shown and iw.keys["amys"] in shown
    assert iw.keys["later"] not in shown and iw.keys["planned"] not in shown
    assert iw.keys["restricted"] not in shown  # a restricted one is not among bob's rows


def test_mine_and_today_together(iw: IW, htmlkit: Any) -> None:
    web = iw.world.web("bob").client
    doc = htmlkit.parse(web.get(PAGE, params={"mine": "true", "day": "today"}).text)
    shown = {r.get("data-number") for r in doc.log_rows()}
    assert shown == {iw.keys["yesterday"], iw.keys["due"]}
    assert shown == listed_keys(iw.world, "bob", mine=True, today=iw.today.isoformat())


def test_a_row_of_a_filtered_page_opens_with_the_count_of_that_page(iw: IW, htmlkit: Any) -> None:
    web = iw.world.web("bob").client
    page = web.get(PAGE, params={"mine": "true", "day": "today", "state": "x&y"})
    doc = htmlkit.parse(page.text)
    for row in doc.log_rows():
        url = row.get("hx-get")
        assert url.endswith("?mine=true&day=today"), url  # no value that was only typed
        opened = htmlkit.parse(web.get(url).text)
        assert opened.status() == doc.status()
    hidden = {i.get("name"): i.get("value") for i in doc.by_id("log-filter").find_all("input")}
    assert hidden == {"q": "", "mine": "true", "day": "today"}


def test_the_day_filter_ignores_the_state_of_the_page(iw: IW, htmlkit: Any) -> None:
    web = iw.world.web("bob").client
    doc = htmlkit.parse(web.get(PAGE, params={"day": "today", "state": "Planned"}).text)
    assert iw.keys["planned"] not in [r.get("data-number") for r in doc.log_rows()]
    assert iw.keys["due"] in [r.get("data-number") for r in doc.log_rows()]


def test_listed_passes_the_actor_only_for_mine_and_the_day_keeps_the_due(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []

    def row(key: str, scheduled: str | None, state: str = "Scheduled") -> InspectionRow:
        return InspectionRow(
            id=key, key=key, title=key, subject_key=None, for_key=None, state=state,
            point="hold", area=None, planned_on=None, scheduled_for=scheduled,
            inspector="user:amy", result=None, done_on=None, punch_count=0,
        )  # fmt: skip

    rows = [
        row("OVERDUE", "2000-01-01"), row("TODAY", "2026-01-02"), row("LATER", "2999-01-01"),
        row("NODAY", None),
    ]  # fmt: skip

    class Fake:
        def list_inspections(self, project: str, **kw: Any) -> InspectionPage:
            calls.append(kw)
            return InspectionPage(rows=rows, total=len(rows))

    got, cut = listed(
        Fake(), "P123", actor="user:amy", mine=True, today="2026-01-02"
    )  # fmt: skip
    assert [r.key for r in got] == ["OVERDUE", "TODAY"] and cut is False
    assert calls == [{"state": "Scheduled", "inspector": "user:amy", "limit": 500}]
    listed(Fake(), "P123", actor="user:amy", mine=False, today=None, state="Planned")
    assert calls[-1] == {"state": "Planned", "inspector": None, "limit": 500}


def test_a_cut_list_says_so_in_the_status_line(
    iw: IW, monkeypatch: pytest.MonkeyPatch, htmlkit: Any
) -> None:
    real = WebReadClient.list_inspections

    def more_than_the_limit(self: Any, project: str, **kw: Any) -> InspectionPage:
        page = real(self, project, **kw)
        return InspectionPage(rows=page.rows, total=len(page.rows) + 1)

    monkeypatch.setattr(WebReadClient, "list_inspections", more_than_the_limit)
    status = htmlkit.parse(iw.world.web("bob").client.get(PAGE).text).status()
    assert status.endswith(" · first 500 shown"), status
    due = iw.world.web("bob").client.get(PAGE, params={"day": "today"})
    status = htmlkit.parse(due.text).status()
    assert status.endswith(" · more than 500 scheduled, some due may be missing"), status


def test_a_filled_page_and_panel_hold_nothing_technical_for_a_plain_reader(
    iw: IW, htmlkit: Any
) -> None:
    bob = iw.world.web("bob").client
    labels = labels_for(iw.world, "bob")
    for path in (PAGE, f"{PAGE}/panel/{iw.keys['due']}"):
        plain = bob.get(path)
        assert iw.keys["due"] in plain.text
        for answer in (plain, bob.get(path, params={"mode": "technical"})):
            text = htmlkit.parse(answer.text).visible_text()
            assert present.find_technical(text, labels) == [], path
            assert iw.ids["due"] not in text and "user:" not in text, path


def test_the_panel_is_the_inspection_page_as_html(iw: IW, htmlkit: Any) -> None:
    world = iw.world
    detail = world.reads("bob").get_inspection("P123", iw.keys["due"])
    page = present.inspection_text.inspection_page(
        detail, labels_for(world, "bob"), technical=False, panel=True
    )
    panel = world.web("bob").client.get(f"{PAGE}/panel/{iw.keys['due']}")
    assert panel.status_code == 200
    got = htmlkit.parse(panel.text)
    assert got.pre() == ""  # no terminal text: the page is HTML
    root = got.by_id("log-panel") or got.root
    assert htmlkit.missing_facts(root, page) == []
    assert [h.text() for h in root.find_all("h3")] == [sec.heading for sec in page.sections]
    for region in ("log-crumb", "log-actions", "log-status"):
        node = got.by_id(region)
        assert node is not None and node.get("hx-swap-oob") == "true", region


def test_record_result_is_offered_only_where_the_server_offers_it(iw: IW, htmlkit: Any) -> None:
    world = iw.world
    offers: list[tuple[str, str]] = []
    for reader in ("bob", "ctl", "boss", "amy"):
        for name in ("due", "planned"):
            key = iw.keys[name]
            detail = world.reads(reader).get_inspection("P123", key)
            offered = RECORD_OFFER in {a.command for a in detail.actions or []}
            if offered:
                offers.append((reader, name))
            panel = world.web(reader).client.get(f"{PAGE}/panel/{key}")
            doc = htmlkit.parse(panel.text)
            wanted = f"/web/forms/for/{key}?project=P123"
            # in the action bar, next to Open, and nowhere else (the panel scrolls)
            found = [a for a in doc.root.find_all("a") if a.get("href") == wanted]
            assert len(found) == int(offered), (reader, name)
            assert all(a.within("log-actions") for a in found), (reader, name)
            assert ("Record result" in panel.text) is offered, (reader, name)
    assert offers, "no reader is offered a result: the link test would prove nothing"


def test_no_new_button_on_the_page(iw: IW) -> None:
    for reader in ("bob", "boss"):
        assert "data-new" not in iw.world.web(reader).client.get(PAGE).text


def test_a_restricted_inspection_is_absent_from_rows_summary_and_panel_for_who_may_not(
    iw: IW, htmlkit: Any
) -> None:
    world = iw.world
    for reader in ("bob", "boss"):
        web = world.web(reader).client
        unknown = web.get(f"{PAGE}/panel/P123-INS-9999")
        assert unknown.status_code == 404
        page = web.get(PAGE)
        doc = htmlkit.parse(page.text)
        shown = [r.get("data-number") for r in doc.log_rows()]
        assert iw.keys["restricted"] not in shown, reader
        assert RESTRICTED not in page.text, reader
        assert doc.status().startswith(f"{len(shown)} inspection"), reader
        panel = web.get(f"{PAGE}/panel/{iw.keys['restricted']}")
        assert panel.status_code == 404 and panel.content == unknown.content, reader


@pytest.mark.parametrize("reader", ["ctl", "amy"])
def test_a_restricted_inspection_is_present_for_who_may_read_it(
    iw: IW, htmlkit: Any, reader: str
) -> None:
    web = iw.world.web(reader).client
    doc = htmlkit.parse(web.get(PAGE).text)
    assert iw.keys["restricted"] in [r.get("data-number") for r in doc.log_rows()]
    panel = web.get(f"{PAGE}/panel/{iw.keys['restricted']}")
    assert panel.status_code == 200 and RESTRICTED in panel.text


def test_the_agent_is_401_and_no_cookie_is_the_sign_in_redirect(iw: IW) -> None:
    assert iw.world.web("bot").client.get(PAGE).status_code == 401
    answer = iw.world.client().get(PAGE)
    assert answer.status_code == 303 and answer.headers["location"].startswith("/web/sign-in")


def test_no_quality_view_is_the_one_404_page_on_page_and_panel(
    iw: IW, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = iw.world
    refuse_the_word(monkeypatch, BOB, "quality.view")
    bob = world.web("bob").client
    unknown = bob.get("/web/nowhere")
    page = bob.get(PAGE)
    assert page.status_code == 404 and page.content == unknown.content
    panel = bob.get(f"{PAGE}/panel/{iw.keys['due']}")
    assert panel.status_code == 404 and panel.content == unknown.content


@pytest.mark.parametrize("name", ["bad%20project", "x" * 80])
def test_a_bad_project_name_is_the_404_page(iw: IW, name: str) -> None:
    bob = iw.world.web("bob").client
    assert bob.get(f"/web/p/{name}/inspections").content == bob.get("/web/nowhere").content
