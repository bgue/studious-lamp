"""Driver for dev/demos/P2-REGISTER.sh: demo clauses 8, 9 and 10 (ticket P2-REGISTER-T12a).

Modes, in the order the script runs them after clause 5: ``report`` (clause 8), ``itp`` (10),
``hidden`` (9). Clause 9 restricts an isometric, so it runs last. The shared contract is
``p2_register_world.py``; the helpers that record a step are those of ``p2_register_demo.py``.

Clause 9 compares, it does not count: each surface is asked once with a restricted id or key and
once with one that was never made, and status, headers and body must be equal after the never-made
string is written as the restricted one. The same table is asked before the restriction: the reader
must then tell the two apart on every surface except those ``NEVER_TELLS`` names (the list is
checked both ways). After it ``mokafor`` is asked again about one record of each kind and must still
tell them apart. Every command is asked before the restriction too, in a form that is refused
without writing, and after it must answer the not-found text.

The full table is asked about one record of each kind (the isometric, one weld, its traveler and its
inspection); the other three welds, travelers and inspections are asked by record id, by lookup and
in the lists.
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
#: ``surface: kinds of record`` that answer the reader alike for an existing and a never-made value
#: before the restriction, so they prove nothing about that kind. Every other surface must tell the
#: two apart, and each entry here must not.
ALL_KINDS = ("iso", "weld", "traveler", "inspection")
NEVER_TELLS: dict[str, tuple[str, ...]] = {
    "GET /feed?tag": ALL_KINDS,  # a key is a topic or a record tag; neither is listed by tag here
    "GET /links/counts": ("iso", "weld"),  # an item has no links: zeros, as for any id
    "GET /records/{id}/body": ALL_KINDS,  # none has a stored body
    "GET /records/{id}/files": ("iso", "weld", "traveler"),  # no file on them: an empty list
    "GET inspections?subject": ("iso", "weld"),  # no inspection names an item as its subject
    "GET register list?parent_key": ("weld",),  # a weld has nothing under it
    "GET travelers?subject_key": ("iso",),  # an isometric has no route
    "tl techreg list parent_key": ("weld",),
}
#: A version no record has: a visible record refuses it as stale, after the hidden-record check.
NO_VERSION_HELD = 999999
STALE_TEXT = "the record changed since it was read"
#: ``command: (the answer for a hidden record, the answer for the same record while visible)``
COMMAND_TEXTS = {
    "SetItemClass": ("item not found", STALE_TEXT),
    "ReviseRegisterItem": ("item not found", STALE_TEXT),
    "VoidItem": ("no record with that id", STALE_TEXT),
    "SupersedeItem": ("item not found", STALE_TEXT),
    "CreateTravelers": ("item not found", "no item here needs a traveler"),
    "CreateItem under the hidden parent": (
        "parent not found",
        "that item type numbers its own items; give no key",
    ),
}
AGENT_LIMIT = (
    "agents are refused on the register's own routes; the general record routes show them "
    "unrestricted records; `tl report` has no agent door"
)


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
    record: str = ""  # iso, weld, traveler, inspection

    @property
    def door(self) -> str:
        """The name without the record it asks about."""
        return self.name.rsplit(" (", 1)[0]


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


def table(doors: Doors, secrets: list[Secret], codes: list[tuple[str, str, str]]) -> list[Surface]:
    """``codes`` are ``(what the code is on, the code, the kind of record)``. In a path, a query
    value or a command line ``{}`` stands for the id, key or code asked for."""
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
        full = s.kind not in taken  # the first of each kind gets every surface
        taken.add(s.kind)
        item = s.kind in ("iso", "weld")
        by_id = [("GET /records/{id}", api("/records/{}"))]
        by_key = [
            ("GET /records/lookup", api("/records/lookup", scope=SCOPE, key="{}")),
            ("GET /records?q", api("/records", scope=SCOPE, q="{}")),
            ("GET /records/count?q", api("/records/count", scope=SCOPE, q="{}")),
        ]
        if item:
            travelers = f"/projects/{PROJECT}/travelers"
            by_key += [
                ("GET register list?parent_key", api(REGISTER, filter="parent_key:{}")),
                ("GET travelers?subject_key", api(travelers, subject_key="{}")),
                (
                    "GET inspections?subject",
                    api("/quality/inspections", project=PROJECT, subject="{}"),
                ),
            ]
        if full:
            by_id += [
                (
                    f"GET /records/{{id}}{suffix}",
                    api("/records/{}" + suffix, **({"scope": SCOPE} if suffix == "/files" else {})),
                )
                for suffix in BY_ID
                if suffix
            ]
            by_id += [
                ("GET /links/counts", api("/links/counts", record_id="{}")),
                ("GET /feed?record_id", api("/feed", scope=SCOPE, record_id="{}")),
                ("web record page", web(f"/web/p/{PROJECT}/records/{{}}")),
            ]
            by_key += [
                ("GET /links/search", api("/links/search", scope=SCOPE, q="{}")),
                ("GET /feed?tag", api("/feed", scope=SCOPE, tag="{}")),
                ("GET /feed/complete", api("/feed/complete", scope=SCOPE, sigil="#", prefix="{}")),
                ("GET /qr/codes", api("/qr/codes", project=PROJECT, record="{}")),
                ("tl record show", cli("record", "show", "{}")),
                ("tl qr ls", cli("qr", "ls", "{}")),
            ]
        if full and item:
            panel = f"/web/p/{PROJECT}/registers/technical-items/panel/{{}}"
            by_key += [
                ("GET register record", api(f"{REGISTER}/records/{{}}")),
                ("web register panel", web(panel)),
                ("tl techreg show", cli("techreg", "show", "{}")),
                ("tl techreg list parent_key", cli("techreg", "list", "--filter", "parent_key={}")),
            ]
        if full and s.kind == "traveler":
            by_key += [
                ("GET traveler", api(f"/projects/{PROJECT}/travelers/{{}}")),
                ("web traveler page", web(f"/web/p/{PROJECT}/travelers/{{}}")),
                ("tl traveler show", cli("traveler", "show", "{}")),
            ]
        if full and s.kind == "inspection":
            by_key += [
                ("GET inspection", api("/quality/inspections/{}", project=PROJECT)),
                ("tl insp show", cli("insp", "show", "{}")),
            ]
        out += [Surface(f"{n} ({s.key})", ask, s.id, s.never_id, s.kind) for n, ask in by_id]
        out += [Surface(f"{n} ({s.key})", ask, s.key, s.never_key, s.kind) for n, ask in by_key]

    def resolve(who: str, v: str) -> Answer:
        return doors.cli(who, "qr", "resolve", "--project", PROJECT, stdin=v + "\n")

    for on, code, kind in codes:
        nothing = "2" * len(code)
        for door, ask in (
            ("web scan card", web("/web/q/{}")),
            ("GET /qr/resolve", api("/qr/resolve/{}")),
            ("tl qr resolve", resolve),
        ):
            out.append(Surface(f"{door} ({on})", ask, code, nothing, kind))
    return out


def command_table(doors: Doors, secrets: list[Secret]) -> list[Surface]:
    """Commands that name a restricted record, asked only as the reader. Each is refused without
    writing while the record is visible (a version no record has, no traveler due, a key given to a
    type that numbers itself), so
    it can be asked before the restriction as well."""
    out: list[Surface] = []
    post = doors.post
    stale = {"expected_version": NO_VERSION_HELD}
    for s in secrets:
        if s.kind not in ("iso", "weld"):
            continue
        for name, field, extra in (
            ("SetItemClass", "item", {"item_class": "internal", "reason": "compare", **stale}),
            ("ReviseRegisterItem", "item", {"revision": "Z", **stale}),
            ("VoidItem", "item", {"reason": "compare", **stale}),
            ("SupersedeItem", "item", {"key": "PG-7101-SUP", "reason": "compare", **stale}),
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
                key="PG-7101-SUP",  # a weld numbers itself: refused while the parent is visible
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


def said(answer: Answer) -> str:
    """The ``message`` of a refusal."""
    return str(json.loads(answer.body).get("message"))


def commands_before(doors: Doors, commands: list[Surface]) -> None:
    """Visible records: no command answers as for a hidden one, none is refused for want of a
    word, and none writes."""
    events = doors.world.events()
    for s in commands:
        got = s.ask(READER, s.hidden)
        missing, visible = COMMAND_TEXTS[s.door]
        check(
            got.status not in (200, 403, 404) and said(got) == visible != missing,
            f"{s.name} before the restriction: {got.status} {got.body[:200]}",
        )
    check(doors.world.events() == events, "a command asked beforehand wrote events")


def commands_not_found(doors: Doors, commands: list[Surface]) -> None:
    for s in commands:
        got = s.ask(READER, s.hidden)
        missing = COMMAND_TEXTS[s.door][0]
        check(
            got.status == 404 and said(got) == missing,
            f"{s.name}: not the not-found answer: {got.status} {got.body[:200]}",
        )


def check_told(surfaces: list[Surface], told: set[str]) -> int:
    """``NEVER_TELLS`` against what the reader told apart, both ways; the number of surfaces that
    did not."""
    alike = {(s.door, s.record) for s in surfaces if s.name not in told}
    listed = {(door, kind) for door, kinds in NEVER_TELLS.items() for kind in kinds}
    check(not alike - listed, f"alike before the restriction, not listed: {sorted(alike - listed)}")
    check(not listed - alike, f"listed as alike, told apart or not asked: {sorted(listed - alike)}")
    mixed = sorted(s.name for s in surfaces if s.name in told and (s.door, s.record) in listed)
    check(not mixed, f"listed as alike, told apart: {mixed}")
    return sum(1 for s in surfaces if s.name not in told)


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


def plans(doors: Doors, who: str, files: dict[str, tuple[str, str]]) -> dict[str, Answer]:
    """The dry-run plan of each file for ``who``, a few at a time (nothing is written)."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        done = pool.map(lambda name: plan_of(doors, who, name, *files[name]), files)
        return dict(zip(files, done, strict=True))


def check_plans(doors: Doors, reader: str, before: dict[str, Answer], used: str) -> None:
    """``used`` is a key a visible record holds that is no item of the register."""
    files = import_files()
    isos = files["isos"][1]
    check(isos.count(f"\n{SECRET_ISO},") == 1, "the isometric list is not as expected")
    files["isos-used"] = ("isos", isos.replace(f"\n{SECRET_ISO},", f"\n{used},"))
    after = plans(doors, reader, files)
    admin = plans(doors, ADMIN, {n: files[n] for n in ("welds", "welds-without", "isos")})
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
    lines = [x for x in after["isos"].body.splitlines() if x.startswith("!")]
    check(lines == ["! line 3: key not available"], f"the isometric plan of {reader} says {lines}")
    got, want = after["isos"], after["isos-used"]
    swapped = Answer(want.status, want.headers, want.body.replace(used, SECRET_ISO))
    check(got == swapped, f"LEAK isometric plan: {got.body!r} vs {swapped.body!r}")
    check("key not available" not in admin["isos"].body, f"{ADMIN}: {admin['isos'].body}")
    check(plan_counts(before["isos"])["unchanged"] == plan_counts(after["isos"])["unchanged"] + 1,
          "the isometric plan count did not fall by one")  # fmt: skip
    ok(
        f"9. the isometric plan answers {SECRET_ISO}: key not available, and equals the plan with "
        f"{used} (a visible record's key) on its line (design R17)"
    )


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
            # an agent may read other registers (systems, ADR-0090 d11), never this one
            check(got.status == 200, f"agent {url}: {got.status} {got.body}")
            slugs = [r["slug"] for r in json.loads(got.body)]
            check("technical-items" not in slugs, f"agent {url} lists the register: {slugs}")
        elif path.endswith("/export"):  # this register has no API export, for anybody
            check(got.status == 404, f"agent {url}: {got.status} {got.body}")
        else:
            check(got.status == 403, f"agent {url}: {got.status} {got.body[:200]}")
        check("PG-7101" not in got.body, f"agent {url} names an item")
    ok("9. the agent token: the register is not listed; list, record and options 403; no export")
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
    print(f"KNOWN LIMIT: {AGENT_LIMIT}", flush=True)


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
    codes = [(s.key, issue_code(world, s.key), s.kind) for s in (secrets[0], welds[0])]
    codes += [(f"its {k}", issue_code(world, s.key), k) for k, s in of_kind.items()]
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
    alike = check_told(surfaces, told)
    ok(f"9. before the restriction {READER} tells {len(told)} of {len(surfaces)} surfaces apart")
    for door, records in NEVER_TELLS.items():
        print(f"ok 9. (never tells apart: {door}: {', '.join(records)})", flush=True)
    commands = command_table(doors, secrets)
    commands_before(doors, commands)
    ok(f"9. before the restriction all {len(commands)} commands answer other than not found")
    plans_before = plans(doors, READER, import_files())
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
    commands_not_found(doors, commands)
    ok(f"9. all {len(commands)} commands answer the not-found text for the hidden record")
    # one record of each kind; the command line was told apart beforehand, the HTTP doors again
    first = {k: next(s.key for s in secrets if s.kind == k) for k in {s.kind for s in secrets}}
    asked = [
        s
        for s in surfaces
        if s.name in told
        and not s.door.startswith("tl ")
        and (s.name.endswith(f"({first[s.record]})") or s.name.endswith(f"(its {s.record})"))
    ]
    check({s.record for s in asked} == set(first), f"{ADMIN} is not asked about every kind")
    still = {s.name for s, found in compared(ADMIN, asked) if found}
    lost = sorted({s.name for s in asked} - still)
    check(not lost, f"{ADMIN} can no longer tell: {lost[:10]}")
    ok(f"9. {ADMIN} still tells apart all {len(asked)} HTTP surfaces of one record of each kind")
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
    check_plans(doors, READER, plans_before, control)
    create_hidden_key(doors, READER, CONTROL_WELD)
    rollup_everywhere(world, READER, 8, 3, 3)
    rollup_everywhere(world, ADMIN, 12, 5, 5)
    ok(f"9. the roll-up of {LINE} for {READER}: fit-up and weld 3 of 8; for {ADMIN} 5 of 12")
    agent_refused(doors, CONTROL_WELD, surfaces)
    item_key_limit(doors, world)
    return (
        f"{SECRET_ISO} restricted: {len(surfaces)} reads and {len(commands)} commands answer "
        f"{READER} as for never-made ids; {len(told)} of the {len(surfaces)} reads told the record "
        f"apart beforehand ({alike} never do, by name), all {len(commands)} commands answered "
        "otherwise; report, record-tagged feed lines, import plan and totals leave its 5 items "
        "out; the roll-up falls by 4 welds; CreateItem says key not available; "
        f"{ADMIN} and ipetrov still read them; {AGENT_LIMIT}"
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
