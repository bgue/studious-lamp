"""Driver for dev/demos/P2-WEB-B.sh: the eight demo clauses of P2-WEB increment B (ticket B-S1).

The web of the running ``tl serve`` at TL_DEMO_URL, driven as a browser drives it (the helpers of
``p2_web_a_demo``): a sign-in cookie, and each week act posted with the hidden fields of the form
the page links. What the seed lacks is made by the JSON API as roster people; the two proposals of
clause 1 are filed by an agent token through the MCP server on stdio. The ledger in TL_DB is read
to pick seed records and to prove what was written. The driver never imports ``dev.seed``.

Mode: a clause number. Each call prints ``ok <what>`` lines and a final ``RESULT <line>``. A miss
prints ``FAIL <what>`` to stderr and exits 1. Every clause builds what it needs, so it runs alone.
"Today" and every week are worked out from the clock and the ledger, never fixed here.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.parse
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import Web, check, ok  # noqa: E402
from p2_web_a_demo import (  # noqa: E402
    PROJECT,
    SCOPE,
    World,
    attrs,
    forms_of,
    links,
    page_of,
    visible,
    with_value,
)

BASE = f"/web/p/{PROJECT}"
# roster people of the seed
CONTROLLER = "ipetrov"  # document controller: cleared for restricted and commercial records
PLAIN = "cbrooks"  # a foreman: awp user, no clearance
OTHER_PLAIN = "odoyle"  # a plain user who wrote none of the seed forms
ENGINEER = "lhartmann"  # awp superuser
CLOSER = "mokafor"  # the administrator: the word that closes a week
AGENT = "webb-triage"
NOTE_SUMMARY = "B demo: file a note for the weekly meeting"
LINK_SUMMARY = "B demo: link the restricted drawing"
SUBJECT = "B demo: an early warning for the client"
ESTIMATE, ASSESSED = "12500.00", "9000.00"
SENT_ANSWER = "Working at height"  # the topic of the seed's first toolbox talk
HOURS = "16"
EMPTY = "—"
OFFICE = {
    "proposals": "Proposals",
    "weeks": "Weekly plans",
    "look-ahead": "Look-ahead",
    "commercial": "Commercial register",
    "submissions": "Form submissions",
    "tags": "Tags",
}


# --- reading a log page -----------------------------------------------------------------------


def between(page: str, start: str, end: str) -> str:
    """The markup of the region with id ``start``, up to the one with id ``end``."""
    found = re.search(rf'id="{start}"(.*?)id="{end}"', page, re.S)
    check(found is not None, f"the page holds no region {start} before {end}")
    assert found is not None
    return found.group(1)


def panel_of(page: str) -> str:
    return visible("<div " + between(page, "log-panel", "log-actions") + ">")


def action_bar(page: str) -> str:
    return between(page, "log-actions", "log-keys")


def status_of(page: str) -> str:
    found = re.search(r'<div id="log-status"[^>]*>(.*?)</div>', page, re.S)
    check(found is not None, "the page holds no status line")
    assert found is not None
    return visible(found.group(1))


def rows_of(page: str) -> dict[str, dict[str, str]]:
    """Each row of the log: its number to its cells by column name, and ``@open``."""
    rows: dict[str, dict[str, str]] = {}
    for head, inner in re.findall(r"<tr (data-number=[^>]*)>(.*?)</tr>", page, re.S):
        field = attrs(head)
        cells = {
            attrs(raw)["data-label"]: visible(text)
            for raw, text in re.findall(r"<td\b([^>]*)>(.*?)</td>", inner, re.S)
        }
        rows[field["data-number"]] = {**cells, "@open": field.get("data-open", "")}
    return rows


def no_act_controls(page: str, what: str) -> None:
    """The log offers no button in its panel or action bar and posts no form."""
    for region in (between(page, "log-panel", "log-actions"), action_bar(page)):
        check("<button" not in region, f"{what}: a button in the panel or the action bar")
    posts = [
        head.get("action", "")
        for head, _, _ in forms_of(page)
        if head.get("method", "").lower() == "post" and "sign-out" not in head.get("action", "")
    ]
    check(not posts, f"{what}: forms that post: {posts}")
    words = [visible(inner) for inner in re.findall(r"<button\b[^>]*>(.*?)</button>", page, re.S)]
    check(
        not [w for w in words if w.startswith(("Accept", "Reject"))],
        f"{what}: a button reads Accept or Reject: {words}",
    )


def panel_404(web: Web, log: str, hidden: str, unknown: str, what: str) -> None:
    """The panel of ``hidden`` is the same 404 as the panel of a number that never existed."""
    path = f"{BASE}/{log}/panel/"
    first = web.send("GET", path + urllib.parse.quote(hidden, safe="/"))
    second = web.send("GET", path + urllib.parse.quote(unknown, safe="/"))
    check(
        first[0] == 404 and second[0] == 404,
        f"{what}: panel statuses {first[0]} (hidden) and {second[0]} (unknown), not 404",
    )
    check(first[2] == second[2], f"{what}: a hidden and an unknown panel answer differently")


def counted(page: str, noun: str, what: str) -> None:
    """The status line counts exactly the rows shown."""
    shown = len(rows_of(page))
    found = re.search(rf"\b(\d+) {noun}", status_of(page))
    check(found is not None, f"{what}: the status {status_of(page)!r} counts no {noun}")
    assert found is not None
    check(int(found.group(1)) == shown, f"{what}: status {status_of(page)!r} for {shown} rows")


# --- clause 1: proposals ----------------------------------------------------------------------


def agent_token(world: World) -> str:
    """An agent account with an explicit module grant on the project, and its token."""
    admin = world.api(CLOSER)

    def post(path: str, body: dict[str, Any]) -> Any:
        status, got = admin.raw("POST", path, json.dumps(body).encode(), "application/json")
        check(status == 201, f"POST {path}: {status} {got}")
        return got

    account = post(
        "/admin/accounts",
        {"username": AGENT, "display_name": "Demo triage agent", "kind": "agent"},
    )["account_id"]
    grant = {
        "project": SCOPE,
        "module": "*",
        "role": "user",
        "reason": "demo agent files proposals",
    }
    post(f"/admin/accounts/{account}/module-roles", grant)
    return str(post("/admin/tokens", {"account_id": account, "label": "webb demo"})["token"])


def file_proposals(token: str, calls: list[tuple[str, dict[str, Any]]]) -> None:
    """Call each tool on ``python -m tl_mcp`` with the agent token: each files one proposal."""
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "tl_mcp"],
        env={**os.environ, "TL_AGENT_TOKEN": token},
    )

    async def run() -> None:
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            for tool, arguments in calls:
                result = await session.call_tool(tool, arguments)
                said = " ".join(getattr(c, "text", "") for c in result.content)
                check(not result.is_error, f"MCP {tool}: {said}")

    anyio.run(run)


def clause_1(world: World) -> str:
    controller, plain = world.api(CONTROLLER), world.api(PLAIN)
    document = next(
        (
            row
            for row in world.rows(
                "SELECT id, key FROM cur_core_record WHERE type = 'documents.Document' "
                "AND scope = :s AND NOT voided ORDER BY key DESC LIMIT 20",
                s=SCOPE,
            )
            if plain.get(f"/records/{row['id']}", scope=SCOPE)[0] == 200
        ),
        None,
    )
    check(document is not None, "the seed holds no document the plain reader reads")
    assert document is not None
    iwp = str(
        world.scalar(
            "SELECT id FROM cur_core_record WHERE type = 'awp.IWP' AND scope = :s "
            "ORDER BY key LIMIT 1",
            s=SCOPE,
        )
    )
    secret = f"{LINK_SUMMARY} {document['key']}"
    file_proposals(
        agent_token(world),
        [
            ("create_record", {"scope": SCOPE, "title": "Demo note", "summary": NOTE_SUMMARY}),
            (
                "link_records",
                {
                    "from_record": str(document["id"]),
                    "to_record": iwp,
                    "scope": SCOPE,
                    "relation": "references",
                    "summary": secret,
                },
            ),
        ],
    )
    ok("an agent token filed two proposals through the MCP server")

    queue = world.read(CONTROLLER, "/proposals", scope=SCOPE, limit=500)

    def filed(said: str) -> tuple[str, str]:
        """The number and full summary of the proposal whose summary ends in the agent's words."""
        found = [p for p in queue if str(p["summary"]).endswith(said)]
        check(len(found) == 1, f"the queue lists {[p['summary'] for p in queue]}")
        return f"P{found[0]['seq']}", str(found[0]["summary"])

    (public, summary), (hidden, _) = filed(NOTE_SUMMARY), filed(secret)
    web = world.web(PLAIN)
    before = page_of(web, f"{BASE}/proposals", "the plain reader's proposals, before")
    check(hidden in rows_of(before), "before the restriction the plain reader has no such row")
    status, got = controller.command(
        "SetDocumentConfidentiality",
        stream_id=str(document["id"]),
        confidentiality="restricted",
        reason="demo",
    )
    check(status == 200, f"restricting the document: {status} {got}")
    check(plain.get(f"/records/{document['id']}", scope=SCOPE)[0] == 404, "still readable")

    page = page_of(web, f"{BASE}/proposals?sel={public}", "the plain reader's proposals")
    rows = rows_of(page)
    check(public in rows, f"the public proposal {public} is not listed: {sorted(rows)}")
    check(rows[public].get("Summary") == summary, f"the row reads {rows[public]}")
    check(f"{public} · {summary}" in panel_of(page), f"the panel reads {panel_of(page)!r}")
    no_act_controls(page, "the plain reader's proposals")
    ok("the agent's proposal is listed with its summary and no Accept or Reject")
    check(hidden not in rows, f"the restricted proposal {hidden} is a row of the plain reader")
    check(LINK_SUMMARY not in page and str(document["key"]) not in page, "the page tells of it")
    counted(page, "proposals", "the plain reader's proposals")
    check(len(rows) == len(rows_of(before)) - 1, "the count does not drop with the restriction")
    panel_404(web, "proposals", hidden, "P999999", "the restricted proposal")
    ok("the proposal on a restricted record is in no row, no count and no panel of a plain reader")
    cleared = page_of(world.web(CONTROLLER), f"{BASE}/proposals?sel={hidden}", "the controller's")
    check(public in rows_of(cleared) and hidden in rows_of(cleared), "a cleared reader misses one")
    no_act_controls(cleared, "the cleared reader's proposals")
    ok("a cleared reader sees both, also without a button")
    return "agent proposals listed read only; the restricted one is absent for a plain reader"


# --- the week world (clauses 2 and 7) ---------------------------------------------------------


def open_week(world: World) -> tuple[str, str]:
    """A new plan for the site's week, or the first free one after the ledger's latest; its week
    text and record id."""
    today = date.fromisoformat(world.today())
    monday = today - timedelta(days=today.weekday())
    latest = world.scalar(
        "SELECT MAX(week_start) AS w FROM cur_awp_weekly_plan WHERE scope = :s", s=SCOPE
    )
    if latest is not None:
        monday = max(monday, date.fromisoformat(str(latest)[:10]) + timedelta(days=7))
    made = world.api(PLAIN).ok("OpenWeeklyPlan", week_start=monday.isoformat())
    year, number, _ = monday.isocalendar()
    return f"{year}-W{number:02d}", str(made["stream_id"])


def issued_iwps(world: World) -> list[str]:
    found = world.rows(
        "SELECT key FROM cur_core_record WHERE type = 'awp.IWP' AND scope = :s "
        "AND status = 'Issued' ORDER BY key LIMIT 2",
        s=SCOPE,
    )
    check(len(found) == 2, "the seed holds fewer than two Issued IWPs")
    return [str(r["key"]) for r in found]


def week_page(web: Web, week: str) -> str:
    return page_of(web, f"{BASE}/weeks?sel={week}", f"the weeks page at {week}")


def week_buttons(page: str) -> dict[str, str]:
    """The buttons of the action bar by label, to the address of the form each one opens."""
    found: dict[str, str] = {}
    for head, inner in re.findall(r"<button\b([^>]*)>(.*?)</button>", action_bar(page), re.S):
        label = visible(re.sub(r"<kbd>.*?</kbd>", "", inner, flags=re.S))
        found[label] = attrs(head).get("hx-get", "")
    return found


def week_form(web: Web, week: str, label: str) -> tuple[str, list[tuple[str, str]], str]:
    """The form the button ``label`` of the week opens: its address, hidden fields and markup."""
    offered = week_buttons(week_page(web, week))
    check(label in offered, f"no {label!r} button for {week}: {sorted(offered)}")
    body = page_of(web, offered[label], f"the {label} form")
    forms = forms_of(body)
    check(len(forms) == 1, f"the {label} form answer holds {len(forms)} forms")
    head, hidden, inner = forms[0]
    return head["action"], hidden, inner


def options(markup: str, name: str) -> list[str]:
    """The values a picker of the form offers (the blank one left out)."""
    found = re.search(rf'<select\b[^>]*\bname="{name}"[^>]*>(.*?)</select>', markup, re.S)
    check(found is not None, f"the form asks no {name}")
    assert found is not None
    return [v for v in re.findall(r'<option value="([^"]*)"', found.group(1)) if v]


def act(web: Web, week: str, label: str, **asked: str) -> None:
    """Open the form of ``label``, choose what it asks, post it as shown; it must be done."""
    action, hidden, markup = week_form(web, week, label)
    for name in ("iwp", "reason"):
        if name in asked:
            check(asked[name] in options(markup, name), f"{label}: {asked[name]!r} is not offered")
    status, _, body = web.post(action, [*hidden, *asked.items()])
    said = visible(body.decode("utf-8", "replace"))
    check(status == 200 and "done" in said.lower(), f"{label} of {week}: {status} {said!r}")


def commit_two(world: World, web: Web, week: str) -> list[str]:
    keys = issued_iwps(world)
    for key in keys:
        act(web, week, "Commit", iwp=key, hours=HOURS)
    return keys


def clause_2(world: World) -> str:
    week, _ = open_week(world)
    web = world.web(PLAIN)
    keys = commit_two(world, web, week)
    ok(f"{week} opened; two Issued IWPs committed by a plain user through the web form")
    page = week_page(web, week)
    rows = rows_of(page)
    check(week in rows, f"the open week is not listed: {sorted(rows)}")
    check(rows[week].get("State") == "Committed", f"the open week reads {rows[week]}")
    check(rows[week].get("PPC") == EMPTY, f"the open week has a PPC: {rows[week]}")
    panel = panel_of(page)
    check(f"{week} · Committed · 2 commitments · PPC {EMPTY}" in panel, f"panel: {panel!r}")
    check(all(key in panel for key in keys), f"the panel misses a commitment: {panel!r}")
    ok("the weeks page shows the open week and its two commitments")
    closed = world.rows(
        "SELECT week, ppc FROM cur_awp_weekly_plan WHERE scope = :s AND ppc IS NOT NULL "
        "ORDER BY week DESC LIMIT 1",
        s=SCOPE,
    )
    check(bool(closed), "the seed holds no closed week")
    old, ppc = str(closed[0]["week"]), f"{closed[0]['ppc']}%"
    check(rows.get(old, {}).get("PPC") == ppc, f"{old} reads {rows.get(old)}, expected PPC {ppc}")
    ok(f"the closed week {old} shows PPC {ppc}")
    return "the weeks page shows the open week, its commitments and PPC"


# --- clause 3: commercial ---------------------------------------------------------------------


def commercial_item(world: World) -> str:
    """Raise, issue and assess an early warning as the document controller; its number."""
    api = world.api(CONTROLLER)
    party = str(
        world.scalar(
            "SELECT p.id FROM cur_correspondence_party p JOIN cur_core_record r ON r.id = p.id "
            "WHERE r.key = 'CLIENT' AND p.scope = :s",
            s=SCOPE,
        )
    )
    made = api.ok(
        "RaiseCommercial",
        subtype="early_warning",
        subject=SUBJECT,
        body="The client's late drawing may move the tie-in.",
        to=[{"name": "Client office", "email": "office@northrefinery.example", "party_id": party}],
        currency="USD",
        estimated_value=ESTIMATE,
    )
    item = str(made["stream_id"])
    for command in ("SubmitCommercial", "ReviewCommercial", "IssueCommercial"):
        api.ok(command, stream_id=item)
    api.ok("AssessCommercial", stream_id=item, status="partially_agreed", assessed_value=ASSESSED)
    return str(made["key"])


def clause_3(world: World) -> str:
    number = commercial_item(world)
    page = page_of(world.web(CONTROLLER), f"{BASE}/commercial?sel={number}", "the controller's")
    rows = rows_of(page)
    check(number in rows, f"{number} is not in the register: {sorted(rows)}")
    row = rows[number]
    money = {name: row.get(name, "").replace(",", "") for name in ("Estimated", "Assessed")}
    check(money == {"Estimated": ESTIMATE, "Assessed": ASSESSED}, f"the row's values: {row}")
    check(row.get("Bar due", EMPTY) != EMPTY and row.get("Bar", EMPTY) != EMPTY, f"bar: {row}")
    panel = panel_of(page)
    check(ASSESSED in panel.replace(",", "") and row["Bar due"] in panel, f"panel: {panel!r}")
    ok(f"the controller sees {number} with value {ESTIMATE} and time bar due {row['Bar due']}")
    web = world.web(PLAIN)
    plain = page_of(web, f"{BASE}/commercial", "the plain reader's register")
    check(not rows_of(plain), f"the plain reader has rows: {sorted(rows_of(plain))}")
    check("0 notices" in status_of(plain), f"the plain status reads {status_of(plain)!r}")
    for secret in (number, SUBJECT, ESTIMATE, ASSESSED):
        check(secret not in plain, f"the plain reader's page holds {secret!r}")
    panel_404(web, "commercial", number, number[:-4] + "9999", "the commercial panel")
    ok("the plain reader gets the empty register and a 404 panel")
    return "value and time bar for a controller; empty register and 404 panel for a plain reader"


# --- clause 4: forms --------------------------------------------------------------------------


def clause_4(world: World) -> str:
    stored = world.rows(
        "SELECT s.id AS id, r.key AS key, s.author AS author, s.answer_class AS class, "
        "s.submitted_on AS sent, s.answers_json AS answers "
        "FROM cur_forms_submission s JOIN cur_core_record r ON r.id = s.id "
        "WHERE s.scope = :s ORDER BY r.key",
        s=SCOPE,
    )
    sent = next(
        (
            r
            for r in stored
            if r["sent"] and r["class"] is None and SENT_ANSWER in str(r["answers"])
        ),
        None,
    )
    drafts = [str(r["id"]) for r in stored if r["sent"] is None and r["key"] is None]
    others = [r for r in stored if r["author"] != f"user:{OTHER_PLAIN}"]
    restricted = [str(r["key"]) for r in others if r["class"] and r["key"]]
    check(bool(sent and drafts and restricted), "the seed lacks a sent, draft or restricted form")
    assert sent is not None
    check(sent["author"] in (f"user:{PLAIN}", "user:pnair"), f"sent by {sent['author']}")
    key = str(sent["key"])
    web = world.web(OTHER_PLAIN)
    page = page_of(web, f"{BASE}/submissions?sel={key}", "the plain reader's submissions")
    rows = rows_of(page)
    check(key in rows, f"the sent form {key} is not listed: {sorted(rows)}")
    panel = panel_of(page)
    check(SENT_ANSWER in panel, f"the panel does not read the answers: {panel!r}")
    ok(f"the sent form {key} of {sent['author']} is listed and its answers read")
    for draft in drafts:
        check(draft not in page, "another person's draft is on the page")
        panel_404(web, "submissions", draft, "0" * 26, "another person's draft")
    for hidden in restricted:
        check(hidden not in page, f"the restricted form {hidden} is on the page")
        panel_404(web, "submissions", hidden, hidden[:-4] + "9999", "a restricted form")
    counted(page, "form submission", "the plain reader's submissions")
    cleared = page_of(world.web(CONTROLLER), f"{BASE}/submissions", "the controller's")
    check(any(k in rows_of(cleared) for k in restricted), "no cleared reader sees a restricted one")
    ok(f"{len(drafts)} drafts of others and {len(restricted)} restricted forms are absent")
    return "a sent form and its answers read; others' drafts and restricted forms absent"


# --- clause 5: tags ---------------------------------------------------------------------------


def clause_5(world: World) -> str:
    web = world.web(PLAIN)
    page = page_of(web, f"{BASE}/tags", "the tag list")
    rows = rows_of(page)
    check(bool(rows), "the tag list is empty")
    number, row = next(iter(rows.items()))
    target = row["@open"]
    check(target.startswith(f"{BASE}/records/"), f"the row of {number} opens {target!r}")
    opened = {attrs(a).get("href") for a in re.findall(r'<a\b([^>]*id="log-open"[^>]*)>', page)}
    check(opened == {target}, f"the Open link is {opened}, not {target}")
    status, headers, body = web.send("GET", target)
    if status == 303:
        status, _, body = web.send("GET", headers.get("location", ""))
    check(status == 200, f"the record page of {number} answered {status}")
    check(number in visible(body.decode("utf-8", "replace")), f"the page is not of {number}")
    ok(f"the tag list opens the record page of {number}")
    return "the tag list opens a tag's record page"


# --- clause 6: look-ahead ---------------------------------------------------------------------


def link_iwp(world: World, code: str, activity: str) -> None:
    """The seed links no IWP to an activity: link one Issued IWP to ``activity`` by the JSON API."""
    schedule = world.scalar(
        "SELECT id FROM cur_schedule_schedule WHERE scope = :s AND code = :c", s=SCOPE, c=code
    )
    iwp = world.scalar(
        "SELECT id FROM cur_core_record WHERE type = 'awp.IWP' AND scope = :s "
        "AND status = 'Issued' ORDER BY key LIMIT 1",
        s=SCOPE,
    )
    world.api(ENGINEER).ok(
        "LinkActivity", from_id=str(iwp), schedule_id=str(schedule), activity_id=activity
    )
    ok(f"the seed links no IWP to the window; one is linked to {activity}")


def clause_6(world: World) -> str:
    web = world.web(PLAIN)
    first = page_of(web, f"{BASE}/look-ahead", "the look-ahead")
    picks = [href for href, _ in links(first) if "schedule=" in href]
    check(bool(picks), "the page offers no schedule to pick")
    code = urllib.parse.parse_qs(urllib.parse.urlsplit(picks[0]).query)["schedule"][0]
    page = page_of(web, picks[0], f"the look-ahead of {code}")
    read = f"/projects/{PROJECT}/awp/look-ahead"
    body = world.read(PLAIN, read, schedule=code, weeks=4)
    if not any(item["iwps"] for item in body["items"]):
        link_iwp(world, code, str(body["items"][0]["row"]["activity_id"]))
        body = world.read(PLAIN, read, schedule=code, weeks=4)
        page = page_of(web, picks[0], f"the look-ahead of {code} with the link")
    expected: dict[str, str] = {}
    for item in body["items"]:
        activity = str(item["row"]["activity_id"])
        for iwp in item["iwps"]:
            expected[f"{activity}/{iwp['number']}"] = str(iwp["number"])
        if not item["iwps"]:
            expected[activity] = EMPTY
    rows = rows_of(page)
    check(set(rows) == set(expected), f"rows {sorted(rows)}, the read {sorted(expected)}")
    linked = [k for k, number in expected.items() if number != EMPTY]
    check(bool(linked), "no activity of the window has an IWP")
    for key, number in expected.items():
        check(rows[key].get("IWP") == number, f"{key}: the row reads {rows[key]}")
    ok(f"schedule {code}: {len(rows)} rows, {len(linked)} with an IWP")
    return "the look-ahead lists the activities of a picked schedule with their IWPs"


# --- clause 7: the week acts ------------------------------------------------------------------


def clause_7(world: World) -> str:
    week, plan = open_week(world)
    plain = world.web(PLAIN)
    first, second = commit_two(world, plain, week)
    ok(f"a plain user committed {first} and {second} to {week}")
    stale_action, stale_fields, _ = week_form(plain, week, "Done")
    act(plain, week, "Done", iwp=first)
    before = world.events()
    status, _, body = plain.post(stale_action, [*stale_fields, ("iwp", second)])
    said = visible(body.decode("utf-8", "replace"))
    check(status == 409 and "the week changed" in said, f"the stale form: {status} {said!r}")
    check(world.events() == before, "the stale form wrote an event")
    ok("a stale form is refused (409) and writes nothing")
    _, _, markup = week_form(plain, week, "Missed")
    act(plain, week, "Missed", iwp=second, reason=options(markup, "reason")[0])
    outcomes = world.rows(
        "SELECT r.key AS key, c.outcome AS outcome FROM cur_awp_week_commitment c "
        "JOIN cur_core_record r ON r.id = c.iwp_id WHERE c.plan_id = :p",
        p=plan,
    )
    judged = {str(r["key"]): str(r["outcome"]) for r in outcomes}
    check(judged == {first: "done", second: "missed"}, f"the ledger holds {judged}")
    ok("the plain user judged one done and one missed")
    check("Close week" not in week_buttons(week_page(plain, week)), "a plain user has Close week")
    closer = world.web(CLOSER)
    action, fields, _ = week_form(closer, week, "Close week")
    before = world.events()
    status, _, _ = plain.post(action, with_value(fields, "csrf", plain.csrf()))
    check(status in (403, 404) and world.events() == before, f"a plain user closed: {status}")
    ok("the plain user has no Close button and the POST is refused")
    status, _, body = closer.post(action, fields)
    check(status == 200, f"the close answered {status} {visible(body.decode())!r}")
    rows = rows_of(week_page(plain, week))
    check(rows[week].get("State") == "Closed", f"the week reads {rows[week]}")
    check(rows[week].get("PPC") == "50.0%", f"the PPC reads {rows[week]}")
    ok("the controller closed the week; PPC 50.0%")
    return "commit and outcome by a plain user, close by a controller, a stale form refused"


# --- clause 8: today --------------------------------------------------------------------------


def clause_8(world: World) -> str:
    web = world.web(PLAIN)
    page = page_of(web, f"{BASE}/today", "today")
    shown = dict(links(page))
    for slug, label in OFFICE.items():
        path = f"{BASE}/{slug}"
        status, _, _ = web.send("GET", path)
        check((path in shown) == (status == 200), f"{slug}: linked {path in shown}, page {status}")
        check(status == 200, f"{slug}: the plain reader's page answered {status}")
        check(shown[path] == label, f"{slug}: the link reads {shown[path]!r}")
    ok("today links the six office pages, and each answers 200")
    # Every signed-in person holds the read words of these six lists, so no account of the seed is
    # refused one: "a refused page is not linked" is pinned by test_web_today.py, not here.
    print("KNOWN LIMIT: no account is refused an office list; the missing link is not driven")
    return "today links proposals, weeks, look-ahead, commercial, submissions and tags"


CLAUSES: dict[str, Callable[[World], str]] = {
    "1": clause_1,
    "2": clause_2,
    "3": clause_3,
    "4": clause_4,
    "5": clause_5,
    "6": clause_6,
    "7": clause_7,
    "8": clause_8,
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
