"""Driver for dev/demos/P2-REGISTER.sh: demo clauses 8, 9 and 10 (ticket P2-REGISTER-T12a).

Modes, in the order the script runs them after clause 5: ``report`` (clause 8), ``itp`` (10),
``hidden`` (9). Clause 9 restricts an isometric, so it runs last. The shared contract is
``p2_register_world.py``; the helpers that record a step are those of ``p2_register_demo.py``.

Clause 9 compares, it does not count: each surface is asked once with a restricted id or key and
once with one that was never made, and status, headers and body must be equal after the never-made
string is written as the restricted one. The same table is asked before the restriction (the reader
must then tell the two apart, or the surface proves nothing) and after it as ``mokafor`` (who must
still tell them apart).
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import normal  # noqa: E402
from p2_register_demo import (  # noqa: E402
    LEGACY,
    PLAIN,
    filled_form,
    history,
    import_args,
    record_id_of,
    rows_of,
    steps_by_key,
    travelers_of,
)
from p2_register_world import (  # noqa: E402
    ADMIN,
    PACKAGE,
    PROJECT,
    SCOPE,
    World,
    check,
    issue_code,
    miss,
    ok,
)

PACK_2 = f"{PACKAGE}@1.1.0"
REGISTER = f"/projects/{PROJECT}/registers/technical-items"
EXPORT_REFUSED = f"techreg.export needs the controller access word for techreg on {SCOPE}"
REPORT_HEAD = [
    "key", "item_type", "parent", "revision", "state", "credit_qty", "credit_unit",
    "steps_confirmed", "steps_total", "confirmed", "reconfig_due",
]  # fmt: skip
LINE = "PG-7101"
FORMULA_ITEM, FORMULA = "IA-7401-01-W01", "=1+1"
#: The welds clause 10 confirms (two of them inside the isometric clause 9 restricts).
CONFIRMED_HERE = ("PG-7101-01-W02", "PG-7101-01-W03", "PG-7101-02-W01", "PG-7101-02-W02")
#: Who clause 9 asks as. The bite check of the ticket sets this to ``mokafor``.
READER = "treyes"
SECRET_ISO, NEVER_ISO = "PG-7101-02", "PG-7101-09"
SECRET_WELDS = tuple(f"{SECRET_ISO}-W0{n}" for n in range(1, 5))
CONTROL_WELD = "PG-7101-03-W01"


# --- clause 8 -------------------------------------------------------------------------------------


def report_of(world: World, who: str, fmt: str = "csv") -> list[dict[str, str]]:
    lines = world.tl_ok(who, "report", "technical-register", "--project", PROJECT, "--format", fmt)
    if fmt == "jsonl":
        return [json.loads(line) for line in lines]
    table = list(csv.reader(io.StringIO("\n".join(lines))))
    check(table[0] == REPORT_HEAD, f"the report columns are {table[0]}")
    return [dict(zip(table[0], row, strict=True)) for row in table[1:]]


def report(world: World) -> str:
    target = world.item(FORMULA_ITEM)
    world.api("lhartmann").ok("ReviseRegisterItem", item=target, revision=FORMULA)
    ok(f"the revision label of {FORMULA_ITEM} is set to {FORMULA}")
    rows = report_of(world, "lhartmann")
    listed = {row["key"]: row for row in rows_of(world, "list")}
    keys = [row["key"] for row in rows]
    check(len(keys) == len(set(keys)), "the report repeats an item")
    check(set(keys) == set(listed), f"report {len(keys)} rows, register {len(listed)} items")
    ok(f"lhartmann: one row per item ({len(keys)}), columns {','.join(REPORT_HEAD)}")
    by_key = {row["key"]: row for row in rows}
    got = tuple(by_key[PLAIN][n] for n in ("steps_confirmed", "steps_total", "confirmed"))
    check(got == ("2", "3", "Fit-up; Weld"), f"{PLAIN} reads {got}")
    ok(f"{PLAIN}: 2 of 3 steps confirmed (Fit-up; Weld)")
    check(by_key[FORMULA_ITEM]["revision"] == "'" + FORMULA, f"{by_key[FORMULA_ITEM]}")
    ok(f"the formula-like cell of {FORMULA_ITEM} is written '{FORMULA}")
    code, said = world.tl("cbrooks", "report", "technical-register", "--project", PROJECT)
    check(code == 1 and said == [f"error: {EXPORT_REFUSED}"], f"cbrooks: {code} {said[:3]}")
    ok(f"cbrooks is refused: {EXPORT_REFUSED}")
    return (
        f"the report has one row per item ({len(keys)}), {PLAIN} shows its confirmed steps, a "
        "formula-like cell is quoted, cbrooks is refused with the word text"
    )


# --- clause 10 ------------------------------------------------------------------------------------


def confirm_welds(world: World) -> None:
    foreman, lead = world.api("cbrooks"), world.api("lhartmann")
    for weld in CONFIRMED_HERE:
        key = travelers_of(world, weld)[0]["key"]
        record_id = record_id_of(world, key)
        photo_on = record_id_of(world, steps_by_key(world, key)["visual"]["inspection_key"])
        for step, form_code in (("fitup", "weld-fitup-record"), ("weld", "weld-record")):
            evidence = filled_form(world, form_code, record_id, photo_on)
            foreman.ok("RecordStep", traveler_id=record_id, step_key=step, evidence=evidence)
            facts = [
                e
                for e in history(world, record_id)
                if e["event_type"] == "Step.Recorded" and e["payload"]["step_key"] == step
            ]
            check(len(facts) == 1, f"{weld} {step} has {len(facts)} facts")
            by = facts[0]["payload"]["recorded_by"]
            check(by == "user:cbrooks", f"{weld} {step} was recorded by {by}")
            lead.ok(
                "ConfirmStep",
                traveler_id=record_id,
                step_key=step,
                attempt=1,
                seen_fact_event_ids=[facts[0]["event_id"]],
            )
        states = {k: v["state"] for k, v in steps_by_key(world, key).items()}
        check((states["fitup"], states["weld"]) == ("confirmed", "confirmed"), f"{weld}: {states}")
    ok(f"lhartmann confirms fit-up and weld, recorded by cbrooks, on {', '.join(CONFIRMED_HERE)}")


def sections_of(world: World, who: str, key: str) -> dict[str, list[list[str]]]:
    """The computed tables of ``tl techreg show``, by section key."""
    out = world.tl_ok(who, "techreg", "show", key, "--project", PROJECT, "--json")
    return {s["name"]: [list(r) for r in s["rows"]] for s in json.loads(out[-1])["sections"]}


def steps_rollup(total: int, fitup: int, weld: int) -> list[list[str]]:
    """The roll-up rows of a line whose ``total`` welds all have a traveler."""
    steps = (
        ("Fit-up", f"{fitup} of {total}"),
        ("Weld", f"{weld} of {total}"),
        ("Visual inspection", f"0 of {total}"),
        ("Post-weld heat treatment", "0 of 0"),
        ("Radiography", "0 of 0"),
    )
    return [["Weld", str(total), str(total), name, said] for name, said in steps]


def rollup_everywhere(world: World, who: str, total: int, fitup: int, weld: int) -> None:
    """The line's roll-up on the CLI, the web record page and the register API, for ``who``."""
    want = steps_rollup(total, fitup, weld)
    # the isometrics have no route, so the welds are the only rows
    got = sections_of(world, who, LINE).get("rollup")
    check(got == want, f"{who}: tl techreg show {LINE} has {got}")
    status, body = world.api(who).get(f"{REGISTER}/records/{LINE}")
    check(status == 200, f"{who}: the register record of {LINE} answered {status}")
    said = {s["name"]: [list(r) for r in s["rows"]] for s in body["sections"]}.get("rollup")
    check(said == want, f"{who}: GET .../records/{LINE} has {said}")
    status, page = world.web(who).get(f"/web/p/{PROJECT}/records/{world.item(LINE)}")
    check(status == 200, f"{who}: the record page of {LINE} answered {status}")
    text = page.decode("utf-8", "replace")
    check("Progress under this item" in text, f"{who}: the page of {LINE} has no roll-up")
    table = text.split("Progress under this item", 1)[1].split("</table>", 1)[0]
    cells_of = [
        [
            unescape(re.sub(r"<[^>]+>", "", c)).strip()
            for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        ]
        for r in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S)
    ]
    check([r for r in cells_of if r] == want, f"{who}: the page of {LINE} has {cells_of}")


def itp(world: World) -> str:
    confirm_welds(world)
    plan = sections_of(world, "lhartmann", PLAIN).get("itp")
    want = [["Visual inspection", "hold", "contractor", "weld-visual"]]
    check(plan == want, f"the inspection and test plan of {PLAIN} is {plan}")
    ok(
        f"tl techreg show {PLAIN}: the plan is Visual inspection, hold, contractor, weld-visual, "
        "and no other row"
    )
    rollup_everywhere(world, "lhartmann", 12, 5, 5)
    ok(f"{LINE}: fit-up 5 of 12, weld 5 of 12, visual 0 of 12 on the CLI, the web page and the API")
    return (
        "the plan of a weld is the visual hold alone; the roll-up of PG-7101 (fit-up 5 of 12, weld "
        "5 of 12, visual 0 of 12) is the same on the CLI, the web record page and the API"
    )


# --- clause 9 -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Answer:
    status: int
    headers: dict[str, str]
    body: str


#: Headers that differ between any two requests.
PER_REQUEST = frozenset({"date", "server", "x-request-id", "set-cookie"})


@dataclass(frozen=True)
class Surface:
    name: str
    ask: Callable[[str, str], Answer]  # (who, the id, key or code asked for)
    hidden: str
    never: str


class Doors:
    """Every door of the product the table asks, as one person."""

    def __init__(self, world: World) -> None:
        self.world = world
        self._webs: dict[str, Any] = {}
        self.tokens: dict[str, str] = {}  # of those who have no password: the agent

    def http(
        self, token: str, method: str, path: str, query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> Answer:  # fmt: skip
        url = self.world.url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {token}")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                status, raw, got = resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as err:
            status, raw, got = err.code, err.headers, err.read()
        headers = {k.lower(): v for k, v in raw.items() if k.lower() not in PER_REQUEST}
        return Answer(status, headers, got.decode("utf-8", "replace"))

    def get(self, who: str, path: str, **query: Any) -> Answer:
        token = self.tokens.get(who) or self.world.api(who).token
        return self.http(token, "GET", path, query)

    def post(self, who: str, command: str, **fields: Any) -> Answer:
        body = {"scope": SCOPE, **fields}
        return self.http(self.world.api(who).token, "POST", f"/commands/{command}", body=body)

    def new_browsers(self, *who: str) -> None:
        """A fresh web session per pass: the scan page allows ten misses in one session."""
        self._webs = {name: self.world.web(name) for name in who}

    def page(self, who: str, path: str) -> Answer:
        status, headers, data = self._webs[who].send("GET", path)
        kept = {k: v for k, v in headers.items() if k not in PER_REQUEST}
        return Answer(status, kept, normal(data))

    def cli(self, who: str, *args: str, stdin: str | None = None) -> Answer:
        env = {**os.environ, "TL_SESSION_FILE": str(self.world.workdir / f"session-{who}.json")}
        done = subprocess.run(
            ["tl", *args], env=env, input=stdin, capture_output=True, text=True, timeout=300,
            check=False,
        )  # fmt: skip
        err = "\n".join(x for x in done.stderr.splitlines() if "UV_NATIVE_TLS" not in x)
        return Answer(done.returncode, {}, f"stdout:\n{done.stdout}\nstderr:\n{err}")


def as_hidden(answer: Answer, surface: Surface) -> Answer:
    """The never-made answer with what was asked written as the restricted id or key."""
    swap = lambda text: text.replace(surface.never, surface.hidden)  # noqa: E731
    headers = {k: swap(v) for k, v in answer.headers.items()}
    return Answer(answer.status, headers, swap(answer.body))


def compared(who: str, surfaces: list[Surface]) -> list[tuple[Surface, list[str]]]:
    """Each surface with its differences for ``who``; a few are asked at a time (reads only, and
    commands that are refused)."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(zip(surfaces, pool.map(lambda s: differences(who, s), surfaces), strict=True))


def differences(who: str, surface: Surface) -> list[str]:
    """What tells the restricted value from the never-made one for ``who``; empty when nothing."""
    got = surface.ask(who, surface.hidden)
    want = as_hidden(surface.ask(who, surface.never), surface)
    check(429 not in (got.status, want.status), f"{surface.name}: rate limited, nothing compared")
    found: list[str] = []
    if got.status != want.status:
        found.append(f"status {got.status} vs {want.status}")
    if got.headers != want.headers:
        names = sorted(
            k for k in {*got.headers, *want.headers} if got.headers.get(k) != want.headers.get(k)
        )
        found.append("headers " + ", ".join(f"{k}={got.headers.get(k)!r}" for k in names))
    if got.body != want.body:
        at = next(
            (i for i, (a, b) in enumerate(zip(got.body, want.body, strict=False)) if a != b),
            min(len(got.body), len(want.body)),
        )
        found.append(
            f"body at {at}: {got.body[max(at - 40, 0) : at + 120]!r} vs "
            f"{want.body[max(at - 40, 0) : at + 120]!r}"
        )
    return found


@dataclass(frozen=True)
class Secret:
    """One record clause 9 hides: what it is, its key and id, and the never-made ones."""

    kind: str  # iso, weld, traveler, inspection
    key: str
    id: str
    never_key: str
    never_id: str


def never_number(key: str) -> str:
    """``P200-TRV-0007`` as ``P200-TRV-9007``: the same shape, never allocated here."""
    return re.sub(r"(\d)(\d+)$", r"9\2", key)


def secrets_of(world: World) -> list[Secret]:
    def made(kind: str, key: str, never_key: str) -> Secret:
        record_id = record_id_of(world, key)
        return Secret(kind, key, record_id, never_key, record_id[:-4] + "ZZZZ")

    found = [made("iso", SECRET_ISO, NEVER_ISO)]
    for weld in SECRET_WELDS:
        never_weld = weld.replace(SECRET_ISO, NEVER_ISO)
        found.append(made("weld", weld, never_weld))
        rows = travelers_of(world, weld)
        check(len(rows) == 1, f"{weld} has {len(rows)} travelers")
        traveler = str(rows[0]["key"])
        found.append(made("traveler", traveler, never_number(traveler)))
        inspection = str(steps_by_key(world, traveler)["visual"]["inspection_key"])
        found.append(made("inspection", inspection, never_number(inspection)))
    status, _ = world.api(ADMIN).get("/records/lookup", scope=SCOPE, key=NEVER_ISO)
    check(status == 404, f"{NEVER_ISO} exists: {status}")
    for one in found:
        for path, query in (("/records/lookup", {"scope": SCOPE, "key": one.never_key}),
                            (f"/records/{one.never_id}", {})):  # fmt: skip
            status, _ = world.api(ADMIN).get(path, **query)
            check(status == 404, f"the never-made {one.never_key} / {one.never_id} exists")
    return found


#: Read routes of any record, asked by its id.
BY_ID = (
    "", "/history", "/links", "/trace", "/expected-links", "/files", "/activity", "/thread",
    "/actions", "/addable-properties", "/workflow", "/conformance", "/checks", "/body",
    "/locations",
)  # fmt: skip


def table(doors: Doors, secrets: list[Secret], codes: list[tuple[str, str]]) -> list[Surface]:
    """``codes`` are ``(what the code is on, the code)``. In a path, a query value or a command
    line ``{}`` stands for the id, key or code asked for."""
    out: list[Surface] = []
    taken: set[str] = set()

    def api(path: str, /, **query: str) -> Callable[[str, str], Answer]:
        def ask(who: str, v: str) -> Answer:
            return doors.get(who, path.format(v), **{k: x.format(v) for k, x in query.items()})

        return ask

    def web(path: str) -> Callable[[str, str], Answer]:
        return lambda who, v: doors.page(who, path.format(v))

    def cli(*args: str) -> Callable[[str, str], Answer]:
        return lambda who, v: doors.cli(who, *(a.format(v) for a in args), "--project", PROJECT)

    for s in secrets:
        by_id: list[tuple[str, Callable[[str, str], Answer]]] = [
            (f"GET /records/{{id}}{suffix}", api("/records/{}" + suffix)) for suffix in BY_ID
        ]
        by_id += [
            ("GET /links/counts", api("/links/counts", record_id="{}")),
            ("GET /feed?record_id", api("/feed", scope=SCOPE, record_id="{}")),
            ("web record page", web(f"/web/p/{PROJECT}/records/{{}}")),
        ]
        by_key = [
            ("GET /records/lookup", api("/records/lookup", scope=SCOPE, key="{}")),
            ("GET /links/search", api("/links/search", scope=SCOPE, q="{}")),
            ("GET /records?q", api("/records", scope=SCOPE, q="{}")),
            ("GET /records/count?q", api("/records/count", scope=SCOPE, q="{}")),
            ("GET /feed?tag", api("/feed", scope=SCOPE, tag="{}")),
            ("GET /feed/complete", api("/feed/complete", scope=SCOPE, sigil="#", prefix="{}")),
            ("GET /qr/codes", api("/qr/codes", project=PROJECT, record="{}")),
        ]
        shell = [
            ("tl record show", cli("record", "show", "{}")),
            ("tl qr ls", cli("qr", "ls", "{}")),
        ]
        if s.kind in ("iso", "weld"):
            panel = f"/web/p/{PROJECT}/registers/technical-items/panel/{{}}"
            travelers = f"/projects/{PROJECT}/travelers"
            by_key += [
                ("GET register record", api(f"{REGISTER}/records/{{}}")),
                ("web register panel", web(panel)),
                ("GET register list?parent_key", api(REGISTER, filter="parent_key:{}")),
                ("GET travelers?subject_key", api(travelers, subject_key="{}")),
                (
                    "GET inspections?subject",
                    api("/quality/inspections", project=PROJECT, subject="{}"),
                ),
            ]
            shell += [
                ("tl techreg show", cli("techreg", "show", "{}")),
                ("tl techreg list parent_key", cli("techreg", "list", "--filter", "parent_key={}")),
            ]
        if s.kind == "traveler":
            by_key += [
                ("GET traveler", api(f"/projects/{PROJECT}/travelers/{{}}")),
                ("web traveler page", web(f"/web/p/{PROJECT}/travelers/{{}}")),
            ]
            shell.append(("tl traveler show", cli("traveler", "show", "{}")))
        if s.kind == "inspection":
            by_key.append(
                ("GET inspection", api("/quality/inspections/{}", project=PROJECT)),
            )
            shell.append(("tl insp show", cli("insp", "show", "{}")))
        if s.kind not in taken:  # the command line is asked about one record of each kind
            by_key += shell
            taken.add(s.kind)
        out += [Surface(f"{n} ({s.key})", ask, s.id, s.never_id) for n, ask in by_id]
        out += [Surface(f"{n} ({s.key})", ask, s.key, s.never_key) for n, ask in by_key]

    def resolve(who: str, v: str) -> Answer:
        return doors.cli(who, "qr", "resolve", "--project", PROJECT, stdin=v + "\n")

    for on, code in codes:
        nothing = "2" * len(code)
        # the other welds' codes go to the API and the command line: the web page limits misses
        if on in (SECRET_ISO, SECRET_WELDS[0]) or on.startswith("its"):
            out.append(Surface(f"web scan card ({on})", web("/web/q/{}"), code, nothing))
        out.append(Surface(f"GET /qr/resolve ({on})", api("/qr/resolve/{}"), code, nothing))
        if on in (SECRET_ISO, SECRET_WELDS[0]) or on.startswith("its"):
            out.append(Surface(f"tl qr resolve ({on})", resolve, code, nothing))
    return out


def command_table(doors: Doors, secrets: list[Secret]) -> list[Surface]:
    """Commands that name a restricted record: asked only after the restriction, and only as the
    reader, so that no positive control ever runs them."""
    out: list[Surface] = []
    post = doors.post
    for s in secrets:
        if s.kind not in ("iso", "weld"):
            continue
        for name, field, extra in (
            ("SetItemClass", "item", {"item_class": "internal", "reason": "compare"}),
            ("ReviseRegisterItem", "item", {"revision": "Z"}),
            ("VoidItem", "item", {"reason": "compare"}),
            ("SupersedeItem", "item", {"key": "PG-7101-SUP", "reason": "compare"}),
            ("CreateTravelers", "under", {}),
        ):
            out.append(
                Surface(
                    f"{name} ({s.key})",
                    lambda w, v, n=name, f=field, e=extra: post(w, n, **{f: v}, **e),
                    s.id,
                    s.never_id,
                )
            )
    iso = secrets[0]
    out.append(
        Surface(
            f"CreateItem under the hidden parent ({iso.key})",
            lambda w, v: post(
                w,
                "CreateItem",
                item_type="piping.weld",
                pack=PACK_2,
                parent_id=v,
                local_no="W09",
                values={
                    "weld": {
                        "size_in": 6,
                        "weld_type": "BW",
                        "shop_or_field": "shop",
                        "pwht_required": False,
                    }
                },
            ),  # fmt: skip
            iso.id,
            iso.never_id,
        )
    )
    return out


def feed_of(doors: Doors, who: str) -> str:
    """Every line of the project's feed that ``who`` reads."""
    seen: list[str] = []
    before: int | None = None
    while True:
        query: dict[str, Any] = {"scope": SCOPE, "limit": 200}
        if before is not None:
            query["before_seq"] = before
        got = doors.get(who, "/feed", **query)
        check(got.status == 200, f"{who}: the feed answered {got.status}")
        seen.append(got.body)
        before = json.loads(got.body).get("next_before")
        if before is None:
            return "".join(seen)


def total_of(doors: Doors, who: str, path: str, **query: Any) -> int:
    got = doors.get(who, path, **query)
    check(got.status == 200, f"{who}: {path} answered {got.status} {got.body[:200]}")
    body = json.loads(got.body)
    return int(body["total"] if "total" in body else body["count"])


def counts(doors: Doors, who: str) -> dict[str, int]:
    return {
        "register items": total_of(doors, who, REGISTER),
        "travelers": total_of(doors, who, f"/projects/{PROJECT}/travelers"),
        "inspections": total_of(doors, who, "/quality/inspections", project=PROJECT),
        "item records": total_of(
            doors, who, "/records/count", scope=SCOPE, record_type="techreg.Item"
        ),
    }


def plan_of(doors: Doors, who: str, name: str, kind: str, text: str) -> Answer:
    """``tl techreg import`` of ``text`` as a dry run."""
    folder = doors.world.workdir / "plans"
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}.csv"
    path.write_text(text, encoding="utf-8")
    args = list(import_args("p200-weld-list-rev-d", kind, PACK_2))
    args[2] = str(path)
    return doors.cli(who, *args)


def plan_counts(answer: Answer) -> dict[str, int]:
    found = re.search(r"^new=.*$", answer.body, re.M)
    if found is None:
        miss(f"no plan in {answer.body[:300]}")
    return {k: int(v) for k, v in (p.split("=") for p in found[0].split())}


def import_files() -> dict[str, tuple[str, str]]:
    """Name: (import kind, text). ``never`` is the same file with the never-made isometric."""
    welds = (LEGACY / "p200-weld-list-rev-d.csv").read_text(encoding="utf-8")
    lines = welds.splitlines()
    without = [x for x in lines if not x.startswith(f"{SECRET_ISO},")]
    isos = (LEGACY / "p200-iso-list.csv").read_text(encoding="utf-8")
    return {
        "welds": ("welds", welds),
        "welds-never": ("welds", welds.replace(SECRET_ISO, NEVER_ISO)),
        "welds-without": ("welds", "\n".join(without) + "\n"),
        "isos": ("isos", isos),
    }


def check_plans(doors: Doors, reader: str, before: dict[str, Answer]) -> None:
    files = import_files()
    after = {name: plan_of(doors, reader, name, *files[name]) for name in files}
    admin = {name: plan_of(doors, ADMIN, name, *files[name]) for name in files}
    got, want = after["welds"], after["welds-never"]
    swapped = Answer(want.status, want.headers, want.body.replace(NEVER_ISO, SECRET_ISO))
    check(got == swapped, f"LEAK import plan: {got.body!r} vs {swapped.body!r}")
    ok(f"9. the weld plan with {SECRET_ISO} equals the one with {NEVER_ISO} (rows, counts, exit)")
    mine, all_ = plan_counts(after["welds"]), plan_counts(admin["welds"])
    check(mine["unchanged"] == all_["unchanged"] - 4, f"unchanged {mine} vs {all_}")
    check(mine["invalid"] == all_["invalid"] + 4, f"invalid {mine} vs {all_}")
    check(SECRET_ISO not in after["welds-without"].body, "the plan lists a hidden weld as removed")
    check(SECRET_ISO in admin["welds-without"].body, f"{ADMIN}'s plan does not list the welds")
    gone, full = plan_counts(after["welds-without"]), plan_counts(admin["welds-without"])
    check(gone["removed"] == full["removed"] - 4, f"removed {gone} vs {full}")
    ok("9. the plan counts drop the 4 welds (unchanged, removed); mokafor's still have them")
    said = [x for x in after["isos"].body.splitlines() if x.startswith("!")]
    check(said == ["! line 3: key not available"], f"the isometric plan of {reader} says {said}")
    check("key not available" not in admin["isos"].body, f"{ADMIN}: {admin['isos'].body}")
    check(plan_counts(before["isos"])["unchanged"] == plan_counts(after["isos"])["unchanged"] + 1,
          "the isometric plan count did not fall by one")  # fmt: skip
    ok(f"9. the isometric plan answers {SECRET_ISO}: key not available (a used key, design R17)")


def create_hidden_key(doors: Doors, reader: str, used: str) -> None:
    """``CreateItem`` with the hidden key answers as with any used key."""
    line = doors.world.item(LINE)

    def make(key: str) -> Answer:
        return doors.post(
            reader, "CreateItem", item_type="piping.iso", pack=PACK_2, parent_id=line, key=key
        )

    before = doors.world.events()
    got, plain = make(SECRET_ISO), make(used)
    check(got.status != 200 and "key not available" in got.body, f"{got.status} {got.body}")
    check(
        (got.status, got.body.replace(SECRET_ISO, used)) == (plain.status, plain.body),
        f"LEAK CreateItem: {got.body} vs {plain.body}",
    )
    check(doors.world.events() == before, "a refused CreateItem wrote events")
    ok(f"9. CreateItem with key {SECRET_ISO}: key not available, as with a used key")


AGENT_READS = (
    ("/projects/{p}/registers", {}),
    ("/projects/{p}/registers/technical-items", {}),
    ("/projects/{p}/registers/technical-items/export", {}),
    ("/projects/{p}/registers/technical-items/records/{weld}", {}),
    ("/projects/{p}/registers/technical-items/options/CreateTravelers/under", {}),
)


def agent_refused(doors: Doors, weld: str, surfaces: list[Surface]) -> None:
    token = os.environ["P2_REGISTER_AGENT_TOKEN"]
    check(token.startswith("tla_"), "no agent token was issued")
    doors.tokens["agent"] = token
    for path, query in AGENT_READS:
        url = path.format(p=PROJECT, weld=weld)
        got = doors.http(token, "GET", url, query)
        if path.endswith("/registers"):
            check(got.status == 200 and json.loads(got.body) == [], f"agent {url}: {got.body}")
        elif path.endswith("/export"):  # this register has no API export, for anybody
            check(got.status == 404, f"agent {url}: {got.status} {got.body}")
        else:
            check(got.status == 403, f"agent {url}: {got.status} {got.body[:200]}")
        check("PG-7101" not in got.body, f"agent {url} names an item")
    ok("9. the agent token: the register list is empty; list, record and options 403; no export")
    reads = [s for s in surfaces if s.name.startswith("GET ")]
    leaks = [f"{s.name}: {'; '.join(f)}" for s, f in compared("agent", reads) if f]
    check(not leaks, f"LEAK to the agent token: {leaks[:10]}")
    ok(f"9. the agent token: {len(reads)} HTTP reads answer hidden as never-made")
    for path, query in ((f"/records/{doors.world.item(weld)}", {}),
                        ("/records/lookup", {"scope": SCOPE, "key": weld})):  # fmt: skip
        got = doors.get("agent", path, **query)
        check(
            got.status == 200 and weld in got.body, f"agent {path}: {got.status} {got.body[:200]}"
        )
    print(
        "KNOWN LIMIT: only the register routes and the report are closed to agents; the agent "
        "token reads an internal item through the generic record routes (GET /records/{id}, "
        "/records/lookup)",
        flush=True,
    )


def item_key_limit(doors: Doors, world: World) -> None:
    """A register item's key fits no numbering pattern, so ``#<key>`` in a post is a topic and
    names no record: no class filter can hide the post. Shown, not hidden by the demo."""
    text = f"#{SECRET_WELDS[0]} typed after the restriction"
    world.api(ADMIN).ok("PostToFeed", body=text)
    got = doors.get(READER, "/feed", scope=SCOPE, tag=SECRET_WELDS[0])
    check(got.status == 200 and text in got.body, f"the typed key is not a topic: {got.body}")
    print(
        f"KNOWN LIMIT: '#<item key>' in a feed post is a plain topic, not a record tag: {READER} "
        "reads such a post whatever the class of the item it names",
        flush=True,
    )


def hidden(world: World) -> str:
    doors = Doors(world)
    secrets = secrets_of(world)
    welds = [s for s in secrets if s.kind == "weld"]
    of_kind = {k: next(s for s in secrets if s.kind == k) for k in ("traveler", "inspection")}
    codes = [(s.key, issue_code(world, s.key)) for s in secrets if s.kind in ("iso", "weld")]
    codes += [(f"its {k}", issue_code(world, s.key)) for k, s in of_kind.items()]
    lead = world.api("lhartmann")
    # a traveler's and an inspection's key fit a numbering pattern, so the post is about the record
    hidden_tags = [f"#{s.key}" for s in of_kind.values()]
    control = str(travelers_of(world, CONTROL_WELD)[0]["key"])
    control_post = f"#{control} root gap to be checked"
    for tag in hidden_tags:
        lead.ok("PostToFeed", body=f"{tag} root gap to be checked")
    lead.ok("PostToFeed", body=control_post)

    surfaces = table(doors, secrets, codes)
    doors.new_browsers(READER)
    told = {s.name for s, found in compared(READER, surfaces) if found}
    ok(f"9. before the restriction {READER} tells {len(told)} of {len(surfaces)} surfaces apart")
    kinds = {re.sub(r" \(.*", "", s.name) for s in surfaces}
    for name in sorted(kinds - {re.sub(r" \(.*", "", n) for n in told}):
        print(f"ok 9. (says the same for both before the restriction: {name})", flush=True)
    files = import_files()
    plans_before = {n: plan_of(doors, READER, n, *files[n]) for n in files}
    totals_before = counts(doors, READER)
    report_before = {r["key"] for r in report_of(world, READER)}
    feed = feed_of(doors, READER)
    check(all(t in feed for t in hidden_tags), f"{READER} does not read the posts beforehand")
    weld_rows = sections_of(world, READER, LINE)["rollup"]
    check(weld_rows == steps_rollup(12, 5, 5), f"{READER} before: {weld_rows}")

    iso = secrets[0]
    world.api(ADMIN).ok(
        "SetItemClass", item=iso.id, item_class="restricted", reason="demo clause 9"
    )
    ok(f"9. {ADMIN} sets {SECRET_ISO} restricted")

    # compare first: a difference is the finding
    doors.new_browsers(READER, ADMIN)
    commands = command_table(doors, secrets)
    events = world.events()
    leaks = [
        f"LEAK {s.name}: {'; '.join(found)}"
        for s, found in compared(READER, [*surfaces, *commands])
        if found
    ]
    for leak in leaks:
        print(leak, file=sys.stderr, flush=True)
    check(not leaks, f"{len(leaks)} surfaces tell a restricted record from a never-made one")
    check(world.events() == events, "a compared command wrote events")
    ok(f"9. {READER}: {len(surfaces)} reads, {len(commands)} commands: hidden equals never-made")
    # the command line was told apart before the restriction; the HTTP doors are asked again
    told_http = {n for n in told if not n.startswith("tl ")}
    asked = [s for s in surfaces if s.name in told_http]
    still = {s.name for s, found in compared(ADMIN, asked) if found}
    lost = sorted(told_http - still)
    check(not lost, f"{ADMIN} can no longer tell: {lost[:10]}")
    ok(f"9. {ADMIN} still tells all {len(told_http)} HTTP surfaces apart")
    for s in (iso, *welds):
        status, _ = world.api("ipetrov").get(f"{REGISTER}/records/{s.key}")
        check(status == 200, f"ipetrov reads {s.key}: {status}")
        status, _ = lead.get(f"{REGISTER}/records/{s.key}")
        check(status == 404, f"lhartmann reads {s.key}: {status}")
    ok("9. ipetrov reads the isometric and its 4 welds; lhartmann gets 404")

    mine, all_ = counts(doors, READER), counts(doors, ADMIN)
    drop = {"register items": 5, "travelers": 4, "inspections": 4, "item records": 5}
    for name, fall in drop.items():
        check(mine[name] == totals_before[name] - fall, f"{name}: {mine} was {totals_before}")
        check(mine[name] == all_[name] - fall, f"{name}: {READER} {mine}, {ADMIN} {all_}")
    ok(f"9. totals fall by {drop}")
    named = [s.key for s in secrets] + [s.id for s in secrets]
    report_keys = {r["key"] for r in report_of(world, READER)}
    check(report_before - report_keys == {SECRET_ISO, *SECRET_WELDS}, "the report rows")
    check(report_keys == report_before - {SECRET_ISO, *SECRET_WELDS}, "the report gained rows")
    for fmt in ("csv", "jsonl"):
        text = json.dumps(report_of(world, READER, fmt))
        check(not [n for n in named if n in text], f"the {fmt} report names a hidden record")
    export = doors.cli(READER, "techreg", "export", "--project", PROJECT)
    check(export.status == 0 and CONTROL_WELD in export.body, f"export: {export.status}")
    check(not [n for n in named if n in export.body], "the export names a hidden record")
    ok("9. report and export rows: the 5 items are gone and nothing names a hidden record")
    feed = feed_of(doors, READER)
    check(f"#{control}" in feed, f"{READER}'s feed lost the visible post")
    check(not [n for n in named if n in feed], f"LEAK {READER}'s feed names a hidden record")
    full = feed_of(doors, ADMIN)
    check(all(t in full for t in hidden_tags), f"{ADMIN}'s feed lost the posts")
    ok(f"9. the feed of {READER} names no hidden id or key; {ADMIN} still reads the posts")
    check_plans(doors, READER, plans_before)
    create_hidden_key(doors, READER, CONTROL_WELD)
    rollup_everywhere(world, READER, 8, 3, 3)
    rollup_everywhere(world, ADMIN, 12, 5, 5)
    ok(f"9. the roll-up of {LINE} for {READER}: fit-up and weld 3 of 8; for {ADMIN} 5 of 12")
    agent_refused(doors, CONTROL_WELD, surfaces)
    item_key_limit(doors, world)
    asked_of = f"{len(surfaces)} reads and {len(commands)} commands"
    return (
        f"{SECRET_ISO} restricted: {asked_of} answer {READER} "
        "as for never-made ids; report, record-tagged feed lines, import plan and totals leave its "
        "5 items out; the "
        f"roll-up falls by 4 welds; CreateItem says key not available; {ADMIN} and ipetrov still "
        "read them; the agent token is refused on the register routes"
    )


CLAUSES: dict[str, Callable[[World], str]] = {"report": report, "itp": itp, "hidden": hidden}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in CLAUSES:
        print(f"usage: p2_register_demo_b.py {'|'.join(CLAUSES)}", file=sys.stderr)
        return 2
    world = World()
    try:
        line = CLAUSES[argv[0]](world)
    finally:
        world.close()
    print(f"RESULT {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
