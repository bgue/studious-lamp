"""Driver for dev/demos/P2-RT2A.sh: demo clauses 1 to 3 of P2-RT2A (ticket P2-RT2A-T1).

Modes: ``crew`` (clause 1: a crew, its refusals), ``offer`` (2: offer to the crew, accept, record),
``sign`` (3: the crew's work is signed only by the outsider). Each prints ``ok <what>`` lines and a
final ``RESULT <line>``; a miss prints ``FAIL`` and exits 1. Everything shared with RT-1 (the world,
the web and API helpers, grants, the confirm page, the earned percent) is imported
from the RT-1 drivers. The step record is here: its form names the attempt and the traveler hash.
"""

from __future__ import annotations

import html
import json
import re
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import check, ok  # noqa: E402
from p2_rt1_demo import run_clause  # noqa: E402
from p2_rt1_demo_b import DOER_TEXT, confirm_post, grant, status_of  # noqa: E402
from p2_rt1_demo_c import earned  # noqa: E402
from p2_rt1_world import (  # noqa: E402
    PROJECT,
    SCOPE,
    TODAY,
    Web,
    World,
    assignment_key,
    refused,
    steps_of,
)

CREW_NAME = "Concrete A"
MEMBERS = "user:pnair,user:cbrooks,user:ipetrov"
FOREMAN = "user:pnair"
CREW_PEOPLE = (
    "pnair",
    "cbrooks",
    "ipetrov",
    "odoyle",
)  # route and assign, as RT-1's confirm grants
STEPS = ("formwork", "rebar")
NO_ACCOUNT = "no such account"
PAST = "a crew change cannot be dated before today"
FOREMAN_TEXT = "only the crew's foreman may accept it"
MISMATCH = "that assignment does not give this person this step"
CONFIRM_ASSIGNMENT = "this step is on an assignment; confirm the assignment"
ASSIGNEE_TEXT = "the person a step was assigned to may not confirm it"
REFUSED_STATUSES = (403, 409, 422)


def post(api: Any, command: str, **fields: Any) -> tuple[int, Any]:
    """A command with its own ``name`` field: the body is sent whole (``Api.command`` cannot)."""
    body = json.dumps({"scope": SCOPE, **fields}).encode()
    return api.raw("POST", f"/commands/{command}", body, "application/json")


def seen_fields(web: Web, key: str, step: str) -> list[tuple[str, str]]:
    """The attempt and the traveler hash the record form of the step renders (P2-RT2A S11)."""
    path = f"/web/p/{PROJECT}/travelers/{key}"
    status, page = web.get(path)
    form = page.decode("utf-8", "replace").split(f'action="{path}/steps/{step}/record"', 1)
    check(status == 200 and len(form) == 2, f"the page has no record form for {step}")
    block = form[1].split("</form>", 1)[0]
    return re.findall(r'name="(attempt|route_hash)" value="([^"]+)"', block)


def record_step(world: World, web: Web, key: str, step: str, akey: str, via: str) -> None:
    """Record one step under the assignment by the web form, when it is still ready."""
    if steps_of(world, key)[step]["state"] != "ready":
        ok(f"{step} is already recorded")
        return
    seen = seen_fields(web, key, step)
    fields = [("csrf", web.csrf()), ("assignment", akey), *seen]
    status, headers, body = web.post(
        f"/web/p/{PROJECT}/travelers/{key}/steps/{step}/record", fields
    )
    check(status == 200 and b"Step recorded" in body, f"recording {step} answered {status}")
    check(headers.get("hx-refresh") == "true", f"recording {step} did not refresh the page")
    ok(f"{step} recorded {via}")


def refused_json(world: World, before: int, got: tuple[int, Any], text_: str, label: str) -> None:
    status, body = got
    check(
        status >= 400 and text_ in json.dumps(body), f"{label}: {status} {json.dumps(body)[:200]}"
    )
    check(world.events() == before, f"{label}: the refused call wrote events")
    ok(f"{label}: refused ({status}: {text_}), nothing written")


def refused_web(
    world: World, before: int, got: tuple[int, dict[str, str], bytes], text_: str, label: str
) -> None:
    status, _, body = got
    shown = html.unescape(body.decode("utf-8", "replace"))  # the status line is HTML-escaped
    check(status in REFUSED_STATUSES and refused(shown, text_), f"{label}: {status} {body[:200]!r}")
    check(world.events() == before, f"{label}: the refused call wrote events")
    ok(f"{label}: refused ({status}: {text_}), nothing written")


def crew_id(world: World) -> str | None:
    rows = world.rows("SELECT id FROM cur_assign_crew WHERE scope = :s ORDER BY id", s=SCOPE)
    return str(rows[0]["id"]) if rows else None


def crew(world: World) -> str:
    for who in CREW_PEOPLE:
        grant(world, who, "route")
        grant(world, who, "assign")
    ok("pnair, cbrooks, ipetrov and odoyle hold route and assign")
    mo, lh = world.api("mokafor"), world.api("lhartmann")
    before = world.events()
    got = post(lh, "FormCrew", name=CREW_NAME, members=MEMBERS, foreman=FOREMAN)
    check(got[0] == 403, f"lhartmann FormCrew: {got[0]} {got[1]}")
    check(world.events() == before, "lhartmann's refused FormCrew wrote events")
    ok("lhartmann cannot form a crew (403), nothing written")
    crew = crew_id(world)
    if crew is None:
        status, made = post(mo, "FormCrew", name=CREW_NAME, members=MEMBERS, foreman=FOREMAN)
        check(status == 200 and isinstance(made, dict), f"mokafor FormCrew: {status} {made}")
        crew = str(made["stream_id"])
    ok(f"mokafor formed {CREW_NAME}: pnair (foreman), cbrooks, ipetrov")
    before = world.events()
    refused_json(
        world, before,
        post(mo, "AddCrewMember", crew=crew, member="agent:bot"),
        NO_ACCOUNT, "a member agent:bot",
    )  # fmt: skip
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    before = world.events()
    refused_json(
        world, before,
        post(mo, "AddCrewMember", crew=crew, member="user:odoyle", from_day=yesterday),
        PAST, f"a member from {yesterday}",
    )  # fmt: skip
    return "crew formed by the controller; lhartmann 403; agent member and past day refused"


def offer(world: World) -> str:
    work = world.work()
    crew = crew_id(world)
    check(crew is not None, "run clause 1 (crew) first")
    assert crew is not None
    lh = world.api("lhartmann")
    if assignment_key(world, work.id, STEPS[0]) is None:
        first, last = (TODAY + timedelta(days=n) for n in (-1, 1))
        lines = [{"kind": "step", "traveler_id": work.id, "step_key": s} for s in STEPS]
        lh.ok(
            "OfferAssignment",
            assignee_kind="crew",
            assignee_id=crew,
            window_start=first.isoformat(),
            window_end=last.isoformat(),
            lines=lines,
        )
    akey = assignment_key(world, work.id, STEPS[0])
    check(akey is not None, "the offer wrote no assignment line")
    assert akey is not None
    ok(f"offered {', '.join(STEPS)} to the crew as assignment {akey[:12]}")
    accept = f"/web/p/{PROJECT}/assignments/{akey}/accept"
    if status_of(world, akey) not in ("Accepted", "Done"):
        cb = world.web("cbrooks")
        before = world.events()
        refused_web(
            world, before, cb.post(accept, [("csrf", cb.csrf())]), FOREMAN_TEXT, "cbrooks accepts"
        )
        pn = world.web("pnair")
        status, _, _ = pn.post(accept, [("csrf", pn.csrf())])
        check(status == 200, f"the foreman's accept answered {status}")
    check(
        status_of(world, akey) in ("Accepted", "Done"),
        f"the assignment is {status_of(world, akey)}",
    )
    ok("the foreman accepts; the assignment is Accepted")
    ip = world.web("ipetrov")
    status, page = ip.get(f"/web/p/{PROJECT}/my-work")
    shown = page.decode("utf-8", "replace")
    check(status == 200, f"ipetrov's my work answered {status}")
    check(
        all(n in shown for n in ("Formwork", "Reinforcement")) and work.key in shown,
        "my work misses the steps",
    )
    ok("ipetrov's my work names formwork and rebar under the traveler")
    for step in STEPS:
        record_step(world, ip, work.key, step, akey, "by ipetrov under the crew")
    od = world.web("odoyle")
    before = world.events()
    fields = [("csrf", od.csrf()), ("assignment", akey), *seen_fields(od, work.key, "embeds")]
    refused_web(
        world, before,
        od.post(f"/web/p/{PROJECT}/travelers/{work.key}/steps/embeds/record", fields),
        MISMATCH, "odoyle cites the crew's assignment",
    )  # fmt: skip
    steps = steps_of(world, work.key)
    for step in STEPS:
        check(steps[step]["state"] == "done", f"{step} is {steps[step]['state']}, not done")
    return (
        "formwork and rebar offered to the crew; foreman accepts; ipetrov records; odoyle refused"
    )


def rebar_evidence(world: World, work: Any) -> tuple[int, list[str]]:
    """The rebar attempt and its Step.Recorded event ids, read as RT-1 credit reads them."""
    step = steps_of(world, work.key)["rebar"]
    status, history = world.api("mokafor").get(f"/records/{work.id}/history")
    check(status == 200, f"the history answered {status}")
    seen = [
        e["event_id"]
        for e in history
        if e["event_type"] == "Step.Recorded"
        and e["payload"]["step_key"] == "rebar"
        and e["payload"]["attempt"] == step["attempt"]
    ]
    check(bool(seen), "no Step.Recorded event for the rebar")
    return int(step["attempt"]), seen


def sign(world: World) -> str:
    work = world.work()
    akey = assignment_key(world, work.id, STEPS[0])
    check(akey is not None, "run clause 2 (offer) first")
    assert akey is not None
    before_pct = earned(world, work.iwp_id)
    fresh = status_of(world, akey) != "Confirmed"
    if not fresh:
        ok("the assignment is already Confirmed")
    else:
        mo, cb = world.api("mokafor"), world.web("cbrooks")
        attempt, seen = rebar_evidence(world, work)
        before = world.events()
        status, got = post(
            mo, "ConfirmStep", traveler_id=work.id, step_key="rebar", attempt=attempt,
            seen_fact_event_ids=seen,
        )  # fmt: skip
        refused_json(
            world, before, (status, got), CONFIRM_ASSIGNMENT, "the controller confirms rebar"
        )
        if status_of(world, akey) != "Done":
            status, _, _ = cb.post(
                f"/web/p/{PROJECT}/assignments/{akey}/done", [("csrf", cb.csrf())]
            )
            check(status == 200, f"cbrooks marks done answered {status}")
        ok("cbrooks marks the assignment done")
        status, got = post(
            mo,
            "EndCrewMember",
            crew=crew_id(world),
            member="user:cbrooks",
            to_day=TODAY.isoformat(),
        )
        check(status == 200, f"ending cbrooks answered {status} {got}")
        ok("mokafor ends cbrooks from today")
        check(
            earned(world, work.iwp_id) == before_pct,
            "the earned percent moved before the assignment confirm",
        )
        ok("the earned percent has not moved; it moves on the confirm only")
        before = world.events()
        status, got = post(
            world.api("cbrooks"), "ConfirmStep", traveler_id=work.id, step_key="rebar",
            attempt=attempt, seen_fact_event_ids=seen,
        )  # fmt: skip
        refused_json(world, before, (status, got), ASSIGNEE_TEXT, "cbrooks confirms rebar")
        for who in ("cbrooks", "pnair"):
            before = world.events()
            refused_web(
                world,
                before,
                confirm_post(world, who, akey),
                DOER_TEXT,
                f"{who} confirms the assignment",
            )
        status, headers, body = confirm_post(world, "mokafor", akey)
        check(
            status == 200 and b"Confirmed" in body and "hx-redirect" in headers,
            f"mokafor: {status}",
        )
        ok("the outsider mokafor confirms the assignment")
    check(status_of(world, akey) == "Confirmed", f"the assignment is {status_of(world, akey)}")
    steps = steps_of(world, work.key)
    for step in STEPS:
        check(steps[step]["state"] == "confirmed", f"{step} is {steps[step]['state']}")
    after_pct = earned(world, work.iwp_id)
    if fresh:
        check(
            after_pct > before_pct,
            f"the earned percent is {after_pct}, not higher than {before_pct}",
        )
    ok(f"formwork and rebar are confirmed; earned moved from {before_pct} to {after_pct}")
    return "the crew's refusals held; the outsider confirmed; earned moved on the confirm only"


CLAUSES: dict[str, Callable[[World], str]] = {"crew": crew, "offer": offer, "sign": sign}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode in CLAUSES:
        run_clause(mode, CLAUSES)
    else:
        print("usage: p2_rt2a_demo.py {crew|offer|sign}", file=sys.stderr)
        raise SystemExit(2)
