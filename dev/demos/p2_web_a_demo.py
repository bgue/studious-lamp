"""Driver for dev/demos/P2-WEB-A.sh: demo clauses 1, 2, 3, 4, 6, 7 of P2-WEB (ticket A-S6).

The web of the running ``tl serve`` at TL_DEMO_URL, driven as a browser drives it: a sign-in
cookie, the CSRF token of the last page, and each form posted with the hidden fields the page
showed. Records are made by the JSON API as roster people; the ledger in TL_DB is read to pick
seed records and to prove what was written. The driver never imports ``dev.seed``.

Mode: a clause number. Each call prints ``ok <what>`` lines and a final ``RESULT <line>``. A miss
prints ``FAIL <what>`` to stderr and exits 1. Every clause builds what it needs, so it runs alone.
No calendar date is fixed here: "today" is the site's day when the driver runs.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target
from tl_core import sitetime

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import Web, check, ok  # noqa: E402
from p2_rt1_world import Api  # noqa: E402

PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
# roster people of the seed
CLEARED = "ipetrov"  # document controller, permits superuser: the permit authority
PLAIN = "cbrooks"  # a foreman: no clearance for restricted records
INSPECTOR = "hsato"
ENGINEER = "lhartmann"  # permits superuser
FOREMAN = "pnair"  # asks for the driver's permit; assignee of the seed traveler
VIEWER = "gwhitfield"  # reads every module, may change nothing
PUBLIC_TITLE = "A demo inspection for today"
HIDDEN_TITLE = "A demo inspection on a restricted document"
LATER_TITLE = "A demo inspection for tomorrow"
OTHERS_TITLE = "A demo inspection of another inspector"
PERMIT_WORK = "A demo permit: fit the pipe supports"
BAD_NEXT = ("//x", "https://x", "/web/../x", "/api/x")

FORM = re.compile(r"<form\b([^>]*)>(.*?)</form>", re.S)
TAG = re.compile(r"<(input|button|textarea|select)\b([^>]*)>", re.S)
ATTR = re.compile(r'([A-Za-z_:][-A-Za-z0-9_:.]*)(?:="([^"]*)")?')
ROW = re.compile(r'<tr data-number="([^"]*)"')


def attrs(raw: str) -> dict[str, str]:
    return {name: html.unescape(value) for name, value in ATTR.findall(raw)}


def visible(page: str) -> str:
    """The text a person reads: no tags, one space between words."""
    body = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


def links(page: str) -> list[tuple[str, str]]:
    """The ``(href, text)`` of every link of a page."""
    found = re.findall(r"<a\b([^>]*)>(.*?)</a>", page, re.S)
    return [(attrs(a).get("href", ""), visible(inner)) for a, inner in found]


def forms_of(page: str) -> list[tuple[dict[str, str], list[tuple[str, str]], str]]:
    """Each form: its attributes, the hidden fields it shows, and its inner markup."""
    found: list[tuple[dict[str, str], list[tuple[str, str]], str]] = []
    for head, inner in FORM.findall(page):
        hidden = []
        for kind, raw in TAG.findall(inner):
            field = attrs(raw)
            if kind == "input" and field.get("type") == "hidden":
                hidden.append((field["name"], field.get("value", "")))
        found.append((attrs(head), hidden, inner))
    return found


def form_to(page: str, action: str, what: str) -> tuple[str, list[tuple[str, str]], str]:
    """The one form of a page whose action path is ``action`` (its query is kept)."""
    for head, hidden, inner in forms_of(page):
        if head.get("action", "").split("?")[0] == action:
            return head["action"], hidden, inner
    check(False, f"{what}: no form posts to {action}")
    raise AssertionError


def with_value(fields: list[tuple[str, str]], name: str, value: str) -> list[tuple[str, str]]:
    return [(n, value if n == name else v) for n, v in fields]


def buttons(page: str) -> dict[str, dict[str, str]]:
    """The action buttons of a page, by command."""
    found = (attrs(raw) for raw in re.findall(r"<button\b([^>]*)>", page))
    return {b["data-command"]: b for b in found if "data-command" in b}


@dataclass(frozen=True)
class Made:
    """An inspection the driver made: its record id and key."""

    id: str
    key: str


class World:
    def __init__(self) -> None:
        self.backend = open_backend(as_target(os.environ["TL_DB"]))
        self.url = os.environ["TL_DEMO_URL"]
        self.password = os.environ["P2_WEB_A_PASSWORD"]
        self._apis: dict[str, Api] = {}
        with self.backend(True) as uow:
            self.zone = sitetime.zone_of(uow.conn(), SCOPE)

    def close(self) -> None:
        self.backend.close()

    def rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        with self.backend(True) as uow:
            return [dict(r._mapping) for r in uow.conn().execute(text(sql), params).all()]

    def scalar(self, sql: str, **params: Any) -> Any:
        found = self.rows(sql, **params)
        check(bool(found), f"no row for {sql} {params}")
        return next(iter(found[0].values()))

    def events(self) -> int:
        return int(self.scalar("SELECT COUNT(*) AS n FROM events"))

    def today(self) -> str:
        return datetime.now(self.zone).date().isoformat()

    def shift_day(self) -> str:
        """The day the shift that holds now began on the site (shifts start 06:00)."""
        return (datetime.now(self.zone) - timedelta(hours=6)).date().isoformat()

    def tomorrow(self) -> str:
        return (datetime.now(self.zone).date() + timedelta(days=1)).isoformat()

    def api(self, who: str) -> Api:
        if who not in self._apis:
            body = json.dumps({"username": who, "password": self.password}).encode()
            status, got = Api(self.url, "").raw("POST", "/auth/sign-in", body, "application/json")
            check(status == 200 and isinstance(got, dict), f"the {who} API sign-in: {status}")
            self._apis[who] = Api(self.url, got["token"])
        return self._apis[who]

    def read(self, who: str, path: str, **query: Any) -> Any:
        status, got = self.api(who).get(path, **query)
        check(status == 200, f"GET {path} as {who}: {status} {got}")
        return got

    def web(self, who: str) -> Web:
        web = Web(self.url)
        web.sign_in(who, self.password)
        return web

    # --- records ------------------------------------------------------------------------------

    def titled(self, record_type: str, title: str) -> Made | None:
        found = self.rows(
            "SELECT id, key FROM cur_core_record WHERE type = :t AND title = :v AND scope = :s",
            t=record_type,
            v=title,
            s=SCOPE,
        )
        return Made(str(found[0]["id"]), str(found[0]["key"])) if found else None

    def restricted_document(self) -> tuple[str, str]:
        """The id and key of a seed document the driver restricts (the same one every time)."""
        found = self.rows(
            "SELECT id, key FROM cur_core_record WHERE type = 'documents.Document' "
            "AND scope = :s AND NOT voided ORDER BY key DESC LIMIT 1",
            s=SCOPE,
        )
        check(bool(found), "the seed holds no document")
        return str(found[0]["id"]), str(found[0]["key"])

    def checklist(self) -> tuple[str, list[dict[str, Any]]]:
        """The first Published checklist of the seed: its id and its questions."""
        found = self.rows(
            "SELECT c.id AS id, c.questions_json AS q FROM cur_quality_checklist c "
            "JOIN cur_core_record r ON r.id = c.id "
            "WHERE r.status = 'Published' AND r.scope = :s ORDER BY r.key LIMIT 1",
            s=SCOPE,
        )
        check(bool(found), "the seed holds no published checklist")
        return str(found[0]["id"]), json.loads(found[0]["q"])

    def inspection(self, title: str, subject: str, day: str, inspector: str) -> Made:
        """Plan and schedule an inspection as ``hsato``, once per ledger."""
        found = self.titled("quality.Inspection", title)
        if found is not None:
            return found
        api = self.api(INSPECTOR)
        made = api.ok("PlanInspection", title=title, subject_id=subject, point="review")
        record = str(made["stream_id"])
        api.ok(
            "ScheduleInspection",
            inspection=record,
            checklist=self.checklist()[0],
            scheduled_for=day,
            inspector=f"user:{inspector}",
        )
        return Made(record, str(made["key"]))

    def inspections(self) -> dict[str, Made]:
        """The driver's four inspections: today's, a restricted one, tomorrow's, another's."""
        document, _ = self.restricted_document()
        subject = str(
            self.scalar(
                "SELECT id FROM cur_core_record WHERE type = 'awp.IWP' AND scope = :s "
                "ORDER BY key LIMIT 1",
                s=SCOPE,
            )
        )
        made = {
            "public": self.inspection(PUBLIC_TITLE, subject, self.today(), INSPECTOR),
            "hidden": self.inspection(HIDDEN_TITLE, document, self.today(), INSPECTOR),
            "later": self.inspection(LATER_TITLE, subject, self.tomorrow(), INSPECTOR),
            "others": self.inspection(OTHERS_TITLE, subject, self.today(), ENGINEER),
        }
        path = f"/quality/inspections/{made['hidden'].key}"
        status, _ = self.api(PLAIN).get(path, project=PROJECT)
        if status == 200:
            self.api(CLEARED).ok(
                "SetDocumentConfidentiality",
                stream_id=document,
                confidentiality="restricted",
                reason="demo",
            )
            status, _ = self.api(PLAIN).get(path, project=PROJECT)
        check(status == 404, f"the restricted inspection answers {status} for {PLAIN}, not 404")
        status, _ = self.api(CLEARED).get(path, project=PROJECT)
        check(status == 200, f"the restricted inspection answers {status} for {CLEARED}")
        ok("four inspections by the JSON API; one is on a document then restricted")
        return made


def page_of(web: Web, path: str, what: str) -> str:
    status, body = web.get(path)
    check(status == 200, f"{what}: GET {path} answered {status}, expected 200")
    return body.decode("utf-8", "replace")


# --- clause 1: the notice link ----------------------------------------------------------------


def sign_in_post(
    web: Web, fields: list[tuple[str, str]], who: str, password: str
) -> tuple[int, str]:
    """Post the sign-in form with the hidden fields it showed; the status and the Location."""
    body = urllib.parse.urlencode([*fields, ("username", who), ("password", password)]).encode()
    status, headers, _ = web.send(
        "POST", "/web/sign-in", body, "application/x-www-form-urlencoded", {"Origin": web.base}
    )
    return status, headers.get("location", "")


def sign_in_page(web: Web, query: str) -> tuple[str, list[tuple[str, str]]]:
    page = page_of(web, f"/web/sign-in{query}", "the sign-in page")
    _, hidden, _ = form_to(page, "/web/sign-in", "the sign-in page")
    return page, hidden


def clause_1(world: World) -> str:
    permit = str(
        world.scalar(
            "SELECT key FROM cur_core_record WHERE type = 'permits.Permit' AND scope = :s "
            "AND status = 'Active' ORDER BY key LIMIT 1",
            s=SCOPE,
        )
    )
    hidden = world.inspections()["hidden"]
    link = f"/web/p/{PROJECT}/records/{permit}"
    web = Web(world.url)
    status, headers, _ = web.send("GET", link)
    check(status == 303, f"signed out, the notice link answered {status}, expected 303")
    location = headers.get("location", "")
    parts = urllib.parse.urlsplit(location)
    check(
        parts.path == "/web/sign-in" and urllib.parse.parse_qs(parts.query).get("next") == [link],
        f"signed out, the notice link bounces to {location!r}, expected the sign-in page with "
        f"next={link}",
    )
    ok("signed out, the notice link bounces to the sign-in page with next")
    page, fields = sign_in_page(web, f"?{parts.query}")
    check(("next", link) in fields, "the sign-in form does not carry next")
    check(any(href == link for href, _ in links(page)), "the sign-in page holds no link to next")
    status, location = sign_in_post(web, fields, ENGINEER, world.password)
    check(status == 303 and location == link, f"sign-in went to {status} {location!r}, not {link}")
    status, headers, body = web.send("GET", link)
    if status == 303:
        status, headers, body = web.send("GET", headers.get("location", ""))
    check(status == 200, f"signed in, the notice link ends in {status}, expected the record")
    check(permit in body.decode("utf-8", "replace"), "the page is not the linked record")
    ok("the sign-in lands on the record")
    for bad in BAD_NEXT:
        other = Web(world.url)
        page, fields = sign_in_page(other, f"?next={urllib.parse.quote(bad, safe='')}")
        check(all(n != "next" for n, _ in fields), f"next={bad} is carried by the sign-in form")
        check(all(href != bad for href, _ in links(page)), f"next={bad} is linked")
        status, location = sign_in_post(other, [("next", bad)], ENGINEER, world.password)
        check(status == 303 and location == "/web/", f"next={bad}: sign-in went to {location!r}")
    ok("no other address is a next")
    unknown = hidden.key[:-4] + "9999"
    check(world.rows("SELECT 1 FROM cur_core_record WHERE key = :k", k=unknown) == [], "key exists")
    plain, cleared = world.web(PLAIN), world.web(CLEARED)
    status, _, _ = cleared.send("GET", f"/web/p/{PROJECT}/records/{hidden.key}")
    check(status in (200, 303), f"the restricted key answers {status} for a cleared reader")
    first = plain.get(f"/web/p/{PROJECT}/records/{hidden.key}")
    second = plain.get(f"/web/p/{PROJECT}/records/{unknown}")
    check(first[0] == 404 and second[0] == 404, f"statuses {first[0]}, {second[0]}, not 404")
    check(first[1] == second[1], "a hidden key and an unknown key answer different pages")
    ok("a hidden key and an unknown key answer the same 404")
    return "the notice link bounces with next and lands on the record; no open redirect"


# --- clause 2: today --------------------------------------------------------------------------


def entries(page: str) -> dict[str, tuple[str, list[int]]]:
    """The entries of the today list: path (with query) to (text, the numbers in it)."""
    found = re.search(r'<ul class="tl-today">(.*?)</ul>', page, re.S)
    check(found is not None, "the today page holds no tl-today list")
    assert found is not None
    out: dict[str, tuple[str, list[int]]] = {}
    for part in re.split(r"(?=<a\b)", found.group(1))[1:]:
        head = re.match(r"<a\b([^>]*)>", part)
        assert head is not None
        href = urllib.parse.urljoin(f"/web/p/{PROJECT}/today", attrs(head.group(1))["href"])
        label = visible(part)
        out[href] = (label, [int(n) for n in re.findall(r"\d+", label)])
    return out


def rows_on(page: str, path: str) -> int:
    if path.endswith("/my-work"):
        return len(re.findall(r'<section class="tl-assignment">', page))
    return len(ROW.findall(page))


def clause_2(world: World) -> str:
    world.inspections()
    base = f"/web/p/{PROJECT}"
    inspections = f"{base}/inspections?mine=true&day=today"
    permits = f"{base}/permits"
    counted = (
        inspections,
        permits,
        f"{base}/registers/scaffolds?list=due",
        f"{base}/registers/issues?list=open",
        f"{base}/my-work",
    )
    wanted = {INSPECTOR: (inspections, f"{base}/my-work"), ENGINEER: (permits, f"{base}/my-work")}
    for who in (INSPECTOR, ENGINEER):
        web = world.web(who)
        status, headers, _ = web.send("GET", "/web/")
        target = headers.get("location", "")
        check(
            status == 303 and target == f"{base}/today",
            f"/web/ answered {status} to {target!r}, expected {base}/today",
        )
        shown = entries(page_of(web, f"{base}/today", f"today for {who}"))
        for path in wanted.get(who, ()):
            check(path in shown, f"{who}: no entry links {path}")
        for path in counted:
            if path not in shown:
                continue
            label, numbers = shown[path]
            # the permits entry also says how many are Active, after the count of rows
            wanted_numbers = 2 if path == permits else 1
            check(len(numbers) == wanted_numbers, f"{who}: the entry {label!r} holds no count")
            rows = rows_on(page_of(web, path, f"{who} follows {label!r}"), path.split("?")[0])
            check(numbers[0] == rows, f"{who}: {label!r} counts {numbers[0]}, the page has {rows}")
            ok(f"{who}: {label!r} equals the rows of its page")
        if who == INSPECTOR:
            check(shown[inspections][1][0] >= 1, "today counts no inspection for the inspector")
        if who == ENGINEER:
            check(shown[permits][1][0] >= 1, "today counts no live permit")
    # Every account reads every module (module-roles.yaml), so no person of this world lacks
    # permits.view: the "no permits entry" leg cannot be driven over HTTP (tickets A-S1 tests).
    print("KNOWN LIMIT: no account lacks permits.view; the missing permits entry is not driven")
    return "/web/ lands on today; each count is the rows of the page it links"


# --- clause 3: the inspector ------------------------------------------------------------------


def listed_keys(world: World, who: str) -> set[str]:
    """Today's Scheduled inspections of ``who`` (overdue ones too), as the JSON API gives them."""
    got = world.read(
        who,
        "/quality/inspections",
        project=PROJECT,
        state="Scheduled",
        inspector=f"user:{who}",
        limit=500,
    )
    return {
        str(r["key"])
        for r in got["rows"]
        if r.get("scheduled_for") and str(r["scheduled_for"])[:10] <= world.today()
    }


def answers_for(world: World, page: str) -> list[dict[str, Any]]:
    """An accepting answer to every question of the form the page shows (what forms.js sends)."""
    block = re.search(r'<script type="application/json" id="form-model">(.*?)</script>', page, re.S)
    check(block is not None, "the fill page holds no form model")
    assert block is not None
    asked = [
        element
        for part in json.loads(block.group(1)).get("pages", [])
        for element in part.get("elements", [])
    ]
    check(bool(asked), "the form model holds no question")
    known = {q["id"]: q for q in world.checklist()[1]}
    answers = []
    for element in asked:
        question = known[element["name"]]
        value: Any = "yes"
        if question["kind"] == "number":
            value = (float(question["min"]) + float(question["max"])) / 2
        elif question["kind"] == "choice":
            value = question["choices"][0]
        elif question["kind"] != "yes_no_na":
            value = "As found"
        answers.append({"q": question["id"], "value": value, "note": None})
    return answers


def clause_3(world: World) -> str:
    made = world.inspections()
    public, hidden = made["public"], made["hidden"]
    base = f"/web/p/{PROJECT}/inspections"
    web = world.web(INSPECTOR)
    page = page_of(web, f"{base}?mine=true&day=today", "the inspector's list for today")
    keys, expected = set(ROW.findall(page)), listed_keys(world, INSPECTOR)
    check(public.key in expected, "today's inspection is not in the JSON list")
    check(keys == expected, f"mine and today shows {sorted(keys)}, expected {sorted(expected)}")
    ok("mine and today: today's and overdue ones only, not tomorrow's nor another's")
    cleared = page_of(world.web(CLEARED), f"{base}?day=today", "the cleared reader's list")
    check(hidden.key in ROW.findall(cleared), "a cleared reader has no restricted row")
    plain = page_of(world.web(PLAIN), f"{base}?day=today", "the plain reader's list")
    shown = ROW.findall(plain)
    check(public.key in shown, "the plain reader has no row for the public inspection")
    check(hidden.key not in plain and HIDDEN_TITLE not in plain, "the restricted one shows")
    total = re.search(r"\b(?:(\d+) of )?(\d+) inspections?\b", visible(plain))
    check(total is not None, "the list states no count")
    assert total is not None
    count = int(total.group(1) or total.group(2))
    check(count == len(shown), f"the list counts {count} for {len(shown)} rows")
    ok("the restricted inspection is absent from the plain reader's rows and count")
    panel = page_of(web, f"{base}/panel/{public.key}", "the panel of today's inspection")
    wanted = f"/web/forms/for/{public.key}?project={PROJECT}"
    check(any(h == wanted and t == "Record result" for h, t in links(panel)), "no Record result")
    fill = page_of(web, wanted, "Record result")
    action, fields, _ = form_to(fill, f"/web/forms/for/{public.key}/submit", "the fill page")
    answers = json.dumps(answers_for(world, fill))
    status, _, _ = web.post(action, with_value(fields, "answers_json", answers))
    check(status == 303, f"the result submit answered {status}, expected 303")
    detail = world.read(INSPECTOR, f"/quality/inspections/{public.key}", project=PROJECT)
    state = detail["row"]["state"]
    check(state == "Done", f"the inspection is {state}, not Done")
    ok("Record result: the form is sent and the inspection is Done")
    after = page_of(web, f"{base}?mine=true&day=today", "the list after the result")
    check(public.key not in ROW.findall(after), "the recorded inspection is still listed today")
    return "mine and today; a recorded result changes the state; restricted absent for plain"


# --- clause 4: permits ------------------------------------------------------------------------


def permit_detail(world: World, who: str, key: str) -> dict[str, Any]:
    return dict(world.read(who, f"/permits/{key}", project=PROJECT))


def permit_status(world: World, permit: str) -> str:
    return str(world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=permit))


def active_permit(world: World) -> Made:
    """The driver's permit: asked, approved and issued now, by the JSON API."""
    made = world.api(FOREMAN).ok(
        "RequestPermit",
        permit_kind="general",
        area="Pipe rack, bay 4",
        location_text="Pipe rack, bay 4",
        work_description=PERMIT_WORK,
        holder=f"user:{FOREMAN}",
        needed_from=world.shift_day(),  # before 06:00 the shift of today has not started
        needed_until=world.tomorrow(),
    )
    permit = str(made["stream_id"])
    world.api(CLEARED).ok("ApprovePermit", permit=permit)
    world.api(CLEARED).ok("IssuePermit", permit=permit, precautions=["jha_attached"])
    check(permit_status(world, permit) == "Active", "the driver's permit is not Active")
    return Made(permit, str(made["key"]))


def act_form(
    web: Web, panel: str, command: str, record: str
) -> tuple[str, list[tuple[str, str]], str]:
    """The question form of an offered action, as its button fetches it."""
    offered = buttons(panel)
    check(command in offered, f"the panel offers no {command}")
    asked = offered[command].get("hx-get", "")
    check(bool(asked), f"{command} asks nothing")
    fragment = page_of(web, asked, f"the {command} form")
    action = f"/web/p/{PROJECT}/records/{record}/do/{command}"
    return form_to(fragment, action, f"the {command} form")


def done(web: Web, action: str, fields: list[tuple[str, str]], what: str) -> None:
    status, _, body = web.post(action, fields)
    said = visible(body.decode("utf-8", "replace"))
    check(status == 200 and said.endswith(": done"), f"{what}: {status} {said[-200:]!r}")


def clause_4(world: World) -> str:
    got = world.read(ENGINEER, "/permits", project=PROJECT, state="Lapsed")
    check(bool(got["rows"]), "the seed holds no lapsed permit")
    lapsed = got["rows"][0]
    web = world.web(CLEARED)
    page = page_of(web, f"/web/p/{PROJECT}/records/{lapsed['id']}", "the lapsed permit's page")
    seen = visible(page)
    active = re.search(r"\bActive\b", seen) is not None
    check(not active, "the lapsed permit's record page says Active")
    check("Lapsed" in seen, "the lapsed permit's record page does not say Lapsed")
    ok("the lapsed permit's record page says Lapsed and never Active")

    permit = active_permit(world)
    board = f"/web/p/{PROJECT}/permits"
    page = page_of(web, board, "the permit page")
    check(permit.key in ROW.findall(page), "the issued permit is not among the live ones")
    check(re.search(r"as of \d{4}-\d\d-\d\d \d\d:\d\d", visible(page)) is not None, "no as of line")
    ok("the permit page shows the live permit with an as of line")
    panel_url = f"{board}/panel/{permit.key}"
    panel = page_of(web, panel_url, "the permit panel")
    action, fields, inner = act_form(web, panel, "SuspendPermit", permit.id)
    check('name="reason"' in inner, "the suspend form asks no reason")
    done(web, action, [*fields, ("reason", "Demo: the wind is above the limit")], "the suspend")
    check(permit_status(world, permit.id) == "Suspended", "the permit is not Suspended")
    ok("the authority suspends with a reason")

    panel = page_of(web, panel_url, "the panel of the suspended permit")
    old_action, old_fields, inner = act_form(web, panel, "ResumePermit", permit.id)
    check("Resume this permit?" in visible(inner), "the resume has no confirm step")
    check("version=" in old_action, "the resume form carries no version")
    api = world.api(CLEARED)
    api.ok("ResumePermit", permit=permit.id)
    api.ok("SuspendPermit", permit=permit.id, reason="Demo: a second, newer suspension")
    before = world.events()
    status, _, body = web.post(old_action, old_fields)
    said = visible(body.decode("utf-8", "replace"))
    check(
        status in (409, 422) and "! " in said,
        f"the stale resume was not refused ({status} {said!r})",
    )
    check(world.events() == before, "the refused resume wrote events")
    check(permit_status(world, permit.id) == "Suspended", "the stale resume lifted the suspension")
    ok("a Resume with the version of an earlier page is refused; the permit stays Suspended")

    viewer = world.web(VIEWER)
    for path in (panel_url, f"/web/p/{PROJECT}/records/{permit.id}"):
        page = page_of(viewer, path, "the reader without the word")
        check(
            not {"SuspendPermit", "ResumePermit"} & set(buttons(page)),
            f"{VIEWER} is offered a suspend or resume",
        )
    status, _, _ = viewer.post(old_action.split("?")[0] + "?version=1", old_fields)
    check(status != 200 and world.events() == before, f"{VIEWER}'s forged resume: {status}")
    ok("a person without the word is offered neither")

    panel = page_of(web, panel_url, "the panel for the fresh resume")
    action, fields, _ = act_form(web, panel, "ResumePermit", permit.id)
    done(web, action, fields, "the resume")
    check(permit_status(world, permit.id) == "Active", "the permit is not Active again")
    ok("the authority resumes after the confirm step")

    ids = [lapsed["id"], permit.id]
    for state in ("Requested", "Approved"):
        got = world.read(ENGINEER, "/permits", project=PROJECT, state=state)
        check(bool(got["rows"]), f"the seed holds no {state} permit")
        ids.append(got["rows"][0]["id"])
    forbidden = {"ApprovePermit", "IssuePermit", "RevalidatePermit"}
    for record in ids:
        page = page_of(web, f"/web/p/{PROJECT}/records/{record}", "a permit's record page")
        labels = re.findall(r"<button\b[^>]*>(.*?)</button>", page, re.S)
        check(not forbidden & set(buttons(page)), "a record page offers a controller act")
        check(
            not any(re.match(r"(Approve|Issue|Revalidate)\b", visible(b)) for b in labels),
            "a button reads Approve, Issue or Revalidate",
        )
    ok("nobody is offered Approve, Issue or Revalidate")
    return "lapsed reads Lapsed; suspend and resume with the shown version; a stale resume refused"


# --- clause 6: the feed -----------------------------------------------------------------------


def feed_ids(world: World, who: str) -> set[str]:
    got = world.read(who, "/feed", scope=SCOPE, limit=50)
    return {str(r) for item in got["items"] for r in item["record_ids"]}


def clause_6(world: World) -> str:
    made = world.inspections()
    public, hidden = made["public"], made["hidden"]
    plain_ids, cleared_ids = feed_ids(world, PLAIN), feed_ids(world, CLEARED)
    check(public.id in plain_ids, "the JSON feed has no card for the readable record")
    check(hidden.id in cleared_ids, "the JSON feed has no card for the restricted record")
    check(hidden.id not in plain_ids, "the JSON feed shows the restricted record to a plain reader")
    path = f"/web/p/{PROJECT}/feed"
    plain = page_of(world.web(PLAIN), path, "the plain reader's feed")
    cleared = page_of(world.web(CLEARED), path, "the cleared reader's feed")
    link = f"/web/p/{PROJECT}/records/"
    hrefs = {h for h, _ in links(plain)}
    check(link + public.id in hrefs, "the card of the readable record does not link to it")
    check(link + hidden.id in {h for h, _ in links(cleared)}, "no card of the restricted record")
    _, document = world.restricted_document()
    for marker in (hidden.id, hidden.key, HIDDEN_TITLE, document):
        check(marker not in plain, f"the plain reader's feed holds {marker}")
    ok("a card links to the readable record; none for the restricted one")
    return "the feed links a readable record and holds nothing of a restricted one"


# --- clause 7: the phone and site time --------------------------------------------------------


def labelled(page: str, path: str) -> None:
    found = re.search(r'<div id="log-table".*?<table>(.*?)</table>', page, re.S)
    check(found is not None, f"{path} shows no log table")
    assert found is not None
    table = found.group(1)
    names = [visible(n) for n in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    rows = re.findall(r"<tr data-number=[^>]*>(.*?)</tr>", table, re.S)
    check(bool(names) and bool(rows), f"{path} shows no rows")
    for row in rows:
        cells = [attrs(raw).get("data-label") for raw in re.findall(r"<td\b([^>]*)>", row)]
        check(cells == names, f"{path}: the cells are labelled {cells}, the heads are {names}")


def done_step(world: World) -> tuple[str, str]:
    """A traveler key and the ``done_at`` of a done step of it; ``pnair`` records one if none."""
    keys = world.rows(
        "SELECT r.key AS key, t.id AS id FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE r.scope = :s ORDER BY r.key",
        s=SCOPE,
    )
    check(bool(keys), "the seed holds no traveler")
    key, traveler = str(keys[0]["key"]), str(keys[0]["id"])
    path = f"/projects/{PROJECT}/travelers/{key}"

    def stamps() -> list[str]:
        got = world.read(FOREMAN, path)
        return [str(s["done_at"]) for s in got["steps"] if s.get("done_at")]

    if not stamps():
        world.api(FOREMAN).ok("RecordStep", traveler_id=traveler, step_key="formwork")
    found = stamps()
    check(bool(found), "no step of the traveler is done")
    return key, found[0]


def clause_7(world: World) -> str:
    world.inspections()
    web = world.web(ENGINEER)
    for log in ("rfis", "inspections?day=today", "permits"):
        path = f"/web/p/{PROJECT}/{log}"
        labelled(page_of(web, path, "a log page"), path)
    ok("every log cell carries the data-label of its column")
    key, stamp = done_step(world)
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    moment = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    wall = moment.astimezone(world.zone).strftime("%Y-%m-%d %H:%M")
    seen = visible(page_of(web, f"/web/p/{PROJECT}/travelers/{key}", "the traveler page"))
    check(f"done {wall}" in seen, f"the traveler page does not say 'done {wall}' (site time)")
    check(stamp not in seen, "the traveler page prints the raw instant")
    ok("the traveler page shows site time")
    return "log cells are labelled; the traveler page shows site time"


CLAUSES: dict[str, Callable[[World], str]] = {
    "1": clause_1,
    "2": clause_2,
    "3": clause_3,
    "4": clause_4,
    "6": clause_6,
    "7": clause_7,
}


def main() -> None:
    run = CLAUSES[sys.argv[1]]
    world = World()
    try:
        print(f"RESULT {run(world)}", flush=True)
    finally:
        world.close()


if __name__ == "__main__":
    main()
