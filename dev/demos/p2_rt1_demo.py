"""Driver for dev/demos/P2-RT1.sh: demo clauses 1 to 4 (ticket P2-RT1-T5c1).

Modes: ``publish`` (clause 1), ``create`` (2), ``offer`` (3), ``record`` (4). Modes ``hold``
and ``confirm`` (clauses 5, 6) are ``CLAUSES`` of ``p2_rt1_demo_b.py``, ``credit`` and ``hidden``
(7, 8) of ``p2_rt1_demo_c.py`` (ticket P2-RT1-T5c2). The shared contract (``World``, ``Api``, ...)
is ``p2_rt1_world.py``.
Each mode prints ``ok <what>`` lines and a final ``RESULT <line>``; a miss prints ``FAIL``.
"""

from __future__ import annotations

import copy
import importlib
import json
import re
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import Web, check, ok  # noqa: E402
from p2_rt1_world import (  # noqa: E402
    ITEM_SQL,
    OFFERED,
    PACKAGE,
    PACKAGE_NAME,
    PROJECT,
    ROUTE_ID,
    SCOPE,
    STEP_NAMES,
    TODAY,
    WORK_ITEM,
    World,
    assignment_key,
    ensure_iwp,
    issue_code,
    json_of,
    steps_of,
)

REPO = Path(__file__).resolve().parents[2]
PACKAGE_FILE = REPO / "schema" / "fixtures" / "packages" / "co.acme.routes@1.0.0.yaml"


def run_clause(name: str, table: dict[str, Callable[[World], str]]) -> None:
    world = World()
    try:
        line = table[name](world)
    finally:
        world.close()
    print(f"RESULT {line}")


# Clause 1: the refused variants of the route (S1 texts), one new version each.
VARIANTS: list[tuple[str, Callable[[dict[str, Any]], None], tuple[str, ...]]] = [
    (
        "cycle",
        lambda s: s["formwork"].update(after=["cure"]),
        (
            "R003 routes.concrete-pour.v1.steps",
            "the order of the steps of concrete-pour version 1 has a cycle",
        ),
    ),
    (
        "unknown after",
        lambda s: s["formwork"].update(after=["nope"]),
        ("step formwork comes after unknown nope",),
    ),
    (
        "unbuilt labour",
        lambda s: s["rebar"].update(labour={"crew": 4}),
        ("step rebar names labour, which is not published yet",),
    ),
    (
        "bad when",
        lambda s: s["cold-weather-protection"].update(
            when={"q": "psets.Site.Cold Weather", "is": True}
        ),
        ("when must name a subject field or a psets.<pset>.<prop> value",),
    ),
]


def publish(world: World) -> str:
    row = world.one("SELECT status FROM cur_core_record WHERE key = :k", k=PACKAGE)
    check(row["status"] == "Published", f"{PACKAGE} is {row['status']}, not Published")
    ok(f"{PACKAGE} is Published")
    author = world.api("ipetrov")
    base = yaml.safe_load(PACKAGE_FILE.read_text(encoding="utf-8"))
    taken = world.rows(
        "SELECT key FROM cur_core_record WHERE key LIKE :k", k="co.acme.routes@1.0.%"
    )
    first = len(taken)  # the shipped 1.0.0 counts; a second run drafts the next versions
    for number, (label, mutate, expect) in enumerate(VARIANTS, start=first):
        spec = copy.deepcopy(base)
        spec["version"] = f"1.0.{number}"
        mutate({step["key"]: step for step in spec["routes"][0]["steps"]})
        content = yaml.safe_dump(spec, sort_keys=False)
        package = str(
            author.ok("DraftSchemaPackage", scope="company", content=content)["stream_id"]
        )
        author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
        before = world.events()
        status, got = author.command("SubmitSchemaPackage", scope="company", package_id=package)
        shown = json.dumps(got)
        check(status == 422 and all(t in shown for t in expect), f"{label}: {status} {shown[:200]}")
        check(world.events() == before, f"{label}: the refused submit wrote events")
        ok(f"{label}: refused (422), nothing written")
    return f"package published; {len(VARIANTS)} bad routes refused, ledger unchanged"


def configuration(world: World, traveler_id: str) -> None:
    """The traveler's route configuration, its hold inspection (Planned) and the detail's link."""
    sql = (
        "SELECT r.key AS key, t.route_package, t.route_id, t.route_version, t.route_hash, "
        "t.steps_json, t.gate_inspections_json FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE t.id = :t"
    )
    row = world.one(sql, t=traveler_id)
    steps = json_of(row["steps_json"])
    gates = json_of(row["gate_inspections_json"])
    check(row["route_package"] == PACKAGE and row["route_id"] == ROUTE_ID, "the route is not set")
    check(int(row["route_version"]) == 1 and bool(row["route_hash"]), "no version 1 and hash")
    check(len(steps) == 7 and sum(1 for s in steps if s["included"]) == 6, "not 6 of 7 included")
    excluded = [s for s in steps if not s["included"]]
    check(
        [s["key"] for s in excluded] == ["cold-weather-protection"] and excluded[0]["reason"],
        "cold-weather-protection is not excluded with a reason",
    )
    check("client-hold" in gates, "no hold inspection named for client-hold")
    insp = world.one(
        "SELECT r.key AS key, COALESCE(s.state, 'Planned') AS state FROM cur_core_record r "
        "LEFT JOIN cur_workflow_state s ON s.record_id = r.id WHERE r.id = :i",
        i=gates["client-hold"],
    )
    check(insp["state"] == "Planned", f"the hold inspection is {insp['state']}, not Planned")
    detail = steps_of(world, row["key"])["client-hold"]
    check(detail["inspection_key"] == insp["key"], "the detail does not link the hold inspection")


def adopt_routes(world: World) -> None:
    """P200 adopts the route package before a traveler is made: ``mokafor``, its approver
    (``ipetrov`` wrote it). A project that pins a version of it already keeps that pin."""
    name, version = PACKAGE.split("@")
    pinned = world.rows(
        "SELECT semver AS v FROM cur_schemareg_adoption WHERE project = :p AND package = :n",
        p=PROJECT,
        n=name,
    )
    if not pinned:
        world.api("mokafor").ok(
            "AdoptSchemaPackage", scope="company", project=PROJECT, package=name, version=version
        )
    ok(f"P200 has adopted {name}@{pinned[0]['v'] if pinned else version}")


def create(world: World) -> str:
    seeded = world.rows(
        "SELECT id, key FROM cur_core_record WHERE type = 'route.Traveler' AND scope = :s "
        "AND NOT voided ORDER BY key",
        s=SCOPE,
    )
    check(len(seeded) >= 2, "fewer than two seeded travelers")
    adopt_routes(world)
    api = world.api("lhartmann")
    items = world.rows(ITEM_SQL, s=SCOPE, t=WORK_ITEM)
    if items:
        item_id = str(items[0]["id"])
    else:
        made = api.ok(
            "CreateScopeItem",
            commodity="concrete",
            description=WORK_ITEM,
            qty="12",
            uom="m3",
            est_hours="8.0",
        )
        item_id = str(made["stream_id"])
    ensure_iwp(world, item_id)
    if not world.rows("SELECT id FROM cur_route_traveler WHERE subject_id = :i", i=item_id):
        api.ok(
            "CreateTraveler",
            subject_id=item_id,
            route_package=PACKAGE_NAME,
            route_id=ROUTE_ID,
            route_version=1,
        )
    work = world.work()
    configuration(world, work.id)
    ok("the working traveler: route version 1, 6 of 7 steps, hold inspection Planned")
    second = str(seeded[1]["id"])
    configuration(world, second)
    lines = world.scalar(
        "SELECT COUNT(*) AS n FROM cur_assign_assignment_line WHERE traveler_id = :t", t=second
    )
    check(lines == 0, "the second seeded traveler has an assignment line")
    ok("the second seeded traveler: configuration, no assignment line")
    return "3 travelers; configuration and hold inspection recorded"


def offer(world: World) -> str:
    work = world.work()
    akey = assignment_key(world, work.id, OFFERED[0])
    lh = world.web("lhartmann")
    if akey is None:
        # from yesterday: "my work" asks for the day on the site, behind UTC in the evening
        first, last = (TODAY + timedelta(days=n) for n in (-1, 1))
        fields = [
            ("csrf", lh.csrf()),
            ("assignee", "user:pnair"),
            ("window_start", first.isoformat()),
            ("window_end", last.isoformat()),
            *[("step", step) for step in OFFERED],
        ]
        status, headers, _ = lh.post(f"/web/p/{PROJECT}/travelers/{work.key}/offer", fields)
        check(status == 200 and "hx-redirect" in headers, f"the offer answered {status}")
        akey = headers["hx-redirect"].rsplit("/", 1)[-1]
    ok(f"offered {len(OFFERED)} steps as assignment {akey[:12]}")
    pn = world.web("pnair")
    state = world.one("SELECT r.status AS s FROM cur_core_record r WHERE r.key = :k", k=akey)
    if state["s"] not in ("Accepted", "Done"):  # a second run finds it Done
        status, _, _ = pn.post(f"/web/p/{PROJECT}/assignments/{akey}/accept", [("csrf", pn.csrf())])
        check(status == 200, f"the accept answered {status}")
        state = world.one("SELECT r.status AS s FROM cur_core_record r WHERE r.key = :k", k=akey)
    check(state["s"] in ("Accepted", "Done"), f"the assignment is {state['s']}, not Accepted")
    status, page = pn.get(f"/web/p/{PROJECT}/my-work")
    shown = page.decode("utf-8", "replace")
    check(status == 200, f"my work answered {status}")
    check(all(n in shown for n in STEP_NAMES) and work.key in shown, "my work misses the steps")
    ok("pnair's my work names the three steps and the traveler")
    return "offered 3 steps; accepted; listed in my work"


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


def record(world: World) -> str:
    work = world.work()
    akey = assignment_key(world, work.id, OFFERED[0])
    check(akey is not None, "run clause 3 (offer) first")
    assert akey is not None
    pn = world.web("pnair")
    record_step(world, pn, work.key, "formwork", akey, "by the web form")
    record_step(world, pn, work.key, "embeds", akey, "by the web form")
    code = issue_code(world, work.id)
    status, page = pn.get(f"/web/q/{code}")
    shown = page.decode("utf-8", "replace")
    href = f'href="/web/p/{PROJECT}/travelers/{work.key}"'
    check(status == 200 and work.key in shown and href in shown, f"the QR card answered {status}")
    ok("the QR card shows the traveler and its Open record link")
    record_step(world, pn, work.key, "rebar", akey, "from the QR card")
    state = world.one("SELECT status AS s FROM cur_core_record WHERE key = :k", k=akey)["s"]
    if state != "Done":
        done = f"/web/p/{PROJECT}/assignments/{akey}/done"
        status, _, _ = pn.post(done, [("csrf", pn.csrf())])
        check(status == 200, f"marking the assignment done answered {status}")
    steps = steps_of(world, work.key)
    for step in OFFERED:
        check(steps[step]["state"] == "done", f"{step} is {steps[step]['state']}, not done")
    check(steps["pour"]["state"] == "not_ready", "the pour is not not_ready")
    check(steps["client-hold"]["state"] != "confirmed", "the client hold is confirmed")
    return "3 steps recorded (web form and QR card); the pour is not ready"


CLAUSES: dict[str, Callable[[World], str]] = {
    "publish": publish,
    "create": create,
    "offer": offer,
    "record": record,
}
LATER = {
    "hold": "p2_rt1_demo_b",
    "confirm": "p2_rt1_demo_b",
    "credit": "p2_rt1_demo_c",
    "hidden": "p2_rt1_demo_c",
}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode in CLAUSES:
        run_clause(mode, CLAUSES)
    elif mode in LATER:
        run_clause(mode, importlib.import_module(LATER[mode]).CLAUSES)
    else:
        print(
            "usage: p2_rt1_demo.py {publish|create|offer|record|hold|confirm|credit|hidden}",
            file=sys.stderr,
        )
        raise SystemExit(2)
