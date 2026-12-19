"""Driver for dev/demos/P2-RT1.sh: demo clauses 1 to 4 (ticket P2-RT1-T5c1).

Modes: ``publish`` (clause 1), ``create`` (2), ``offer`` (3), ``record`` (4). Modes ``hold``,
``confirm``, ``credit``, ``hidden`` (clauses 5 to 8) are ``CLAUSES`` of ``p2_rt1_demo_b.py``
(ticket P2-RT1-T5c2). The web of the running ``tl serve`` at TL_DEMO_URL, the JSON API as the
demo people, and the ledger in TL_DB read directly. The driver never imports ``dev.seed``.
Each mode prints ``ok <what>`` lines and a final ``RESULT <line>``; a miss prints ``FAIL``.
"""

from __future__ import annotations

import copy
import importlib
import importlib.util
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target
from tl_core import confidentiality as cf
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import Web, check, miss, ok  # noqa: E402

# Copied from dev/seed/demo_project/route.py (T5a pins them); the driver does not import the seed.
PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
PACKAGE = "co.acme.routes@1.0.0"
ROUTE_ID = "concrete-pour"
WORK_ITEM = "Driver pour slab"  # the scope item clause 2 makes
OFFERED = ("formwork", "rebar", "embeds")
STEP_NAMES = ("Formwork", "Reinforcement", "Embeds")
TODAY = datetime.now(UTC).date()
REPO = Path(__file__).resolve().parents[2]
PACKAGE_FILE = REPO / "schema" / "fixtures" / "packages" / "co.acme.routes@1.0.0.yaml"
PLATFORM_FILE = REPO / "schema" / "settings" / "platform.yaml"
BASE_ADDRESS = '  - key: api.public_base_url\n    type: string\n    default: ""\n'
ITEM_SQL = (
    "SELECT id FROM cur_core_record WHERE type = 'awp.ScopeItem' AND scope = :s "
    "AND title = :t AND NOT voided"
)


class World:
    """The ledger in TL_DB, the server at TL_DEMO_URL, the demo people's password."""

    def __init__(self) -> None:
        self.backend = open_backend(as_target(os.environ["TL_DB"]))
        self.url = os.environ["TL_DEMO_URL"]
        self.password = os.environ["P2_RT1_PASSWORD"]
        self._apis: dict[str, Api] = {}

    def rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        with self.backend(True) as uow:
            return [dict(r._mapping) for r in uow.conn().execute(text(sql), params).all()]

    def one(self, sql: str, **params: Any) -> dict[str, Any]:
        found = self.rows(sql, **params)
        if not found:
            miss(f"no row for {sql} {params}")
        return found[0]

    def scalar(self, sql: str, **params: Any) -> Any:
        return next(iter(self.one(sql, **params).values()))

    def events(self) -> int:
        return int(self.scalar("SELECT COUNT(*) AS n FROM events"))

    def api(self, who: str) -> Api:
        if who not in self._apis:
            body = json.dumps({"username": who, "password": self.password}).encode()
            status, got = Api(self.url, "").raw("POST", "/auth/sign-in", body, "application/json")
            check(status == 200 and isinstance(got, dict), f"the {who} API sign-in: {status}")
            self._apis[who] = Api(self.url, got["token"])
        return self._apis[who]

    def web(self, who: str) -> Web:
        """A browser signed in as ``who``; the CSRF token is read from the my-work page."""
        web = Web(self.url)
        body = urllib.parse.urlencode({"username": who, "password": self.password}).encode()
        status, _, _ = web.send(
            "POST", "/web/sign-in", body, "application/x-www-form-urlencoded", {"Origin": web.base}
        )
        check(status == 303, f"the {who} sign-in: expected 303, got {status}")
        web.get(f"/web/p/{PROJECT}/my-work")
        check(web.csrf() != "", f"no CSRF token on my-work for {who}")
        return web

    def work(self) -> Work:
        items = self.rows(ITEM_SQL, s=SCOPE, t=WORK_ITEM)
        check(items, "run clause 2 (create) first")
        item_id = str(items[0]["id"])
        found = self.rows(
            "SELECT r.id AS id, r.key AS key FROM cur_route_traveler t "
            "JOIN cur_core_record r ON r.id = t.id WHERE t.subject_id = :i",
            i=item_id,
        )
        check(found, "run clause 2 (create) first")
        iwp = self.iwp_of(item_id)
        check(iwp is not None, "run clause 2 (create) first")
        return Work(str(found[0]["key"]), str(found[0]["id"]), item_id, str(iwp))

    def iwp_of(self, item_id: str) -> str | None:
        sql = (
            "SELECT l.from_id AS id FROM cur_links l JOIN cur_awp_iwp i ON i.id = l.from_id "
            "WHERE l.to_id = :i AND l.status = 'active'"
        )
        rows = self.rows(sql, i=item_id)
        return str(rows[0]["id"]) if rows else None

    def close(self) -> None:
        self.backend.close()


@dataclass(frozen=True)
class Work:
    """The working traveler: its key and id, the scope item it is on, and the IWP holding it."""

    key: str
    id: str
    item_id: str
    iwp_id: str


class Api:
    """The JSON API as one person (a bearer token); bodies answer as JSON when they can."""

    def __init__(self, base: str, token: str) -> None:
        self.base = base.rstrip("/")
        self.token = token

    def raw(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        ctype: str | None = None,
        **query: Any,
    ) -> tuple[int, Any]:
        url = self.base + path + ("?" + urllib.parse.urlencode(query) if query else "")
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Authorization", f"Bearer {self.token}")
        if ctype is not None:
            req.add_header("Content-Type", ctype)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                status, data = resp.status, resp.read()
        except urllib.error.HTTPError as err:
            status, data = err.code, err.read()
        if not data:
            return status, None
        try:
            return status, json.loads(data)
        except ValueError:
            return status, data.decode("utf-8", "replace")

    def get(self, path: str, **query: Any) -> tuple[int, Any]:
        return self.raw("GET", path, **query)

    def command(self, name: str, **fields: Any) -> tuple[int, Any]:
        body = json.dumps({"scope": SCOPE, **fields}).encode()
        return self.raw("POST", f"/commands/{name}", body, "application/json")

    def ok(self, name: str, **fields: Any) -> Any:
        status, got = self.command(name, **fields)
        if status != 200:
            detail = got.get("message") if isinstance(got, dict) else got
            miss(f"{name}: {status} {detail}")
        return got


def refused(body: bytes | str, text_: str) -> bool:
    """The status line ``! <text>`` is in the body (a web refusal)."""
    shown = body.decode("utf-8", "replace") if isinstance(body, bytes) else body
    return f"! {text_}" in shown


def json_of(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def ensure_iwp(world: World, item_id: str) -> str:
    """The IWP holding the item; the field engineer makes one (and adds the item) when none."""
    found = world.iwp_of(item_id)
    if found is not None:
        return found
    api = world.api("lhartmann")
    made = api.ok(
        "CreateIwp",
        discipline="PIP",
        title="Driver pour package",
        planned_start=TODAY.isoformat(),
        foreman="user:lhartmann",
    )
    iwp = str(made["stream_id"])
    api.ok("AddIwpScope", iwp=iwp, items=[item_id])
    return iwp


def assignment_key(world: World, traveler_id: str, step_key: str) -> str | None:
    sql = (
        "SELECT r.key AS key FROM cur_assign_assignment_line l "
        "JOIN cur_core_record r ON r.id = l.assignment_id "
        "WHERE l.traveler_id = :t AND l.step_key = :k AND l.kind = 'step' ORDER BY r.key"
    )
    rows = world.rows(sql, t=traveler_id, k=step_key)
    return str(rows[0]["key"]) if rows else None


def steps_of(world: World, key: str) -> dict[str, dict[str, Any]]:
    status, body = world.api("lhartmann").get(f"/projects/{PROJECT}/travelers/{key}")
    check(status == 200, f"the traveler {key} answered {status}")
    return {step["step_key"]: step for step in body["steps"]}


def run_clause(name: str, table: dict[str, Callable[[World], str]]) -> None:
    world = World()
    try:
        line = table[name](world)
    finally:
        world.close()
    print(f"RESULT {line}")


# Clause 1: the five refused variants of the route (S1 texts), one new version each.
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
        "unbuilt sign",
        lambda s: s["rebar"].update(sign={"role": "controller"}),
        ("step rebar names sign, which is not published yet",),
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
    for number, (label, mutate, expect) in enumerate(VARIANTS, start=1):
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
    return "package published; 5 bad routes refused, ledger unchanged"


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
        "SELECT r.key AS key, s.state AS state FROM cur_core_record r "
        "LEFT JOIN cur_workflow_state s ON s.record_id = r.id WHERE r.id = :i",
        i=gates["client-hold"],
    )
    check(insp["state"] == "Planned", f"the hold inspection is {insp['state']}, not Planned")
    detail = steps_of(world, row["key"])["client-hold"]
    check(detail["inspection_key"] == insp["key"], "the detail does not link the hold inspection")


def create(world: World) -> str:
    seeded = world.rows(
        "SELECT id, key FROM cur_core_record WHERE type = 'route.Traveler' AND scope = :s "
        "AND NOT voided ORDER BY key",
        s=SCOPE,
    )
    check(len(seeded) >= 2, "fewer than two seeded travelers")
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
            route_package=PACKAGE,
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
        today, tomorrow = TODAY.isoformat(), (TODAY + timedelta(days=1)).isoformat()
        fields = [
            ("csrf", lh.csrf()),
            ("assignee", "user:pnair"),
            ("window_start", today),
            ("window_end", tomorrow),
            *[("step", step) for step in OFFERED],
        ]
        status, headers, _ = lh.post(f"/web/p/{PROJECT}/travelers/{work.key}/offer", fields)
        check(status == 200 and "hx-redirect" in headers, f"the offer answered {status}")
        akey = headers["hx-redirect"].rsplit("/", 1)[-1]
    ok(f"offered {len(OFFERED)} steps as assignment {akey[:12]}")
    pn = world.web("pnair")
    state = world.one("SELECT r.status AS s FROM cur_core_record r WHERE r.key = :k", k=akey)
    if state["s"] != "Accepted":
        status, _, _ = pn.post(f"/web/p/{PROJECT}/assignments/{akey}/accept", [("csrf", pn.csrf())])
        check(status == 200, f"the accept answered {status}")
        state = world.one("SELECT r.status AS s FROM cur_core_record r WHERE r.key = :k", k=akey)
    check(state["s"] == "Accepted", f"the assignment is {state['s']}, not Accepted")
    status, page = pn.get(f"/web/p/{PROJECT}/my-work")
    shown = page.decode("utf-8", "replace")
    check(status == 200, f"my work answered {status}")
    check(all(n in shown for n in STEP_NAMES) and work.key in shown, "my work misses the steps")
    ok("pnair's my work names the three steps and the traveler")
    return "offered 3 steps; accepted; listed in my work"


def record_step(world: World, web: Web, key: str, step: str, akey: str, via: str) -> None:
    """Record one step under the assignment by the web form, when it is still ready."""
    if steps_of(world, key)[step]["state"] != "ready":
        ok(f"{step} is already recorded")
        return
    fields = [("csrf", web.csrf()), ("assignment", akey)]
    status, headers, body = web.post(
        f"/web/p/{PROJECT}/travelers/{key}/steps/{step}/record", fields
    )
    check(status == 200 and b"Step recorded" in body, f"recording {step} answered {status}")
    check(headers.get("hx-refresh") == "true", f"recording {step} did not refresh the page")
    ok(f"{step} recorded {via}")


def issue_code(world: World, target_id: str) -> str:
    """A scan code for the traveler; the base address is a scratch copy of the platform settings."""
    shipped = PLATFORM_FILE.read_text(encoding="utf-8")
    check(shipped.count(BASE_ADDRESS) == 1, "the base-address entry is not where the demo expects")
    url = "https://tl.demo.example"
    scratch = Path(os.environ["P2_RT1_WORKDIR"]) / "platform-web.yaml"
    scratch.write_text(
        shipped.replace(BASE_ADDRESS, BASE_ADDRESS.replace('default: ""', f'default: "{url}"')),
        "utf-8",
    )
    os.environ["TL_SETTINGS_PLATFORM_FILE"] = str(scratch)
    cmd = IssueScanCode(actor="user:lhartmann", source="demo", scope=SCOPE, target_id=target_id)
    with world.backend(False) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:lhartmann")
        with cf.use_viewer(viewer):
            issued = service.issue(uow, cmd)
    return str(issued.code)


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
    status, _, _ = pn.post(f"/web/p/{PROJECT}/assignments/{akey}/done", [("csrf", pn.csrf())])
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
DEFERRED = ("hold", "confirm", "credit", "hidden")

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode in CLAUSES:
        run_clause(mode, CLAUSES)
    elif mode in DEFERRED:
        if importlib.util.find_spec("p2_rt1_demo_b") is None:
            print(
                "clauses 5 to 8 come with ticket P2-RT1-T5c2: p2_rt1_demo_b.py is not in the tree",
                file=sys.stderr,
            )
            raise SystemExit(2)
        run_clause(mode, importlib.import_module("p2_rt1_demo_b").CLAUSES)
    else:
        print(
            "usage: p2_rt1_demo.py {publish|create|offer|record|hold|confirm|credit|hidden}",
            file=sys.stderr,
        )
        raise SystemExit(2)
