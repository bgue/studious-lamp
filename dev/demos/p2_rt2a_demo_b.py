"""Driver for dev/demos/P2-RT2A.sh: demo clauses 4 to 6 of P2-RT2A (ticket P2-RT2A-T5).

Modes: ``negotiate`` (clause 4: a decline frees the step; a counter; the assignee cannot answer it;
the offerer accepts it), ``field`` (5: a start constraint holds the on-the-way; cleared; on site;
recorded; done; the outsider confirms and the earned percent moves), ``missed`` (6: a missed mark
waits for the window; the assignee, and a person without the offerer's right, are refused; the
work is offered again from the page; the old crew cannot confirm it).

Each mode prints ``ok <what>`` lines and a final ``RESULT <line>``; a miss prints ``FAIL`` and exits
1. ``negotiate`` and ``field`` may run twice: they look before they make; ``missed`` needs the spare
traveler's steps ready, so it runs once on a ledger. Every act of an assignee or an offerer goes
through the web form; a first offer goes through ``OfferAssignment``, and the reassignment through
the offer page. Everything shared with the RT-1 and RT2A drivers is imported, nothing is copied.
"""

from __future__ import annotations

import html
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import check, ok  # noqa: E402
from p2_rt1_demo import run_clause  # noqa: E402
from p2_rt1_demo_b import DOER_TEXT, confirm_post, status_of  # noqa: E402
from p2_rt1_demo_c import earned  # noqa: E402
from p2_rt1_world import PROJECT, SCOPE, TODAY, World, steps_of  # noqa: E402
from p2_rt2a_demo import crew_id, post, record_step, refused_web  # noqa: E402
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role  # noqa: E402
from tl_core.auth.queries import find_account  # noqa: E402

EMBEDS = "embeds"
SPARE_STEPS = ("formwork", "rebar")
IP = "ipetrov"  # the assignee of the embeds offer (the web name); ASSIGNEE is the record form
ASSIGNEE = "user:ipetrov"
NOT_ASSIGNEE = "someone the work was offered to may not decide that"
NOT_OFFERER = "only the person who offered the work or a controller may do that"
NOT_ENDED = "the window has not ended yet"
START_BLOCKED = "no_open_blocking_constraints"
REFUSED_STATUSES = (403, 409, 422)


def assignments(world: World, traveler_id: str, step_key: str) -> list[dict[str, Any]]:
    """The assignments of one step of a traveler, oldest first by key."""
    sql = (
        "SELECT DISTINCT r.id AS id, r.key AS key, r.status AS status, a.assignee_id AS assignee, "
        "a.window_start AS ws, a.window_end AS we, a.shift AS shift, a.counter_start AS cs, "
        "a.counter_end AS ce, a.on_the_way_at AS otw, a.missed_reason AS mr "
        "FROM cur_assign_assignment_line l JOIN cur_core_record r ON r.id = l.assignment_id "
        "JOIN cur_assign_assignment a ON a.id = l.assignment_id "
        "WHERE l.traveler_id = :t AND l.step_key = :k AND l.kind = 'step' ORDER BY r.key"
    )
    return world.rows(sql, t=traveler_id, k=step_key)


def latest(world: World, traveler_id: str, step_key: str, assignee: str) -> dict[str, Any] | None:
    """The newest assignment of the step to ``assignee`` (a person or a crew id), or None."""
    found = [a for a in assignments(world, traveler_id, step_key) if a["assignee"] == assignee]
    return found[-1] if found else None


def current(world: World, traveler_id: str, step_key: str, assignee: str) -> dict[str, Any]:
    found = latest(world, traveler_id, step_key, assignee)
    check(found is not None, f"no {step_key} assignment to {assignee}")
    assert found is not None
    return found


def lines_of(step_key: str, traveler_id: str) -> list[dict[str, str]]:
    return [{"kind": "step", "traveler_id": traveler_id, "step_key": step_key}]


def act(
    world: World, who: str, akey: str, verb: str, fields: list[tuple[str, str]] | None = None
) -> tuple[int, dict[str, str], bytes]:
    """One assignee or offerer act on the web form ``.../assignments/{akey}/{verb}``."""
    web = world.web(who)
    path = f"/web/p/{PROJECT}/assignments/{akey}/{verb}"
    return web.post(path, [("csrf", web.csrf()), *(fields or [])])


def do(
    world: World, who: str, akey: str, verb: str, fields: list[tuple[str, str]] | None = None
) -> None:
    """An act that must be accepted: a 200 from the form."""
    status, _, _ = act(world, who, akey, verb, fields)
    check(status == 200, f"{who} {verb} answered {status}")


def refuse(
    world: World,
    who: str,
    akey: str,
    verb: str,
    text_: str,
    label: str,
    fields: list[tuple[str, str]] | None = None,
) -> None:
    """An act that must be refused with ``text_`` and write no event."""
    before = world.events()
    status, _, body = act(world, who, akey, verb, fields)
    shown = html.unescape(body.decode("utf-8", "replace"))  # the status line is HTML-escaped
    # the status line is `! <command> <id>: <text>` for some refusals: the text is in that line
    line = next((ln for ln in shown.splitlines() if "! " in ln), "")
    check(
        status in REFUSED_STATUSES and text_ in line,
        f"{label}: {status} {shown[:200]!r}",
    )
    check(world.events() == before, f"{label}: the refused call wrote events")
    ok(f"{label}: refused ({status}: {text_}), nothing written")


def account_id(world: World, who: str) -> str:
    with world.backend(False) as uow:
        account = find_account(uow.conn(), username=who)
    check(account is not None, f"no account {who}")
    assert account is not None
    return str(account.account_id)


def grant_role(world: World, who: str, module: str, role: str) -> None:
    """A module role for ``who`` on the project, as the driver's grant does it (any role)."""
    with world.backend(False) as uow:
        account = find_account(uow.conn(), username=who)
        check(account is not None, f"no account {who}")
        assert account is not None
        cmd = GrantModuleRole(
            actor="user:mokafor", source="demo", scope="company", account_id=account.account_id,
            project=SCOPE, module=module, role=role, reason="demo",
        )  # fmt: skip
        grant_module_role(uow, cmd)


def spare_of(world: World, work_id: str) -> tuple[str, str]:
    """The second traveler of the project by key (the working traveler is made later): id, key."""
    rows = world.rows(
        "SELECT r.id AS id, r.key AS key FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE t.scope = :s ORDER BY r.key",
        s=SCOPE,
    )
    check(len(rows) >= 2, "the project has no second traveler")
    spare = rows[1]
    check(str(spare["id"]) != work_id, "the second traveler by key is the working traveler")
    return str(spare["id"]), str(spare["key"])


def negotiate(world: World) -> str:
    work = world.work()
    lh = world.api("lhartmann")
    yesterday, tomorrow = TODAY + timedelta(days=-1), TODAY + timedelta(days=1)
    if latest(world, work.id, EMBEDS, "user:cbrooks") is None:
        lh.ok(
            "OfferAssignment",
            assignee_kind="person",
            assignee_id="user:cbrooks",
            window_start=yesterday.isoformat(),
            window_end=tomorrow.isoformat(),
            lines=lines_of(EMBEDS, work.id),
        )
    first = current(world, work.id, EMBEDS, "user:cbrooks")
    if status_of(world, first["key"]) != "Declined":
        do(world, "cbrooks", first["key"], "decline", [("reason", "on the other site that week")])
    check(status_of(world, first["key"]) == "Declined", "the decline did not stick")
    ok(f"embeds offered to cbrooks; cbrooks declines (assignment {first['key'][:12]})")

    if latest(world, work.id, EMBEDS, ASSIGNEE) is None:
        lh.ok(  # the second offer of the step: refused, it would miss here
            "OfferAssignment",
            assignee_kind="person",
            assignee_id=ASSIGNEE,
            window_start=yesterday.isoformat(),
            window_end=tomorrow.isoformat(),
            lines=lines_of(EMBEDS, work.id),
        )
    second = current(world, work.id, EMBEDS, ASSIGNEE)
    ok(f"embeds offered again to ipetrov after the decline (assignment {second['key'][:12]})")

    akey = second["key"]
    window = [
        ("window_start", TODAY.isoformat()),
        ("window_end", (TODAY + timedelta(days=2)).isoformat()),
    ]
    if current(world, work.id, EMBEDS, ASSIGNEE)["cs"] is None:
        do(
            world, "ipetrov", akey, "counter",
            [*window, ("shift", "night"), ("reason", "I can start at night")],
        )  # fmt: skip
    counter = current(world, work.id, EMBEDS, ASSIGNEE)
    check(counter["cs"] is not None, "the counter was not recorded")
    ok("ipetrov counters: today to today+2, shift night")

    refuse(
        world, "ipetrov", akey, "answer", NOT_ASSIGNEE,
        "ipetrov answers their own counter", [("accept", "yes"), *window],
    )  # fmt: skip
    if status_of(world, akey) != "Accepted":
        do(world, "lhartmann", akey, "answer", [("accept", "yes"), *window])
    answered = current(world, work.id, EMBEDS, ASSIGNEE)
    check(status_of(world, akey) == "Accepted", f"the counter is {status_of(world, akey)}")
    day_end = (TODAY + timedelta(days=2)).isoformat()
    check(
        answered["ws"] == TODAY.isoformat() and answered["we"] == day_end,
        f"the window is {answered['ws']} to {answered['we']}",
    )
    ok("lhartmann accepts the counter: Accepted, the new window is today to today+2")
    return (
        "embeds: cbrooks declined and the step was offered again; ipetrov countered and could not "
        "answer; lhartmann accepted the new window"
    )


def field(world: World) -> str:
    work = world.work()
    mo = world.api("mokafor")
    row = current(world, work.id, EMBEDS, ASSIGNEE)
    akey, aid = row["key"], row["id"]
    if status_of(world, akey) == "Confirmed":
        ok("the embeds assignment is already Confirmed")
        return "the start constraint held the on-the-way; the outsider confirmed; earned moved"
    before_pct = earned(world, work.iwp_id)
    ip = world.web(IP)
    if row["otw"] is None:
        status, got = post(
            mo, "RaiseConstraint", subject=aid, phase="start", severity="blocking",
            category="other", owner="user:mokafor",
        )  # fmt: skip
        check(status == 200 and isinstance(got, dict), f"RaiseConstraint: {status} {got}")
        constraint = str(got["stream_id"])
        ok("mokafor raises a blocking start constraint on the embeds assignment")
        refuse(world, IP, akey, "on-the-way", START_BLOCKED, "on the way under the constraint")
        status, got = post(
            mo, "ClearConstraint", constraint=constraint, reason="the start is clear"
        )
        check(status == 200, f"ClearConstraint: {status} {got}")
        ok("mokafor clears the constraint")
        do(world, IP, akey, "on-the-way")
        do(world, IP, akey, "on-site")
        ok("ipetrov is on the way, then on site")
    record_step(world, ip, work.key, EMBEDS, akey, "by ipetrov under the assignment")
    if status_of(world, akey) != "Done":
        do(world, IP, akey, "done")
    check(status_of(world, akey) == "Done", f"the assignment is {status_of(world, akey)}")
    ok("ipetrov marks the assignment done")
    status, headers, body = confirm_post(world, "mokafor", akey)
    check(
        status == 200 and b"Confirmed" in body and "hx-redirect" in headers,
        f"mokafor confirms: {status}",
    )
    check(status_of(world, akey) == "Confirmed", f"the assignment is {status_of(world, akey)}")
    after_pct = earned(world, work.iwp_id)
    check(
        steps_of(world, work.key)[EMBEDS]["state"] == "confirmed",
        f"embeds is {steps_of(world, work.key)[EMBEDS]['state']}",
    )
    check(
        after_pct > before_pct, f"the earned percent is {after_pct}, not higher than {before_pct}"
    )
    ok(f"the outsider mokafor confirms embeds; earned moved from {before_pct} to {after_pct}")
    return (
        "the start constraint held the on-the-way; cleared; the outsider confirmed; earned higher"
    )


def missed(world: World) -> str:
    work = world.work()
    crew = crew_id(world)
    check(crew is not None, "run clause 1 (crew) first")
    assert crew is not None
    spare_id, spare_key = spare_of(world, work.id)
    steps = steps_of(world, spare_key)
    for step in SPARE_STEPS:
        check(steps[step]["state"] == "ready", f"{step} on {spare_key} is {steps[step]['state']}")
    ok(f"the spare traveler {spare_key} has formwork and rebar ready")
    lh, lhw = world.api("lhartmann"), world.web("lhartmann")
    yesterday = TODAY + timedelta(days=-1)

    # a) rebar to the crew, window yesterday to today+2: the foreman accepts; not missed yet
    if latest(world, spare_id, "rebar", crew) is None:
        lh.ok(
            "OfferAssignment", assignee_kind="crew", assignee_id=crew,
            window_start=yesterday.isoformat(), window_end=(TODAY + timedelta(days=2)).isoformat(),
            lines=lines_of("rebar", spare_id),
        )  # fmt: skip
    a_key = current(world, spare_id, "rebar", crew)["key"]
    if status_of(world, a_key) not in ("Accepted", "Done"):
        do(world, "pnair", a_key, "accept")
    check(status_of(world, a_key) == "Accepted", f"a is {status_of(world, a_key)}")
    refuse(
        world, "lhartmann", a_key, "missed", NOT_ENDED,
        "a: lhartmann marks rebar missed before the window ends", [("reason", "no crew on site")],
    )  # fmt: skip
    ok("a: pnair accepts rebar for the crew; missed before the window ends is refused")

    # b) formwork to the crew, window today-3 to today-2: the foreman accepts; the others refused
    if latest(world, spare_id, "formwork", crew) is None:
        lh.ok(
            "OfferAssignment", assignee_kind="crew", assignee_id=crew,
            window_start=(TODAY + timedelta(days=-3)).isoformat(),
            window_end=(TODAY + timedelta(days=-2)).isoformat(),
            lines=lines_of("formwork", spare_id),
        )  # fmt: skip
    b_key = current(world, spare_id, "formwork", crew)["key"]
    if status_of(world, b_key) not in ("Accepted", "Done"):
        do(world, "pnair", b_key, "accept")
    check(status_of(world, b_key) == "Accepted", f"b is {status_of(world, b_key)}")
    refuse(
        world, "pnair", b_key, "missed", NOT_ASSIGNEE,
        "b: pnair, the assignee, marks formwork missed", [("reason", "crew was on another site")],
    )  # fmt: skip
    role_now = {
        r["role"]
        for r in world.rows(
            "SELECT role FROM cur_account_module_role WHERE account_id = :a AND project = :p "
            "AND module = 'assign'",
            a=account_id(world, "hsato"),
            p=SCOPE,
        )
    }
    check(role_now <= {"user"}, f"hsato holds {sorted(role_now)} on assign, more than user")
    if "user" not in role_now:
        grant_role(world, "hsato", "assign", "user")
    ok("hsato holds assign role user (given by the driver)")
    refuse(
        world, "hsato", b_key, "missed", NOT_OFFERER,
        "b: hsato, not the offerer, marks formwork missed", [("reason", "not mine to mark")],
    )  # fmt: skip
    if status_of(world, b_key) != "Missed":
        do(world, "lhartmann", b_key, "missed", [("reason", "crew did not arrive")])
    check(status_of(world, b_key) == "Missed", f"b is {status_of(world, b_key)}")
    ok("b: lhartmann, the offerer, marks formwork missed after its window")

    # offer again from the page, with its replaces, to odoyle
    page = f"/web/p/{PROJECT}/travelers/{spare_key}/offer"
    status, _ = lhw.get(f"{page}?from={b_key}")
    check(status == 200, f"the offer page answered {status}")
    status, headers, _ = lhw.post(
        page,
        [
            ("csrf", lhw.csrf()), ("replaces", b_key), ("assignee", "user:odoyle"),
            ("window_start", yesterday.isoformat()),
            ("window_end", (TODAY + timedelta(days=1)).isoformat()),
            ("step", "formwork"),
        ],
    )  # fmt: skip
    check(status == 200 and "hx-redirect" in headers, f"the reassignment answered {status}")
    c_key = headers["hx-redirect"].rsplit("/", 1)[-1]
    ok(f"formwork offered again from the page to odoyle (assignment {c_key[:12]})")
    od = world.web("odoyle")
    if status_of(world, c_key) not in ("Accepted", "Done"):
        do(world, "odoyle", c_key, "accept")
    record_step(world, od, spare_key, "formwork", c_key, "by odoyle on the reassigned work")
    if status_of(world, c_key) != "Done":
        do(world, "odoyle", c_key, "done")
    ok("odoyle accepts, records formwork and marks the assignment done")

    before = world.events()
    refused_web(
        world,
        before,
        confirm_post(world, "pnair", c_key),
        DOER_TEXT,
        "pnair, the old crew, confirms the reassigned work",
    )
    status, headers, body = confirm_post(world, "mokafor", c_key)
    check(
        status == 200 and b"Confirmed" in body and "hx-redirect" in headers,
        f"mokafor confirms: {status}",
    )
    check(status_of(world, c_key) == "Confirmed", f"the reassignment is {status_of(world, c_key)}")
    ok("mokafor confirms the reassigned formwork")
    return (
        "a: missed refused before the window ended; b: missed after it, refused to the assignee "
        "and to hsato; offered again to odoyle; the old crew cannot confirm; mokafor confirms"
    )


CLAUSES: dict[str, Callable[[World], str]] = {
    "negotiate": negotiate,
    "field": field,
    "missed": missed,
}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode in CLAUSES:
        run_clause(mode, CLAUSES)
    else:
        print("usage: p2_rt2a_demo_b.py {negotiate|field|missed}", file=sys.stderr)
        raise SystemExit(2)
