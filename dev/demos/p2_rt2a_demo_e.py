"""Driver for dev/demos/P2-RT2A.sh: demo clause 9 of P2-RT2A (ticket P2-RT2A-T10c): hidden equals
missing for the work of a crew.

Mode ``hidden``, on a ledger of its own with the 20 weld travelers of the P2-REGISTER drivers.
``mokafor`` forms a crew and offers it one step each of two weld travelers under one isometric,
both accepted and the one to be hidden marked on the way, and a second step of that one, left
Offered. ``mokafor`` then restricts that weld's item (``SetItemClass``), so its traveler and its two
assignments are hidden from ``treyes`` (no controller role), ``lhartmann`` (controller, no
clearance), the crew and the agent ``scout``.

Every surface that takes a key or an id is asked with the hidden one and with one never made, and
the two answers must be equal byte for byte once the never-made string is written as the hidden one.
Before the restriction the same table must tell the two apart, except the surfaces of
``NEVER_TELLS`` (checked both ways). Lists take no key: they must lose exactly the hidden rows. The
comparing code is that of ``p2_register_demo_b.py``.

Prints ``ok <what>`` lines and a final ``RESULT <line>``; a leak is printed as ``LEAK ...`` with its
two answers, every surface is still asked, and the driver exits 1. The ledger is only read.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p2_register_demo_b as register_b  # noqa: E402
from p2_register_demo import record_id_of, travelers_of  # noqa: E402
from p2_register_demo_b import Answer, Doors, Surface, check_told, compared, feed_of  # noqa: E402
from p2_register_world import ADMIN, PROJECT, SCOPE, World, check, ok  # noqa: E402
from p2_rt1_world import TODAY  # noqa: E402
from p2_rt2a_demo_d import agent_session  # noqa: E402

READER, LEAD, FOREMAN, MEMBER, CLEARED = "treyes", "lhartmann", "pnair", "cbrooks", "ipetrov"
MEMBERS = "user:pnair,user:cbrooks,user:odoyle"
AGENT = "scout"
ISO = "PG-7101-02"
WELD, OPEN_WELD, NEVER_WELD = f"{ISO}-W01", f"{ISO}-W02", "PG-7101-09-W01"
NOSTEP = "nope"  # no traveler has such a step: a visible record refuses it without writing
PLACE = "Grid D2"
#: What a key or a list of the traveler and assignment records looks like.
KEYS = re.compile(rf"{PROJECT}-(?:TRV|ASG)-\d{{4}}")
TOTAL = re.compile(r"(?:\"total\": ?|travelers: |assignments: |today: )(\d+)")

#: ``door: kinds of record`` that answer alike for the hidden and the never-made value before the
#: restriction, so they prove nothing; every other door must tell them apart, and each of these must
#: not. The reasons are printed with the list.
WORD = "the access word is asked before the record (the reader is no controller)"
AGENT_WORD = "the commands are closed to agents, before the record"
AGENT_READ = "closed to agents, before the record"
TECHREG = "a register item is closed to agents as the subject of a traveler"
TREYES_WORD = ("ReconfigureTraveler", "ConfirmStep", "VoidTraveler")
TRAVELER_COMMANDS = (
    "ReconfigureTraveler", "SetTravelerLocation", "RecordStep", "ConfirmStep", "VoidTraveler",
    "OfferAssignment",
)  # fmt: skip
ASSIGNMENT_COMMANDS = (
    "AcceptAssignment", "DeclineAssignment", "CounterAssignment", "AnswerCounter", "MarkOnTheWay",
    "MarkOnSite", "MarkMissed", "CancelAssignment", "MarkAssignmentDone", "ConfirmAssignment",
    "OfferAssignment reassigned_from",
)  # fmt: skip
NEVER_TELLS: dict[str, tuple[tuple[str, ...], str]] = {
    **{f"{c} [{READER}]": (("traveler",), WORD) for c in TREYES_WORD},
    f"ConfirmAssignment [{READER}]": (("assignment",), WORD),
    **{f"{c} [{AGENT}]": (("traveler",), AGENT_WORD) for c in TRAVELER_COMMANDS},
    **{f"{c} [{AGENT}]": (("assignment",), AGENT_WORD) for c in ASSIGNMENT_COMMANDS},
    f"GET preview [{AGENT}]": (("traveler",), AGENT_READ),
    f"MCP propose_traveler [{AGENT}]": (("weld",), TECHREG),
}
#: Controls not asked before the restriction: on a visible record they would succeed and destroy
#: the set-up. They are compared afterwards.
AFTER_ONLY = (f"VoidTraveler [{LEAD}]", f"CancelAssignment [{LEAD}]")


@dataclass(frozen=True)
class Secret:
    """One record the clause hides, or the one it is compared with."""

    key: str
    id: str
    never_key: str
    never_id: str


def never_of(key: str, record_id: str) -> Secret:
    """A key and an id of the same length and form, never allocated here."""
    other = re.sub(r"(\d)(\d+)$", r"9\2", key) if key != WELD else NEVER_WELD
    return Secret(key, record_id, other, record_id[:-4] + "ZZZZ")


@dataclass(frozen=True)
class Setup:
    weld: Secret
    traveler: Secret  # hidden, with the weld
    other: Secret  # the readable traveler of the same isometric
    working: Secret  # the hidden assignment on the way
    offered: Secret  # the hidden assignment still Offered
    readable: Secret
    crew: str
    crew_key: str

    @property
    def secrets(self) -> list[Secret]:
        return [self.weld, self.traveler, self.working, self.offered]

    def named(self, text: str) -> list[str]:
        """The hidden keys and ids that ``text`` holds."""
        return [n for s in self.secrets for n in (s.key, s.id) if n in text]


# --- the set-up -----------------------------------------------------------------------------------


def command(world: World, who: str, what: str, /, **fields: Any) -> Any:
    """A command as ``who``; the body is sent whole (a crew command has its own ``name``)."""
    body = json.dumps({"scope": SCOPE, **fields}).encode()
    status, got = world.api(who).raw("POST", f"/commands/{what}", body, "application/json")
    check(status == 200, f"{who}: {what} answered {status} {got}")
    return got


def set_up(world: World) -> Setup:
    welds: dict[str, Secret] = {}
    travelers: dict[str, Secret] = {}
    for weld in (WELD, OPEN_WELD):
        rows = travelers_of(world, weld)
        check(len(rows) == 1, f"{weld} has {len(rows)} travelers")
        key = str(rows[0]["key"])
        travelers[weld] = never_of(key, record_id_of(world, key))
        welds[weld] = never_of(weld, world.item(weld))
        # a revision that changes a step, so the traveler is due for reconfiguration
        command(
            world, LEAD, "ReviseRegisterItem", item=welds[weld].id, revision="E",
            values={"weld": {"pwht_required": True}},
        )  # fmt: skip
    ok(f"{LEAD} revises {WELD} and {OPEN_WELD}: heat treatment, so both travelers are due")
    made = command(world, ADMIN, "FormCrew", name="Weld A", members=MEMBERS, foreman="user:pnair")
    crew = str(made["stream_id"])
    ok(f"{ADMIN} forms crew {made['key']}: pnair (foreman), cbrooks, odoyle")

    def offer(traveler: Secret, step: str) -> Secret:
        got = command(
            world, ADMIN, "OfferAssignment", assignee_kind="crew", assignee_id=crew,
            window_start=TODAY.isoformat(),
            window_end=(TODAY + timedelta(days=1)).isoformat(),
            lines=[{"kind": "step", "traveler_id": traveler.id, "step_key": step}],
        )  # fmt: skip
        return never_of(str(got["key"]), str(got["stream_id"]))

    working = offer(travelers[WELD], "fitup")
    readable = offer(travelers[OPEN_WELD], "fitup")
    for one in (working, readable):
        command(world, FOREMAN, "AcceptAssignment", assignment_id=one.id)
    command(world, FOREMAN, "MarkOnTheWay", assignment_id=working.id)
    offered = offer(travelers[WELD], "weld")
    ok(
        f"offered to the crew: {working.key} (fit-up of {WELD}, on the way), {readable.key} "
        f"(fit-up of {OPEN_WELD}, accepted), {offered.key} (weld of {WELD}, stays Offered)"
    )
    return Setup(
        welds[WELD], travelers[WELD], travelers[OPEN_WELD], working, offered, readable, crew,
        str(made["key"]),
    )  # fmt: skip


# --- the MCP doors of the agent -------------------------------------------------------------------


class Mcp:
    """The agent's tool calls of one pass, made in one session and then looked up."""

    def __init__(self) -> None:
        self.said: dict[str, Answer] = {}

    @staticmethod
    def name(tool: str, arguments: dict[str, Any]) -> str:
        return f"{tool} {json.dumps(arguments, sort_keys=True)}"

    def run(self, calls: list[tuple[str, dict[str, Any]]]) -> None:
        _, done = agent_session(calls)
        self.said = {
            self.name(tool, arguments): Answer(
                int(failed), {}, f"{json.dumps(got, sort_keys=True)}\n{said}"
            )
            for (tool, arguments), (failed, got, said) in zip(calls, done, strict=True)
        }


@dataclass(frozen=True)
class McpAsk:
    mcp: Mcp
    tool: str
    arguments: Callable[[str], dict[str, Any]]

    def __call__(self, who: str, v: str) -> Answer:
        return self.mcp.said[Mcp.name(self.tool, self.arguments(v))]


# --- the table ------------------------------------------------------------------------------------


def command_body(name: str, s: Secret, at: Setup) -> tuple[str, Callable[[str], dict[str, Any]]]:
    """The command and its fields for the traveler or assignment id ``v``. Each is refused without
    writing while the record is visible to who asks, but those ``AFTER_ONLY`` and the location."""
    day = TODAY.isoformat()
    on_step: dict[str, Any] = {"step_key": NOSTEP}
    words = {"reason": "compare"}
    fields: dict[str, dict[str, Any]] = {
        "ReconfigureTraveler": {"target_version": 1, "delta_hash": "0" * 64, **words},
        "SetTravelerLocation": {"location_ref": PLACE},
        "RecordStep": on_step,
        "ConfirmStep": {**on_step, "attempt": 1, "seen_fact_event_ids": ["x"]},
        "VoidTraveler": words,
        "AcceptAssignment": {},
        "DeclineAssignment": words,
        "CounterAssignment": {"window_start": day, "window_end": day, **words},
        "AnswerCounter": {"accept": True},
        "MarkOnTheWay": {},
        "MarkOnSite": {},
        "MarkMissed": words,
        "CancelAssignment": words,
        "MarkAssignmentDone": {},
        "ConfirmAssignment": {},
    }
    offer = {"assignee_id": "user:treyes", "window_start": day, "window_end": day}

    def step_of(traveler: str) -> list[dict[str, str]]:
        return [{"kind": "step", "traveler_id": traveler, "step_key": NOSTEP}]

    if name == "OfferAssignment":
        return name, lambda v: {**offer, "lines": step_of(v)}
    if name == "OfferAssignment reassigned_from":
        return "OfferAssignment", lambda v: {
            **offer,
            "lines": step_of(at.other.id),
            "reassigned_from": v,
        }
    field = "traveler_id" if name in TRAVELER_COMMANDS else "assignment_id"
    return name, lambda v: {field: v, **fields[name]}


def table(doors: Doors, at: Setup, mcp: Mcp) -> list[Surface]:
    """Every surface that takes a key or an id, as who asks it (``[who]``)."""
    out: list[Surface] = []
    base, web_base = f"/projects/{PROJECT}", f"/web/p/{PROJECT}"

    def add(door: str, who: str, label: str, ask: Any, s: Secret, kind: str, key: bool) -> None:
        hidden, never = (s.key, s.never_key) if key else (s.id, s.never_id)
        out.append(Surface(f"{door} [{who}] ({label})", ask, hidden, never, kind))

    def api(path: str, who: str, **query: str) -> Callable[[str, str], Answer]:
        def ask(_: str, v: str) -> Answer:
            return doors.get(who, path.format(v), **{k: x.format(v) for k, x in query.items()})

        return ask

    def web(path: str, who: str) -> Callable[[str, str], Answer]:
        return lambda _, v: doors.page(who, path.format(v))

    def cli(who: str, *args: str, stdin: str | None = None) -> Callable[[str, str], Answer]:
        return lambda _, v: doors.cli(
            who, *(a.format(v) for a in args), "--project", PROJECT, stdin=stdin
        )

    t = at.traveler
    for door, ask in (
        ("GET traveler", api(base + "/travelers/{}", READER)),
        ("GET preview", api(base + "/travelers/{}/reconfiguration", READER)),
        ("web traveler page", web(web_base + "/travelers/{}", READER)),
        ("web preview page", web(web_base + "/travelers/{}/reconfiguration", READER)),
        ("web offer page", web(web_base + "/travelers/{}/offer", READER)),
        ("web step confirm page", web(web_base + "/travelers/{}/steps/fitup/confirm", READER)),
        ("tl traveler show", cli(READER, "traveler", "show", "{}")),
        ("tl traveler preview", cli(READER, "traveler", "preview", "{}")),
    ):
        add(door, READER, "traveler", ask, t, "traveler", True)
    for door, ask in (
        ("web step confirm page", web(web_base + "/travelers/{}/steps/fitup/confirm", LEAD)),
        ("tl traveler void, not confirmed", cli(LEAD, "traveler", "void", "{}", "--reason", "x",
                                               stdin="n\n")),
    ):  # fmt: skip
        add(door, LEAD, "traveler", ask, t, "traveler", True)
    add("GET traveler", AGENT, "traveler", api(base + "/travelers/{}", AGENT), t, "traveler", True)
    add(
        "GET preview", AGENT, "traveler",
        api(base + "/travelers/{}/reconfiguration", AGENT), t, "traveler", True,
    )  # fmt: skip
    offer_from = web_base + "/travelers/" + at.other.key + "/offer?from={}"
    for label, a in (("on the way", at.working), ("offered", at.offered)):
        for door, who, ask in (
            ("GET assignment", READER, api(base + "/assignments/{}", READER)),
            ("web assignment page", READER, web(web_base + "/assignments/{}", READER)),
            ("web offer page ?from", READER, web(offer_from, READER)),
            ("web confirm page", READER, web(web_base + "/assignments/{}/confirm", READER)),
            ("web confirm page", LEAD, web(web_base + "/assignments/{}/confirm", LEAD)),
            ("tl assign show-assignment", READER, cli(READER, "assign", "show-assignment", "{}")),
            ("GET assignment", AGENT, api(base + "/assignments/{}", AGENT)),
        ):
            add(door, who, label, ask, a, "assignment", True)
        asks = McpAsk(mcp, "get_assignment", lambda v: {"project": PROJECT, "key": v})
        add("MCP get_assignment", AGENT, label, asks, a, "assignment", True)

    w = at.weld
    for door, who, ask in (
        ("GET travelers?subject_key", READER, api(base + "/travelers", READER, subject_key="{}")),
        ("GET travelers?subject_key", AGENT, api(base + "/travelers", AGENT, subject_key="{}")),
        ("web travelers?subject", READER, web(web_base + "/travelers?subject={}", READER)),
        ("tl traveler ls --subject", READER, cli(READER, "traveler", "ls", "--subject", "{}")),
    ):
        add(door, who, "weld", ask, w, "weld", True)

    start, before = TODAY.isoformat(), (TODAY - timedelta(days=1)).isoformat()

    def line(v: str) -> dict[str, str]:
        return {"kind": "step", "traveler_key": v, "step_key": "fitup"}

    tools: tuple[tuple[str, Secret, str, Callable[[str], dict[str, Any]]], ...] = (
        ("get_traveler", t, "traveler", lambda v: {"key": v}),
        ("list_travelers", w, "weld", lambda v: {"subject_key": v}),
        ("propose_traveler", w, "weld", lambda v: {
            "subject_key": v, "route_package": "co.acme.techreg.piping@1.1.0",
            "route_id": "cs-butt-weld", "route_version": 1,
        }),
        ("propose_step_record", t, "traveler",
         lambda v: {"traveler_key": v, "step_key": NOSTEP}),
        ("propose_traveler_location", t, "traveler",
         lambda v: {"traveler_key": v, "location_ref": PLACE}),
        # a window that ends before it starts: a visible traveler refuses it and nothing is filed
        ("propose_assignment_offer", t, "traveler", lambda v: {
            "assignee": at.crew_key, "window_start": start, "window_end": before,
            "lines": [line(v)],
        }),
    )  # fmt: skip
    for tool, s, kind, args in tools:
        asks = McpAsk(mcp, tool, lambda v, a=args: {"project": PROJECT, **a(v)})
        add(f"MCP {tool}", AGENT, kind, asks, s, kind, True)

    def post(who: str, name: str, body: Callable[[str], dict[str, Any]]) -> Any:
        if who == AGENT:
            return lambda _, v: doors.http(
                doors.tokens[AGENT], "POST", f"/commands/{name}", body={"scope": SCOPE, **body(v)}
            )
        return lambda _, v: doors.post(who, name, **body(v))

    def commands(who: str, names: tuple[str, ...], a: Secret, label: str) -> None:
        for name in names:
            s = t if name in TRAVELER_COMMANDS else a
            kind = "traveler" if name in TRAVELER_COMMANDS else "assignment"
            run, body = command_body(name, s, at)
            add(name, who, label, post(who, run, body), s, kind, False)

    commands(READER, TRAVELER_COMMANDS + ASSIGNMENT_COMMANDS, at.working, "on the way")
    commands(
        LEAD,
        ("ReconfigureTraveler", "RecordStep", "ConfirmStep", "VoidTraveler", "OfferAssignment",
         "OfferAssignment reassigned_from", "AnswerCounter", "MarkMissed", "CancelAssignment",
         "ConfirmAssignment"),
        at.working, "on the way",
    )  # fmt: skip
    # the foreman of the crew: each of these is refused in the state of the assignment named
    commands(
        FOREMAN,
        ("AcceptAssignment", "DeclineAssignment", "CounterAssignment", "MarkOnTheWay",
         "MarkAssignmentDone"),
        at.working, "on the way",
    )  # fmt: skip
    commands(
        FOREMAN, ("MarkOnTheWay", "MarkOnSite", "MarkAssignmentDone"), at.offered, "offered"
    )  # fmt: skip
    commands(AGENT, TRAVELER_COMMANDS + ASSIGNMENT_COMMANDS, at.working, "on the way")
    return out


def mcp_calls(surfaces: list[Surface]) -> list[tuple[str, dict[str, Any]]]:
    return [
        (s.ask.tool, s.ask.arguments(v))
        for s in surfaces
        if isinstance(s.ask, McpAsk)
        for v in (s.hidden, s.never)
    ]


# --- the lists ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Listing:
    name: str
    ask: Callable[[], Answer]
    rows: str  # the key prefix of its rows: TRV, ASG, or "" for a list of crews


def listings(doors: Doors, at: Setup, mcp: Mcp) -> list[Listing]:
    base, web_base = f"/projects/{PROJECT}", f"/web/p/{PROJECT}"
    day = TODAY.isoformat()

    def api(who: str, path: str, **query: str) -> Callable[[], Answer]:
        return lambda: doors.get(who, base + path, **query)

    def web(who: str, path: str) -> Callable[[], Answer]:
        return lambda: doors.page(who, web_base + path)

    def cli(who: str, *args: str) -> Callable[[], Answer]:
        return lambda: doors.cli(who, *args, "--project", PROJECT)

    out: list[Listing] = []
    for who in (READER, AGENT):
        out += [
            Listing(f"GET travelers [{who}]", api(who, "/travelers", limit="500"), "TRV"),
            Listing(f"GET assignments [{who}]", api(who, "/assignments", limit="500"), "ASG"),
            Listing(f"GET assignments?assignee [{who}]",
                    api(who, "/assignments", assignee=at.crew), "ASG"),
            Listing(f"GET assignments?on [{who}]", api(who, "/assignments", on=day), "ASG"),
        ]  # fmt: skip
    out += [
        Listing(f"GET reconfiguration-due [{READER}]",
                api(READER, "/reconfiguration-due", limit="100"), "TRV"),
        Listing(f"web travelers [{READER}]", web(READER, "/travelers"), "TRV"),
        Listing(f"web reconfiguration-due [{READER}]",
                web(READER, "/reconfiguration-due"), "TRV"),
        Listing(f"tl traveler ls [{READER}]",
                cli(READER, "traveler", "ls", "--limit", "500"), "TRV"),
        Listing(f"tl traveler due [{READER}]",
                cli(READER, "traveler", "due", "--limit", "100"), "TRV"),
        Listing(f"tl assign ls [{READER}]", cli(READER, "assign", "ls"), "ASG"),
        Listing(f"tl assign ls --assignee [{READER}]",
                cli(READER, "assign", "ls", "--assignee", at.crew), "ASG"),
        Listing(f"tl assign ls --on [{READER}]", cli(READER, "assign", "ls", "--on", day), "ASG"),
        Listing(f"GET my-work [{MEMBER}]", api(MEMBER, "/my-work", today=day), "ASG"),
        Listing(f"web my-work [{MEMBER}]", web(MEMBER, "/my-work"), "ASG"),
        Listing(f"tl assign today [{MEMBER}]", cli(MEMBER, "assign", "today"), "ASG"),
    ]  # fmt: skip
    for tool, rows in (("list_travelers", "TRV"), ("list_assignments", "ASG")):
        call = McpAsk(mcp, tool, lambda v: {"project": PROJECT, "limit": 500})
        out.append(Listing(f"MCP {tool} [{AGENT}]", lambda c=call: c("", ""), rows))
    crews = McpAsk(mcp, "list_register", lambda v: {"project": PROJECT, "register": "crews"})
    out += [*crew_listings(doors, at), Listing(f"MCP crews [{AGENT}]", lambda: crews("", ""), "")]
    return out


def crew_listings(doors: Doors, at: Setup) -> list[Listing]:
    """The crew's register row and page: a crew names no assignment."""
    base, web_base = f"/projects/{PROJECT}", f"/web/p/{PROJECT}"
    key = at.crew_key
    return [
        Listing(f"GET crews [{READER}]",
                lambda: doors.get(READER, f"{base}/registers/crews"), ""),
        Listing(f"GET crew record [{READER}]",
                lambda: doors.get(READER, f"{base}/registers/crews/records/{key}"), ""),
        Listing(f"web crew register [{READER}]",
                lambda: doors.page(READER, f"{web_base}/registers/crews"), ""),
        Listing(f"web crew panel [{READER}]",
                lambda: doors.page(READER, f"{web_base}/registers/crews/panel/{key}"), ""),
        Listing(f"tl assign list [{READER}]",
                lambda: doors.cli(READER, "assign", "list", "--project", PROJECT), ""),
        Listing(f"tl assign show crew [{READER}]",
                lambda: doors.cli(READER, "assign", "show", key, "--project", PROJECT), ""),
    ]  # fmt: skip


def listed(all_lists: list[Listing]) -> dict[str, Answer]:
    found = {one.name: one.ask() for one in all_lists}
    for name, got in found.items():
        check(got.status in (0, 200), f"{name} answered {got.status} {got.body[:300]}")
    return found


def total_in(text: str) -> int | None:
    found = TOTAL.search(text)
    return None if found is None else int(found[1])


def check_lists(
    at: Setup, all_lists: list[Listing], before: dict[str, Answer], after: dict[str, Answer]
) -> list[str]:
    """What is wrong with the lists after the restriction: each loses exactly the hidden rows."""
    keys = {at.traveler.key, at.working.key, at.offered.key}
    faults: list[str] = []
    for one in all_lists:
        was, now = before[one.name].body, after[one.name].body
        had, has = set(KEYS.findall(was)), set(KEYS.findall(now))
        if one.rows:
            gone = {k for k in had & keys if f"-{one.rows}-" in k}
            check(bool(gone), f"{one.name} never showed a hidden row: nothing is compared")
        if has != had - keys or at.named(now) or WELD in now:
            faults.append(f"{one.name}: {sorted(had)} became {sorted(has)}, names {at.named(now)}")
        if not one.rows:
            if before[one.name] != after[one.name]:
                faults.append(f"{one.name} changed: {was[:300]!r} vs {now[:300]!r}")
            continue
        total, left = total_in(was), total_in(now)
        fall = len({k for k in had & keys if f"-{one.rows}-" in k})
        if total is not None and left != total - fall:
            faults.append(f"{one.name}: total {total} became {left}, not {total - fall}")
    return faults


def readable_doors(doors: Doors, at: Setup, mcp: Mcp) -> list[Listing]:
    """The readable traveler and its assignment, at the doors that must not change."""
    base, web_base = f"/projects/{PROJECT}", f"/web/p/{PROJECT}"
    t, a = at.other.key, at.readable.key
    out: list[Listing] = []
    for path in (f"/travelers/{t}", f"/assignments/{a}"):
        for who in (READER, AGENT):
            out.append(Listing(f"GET {path} [{who}]",
                               lambda p=path, w=who: doors.get(w, base + p), ""))  # fmt: skip
        out.append(Listing(f"web {path}", lambda p=path: doors.page(READER, web_base + p), ""))
    out += [
        Listing("tl traveler show",
                lambda: doors.cli(READER, "traveler", "show", t, "--project", PROJECT), ""),
        Listing("tl assign show-assignment",
                lambda: doors.cli(READER, "assign", "show-assignment", a, "--project", PROJECT),
                ""),
    ]  # fmt: skip
    for tool, key in (("get_traveler", t), ("get_assignment", a)):
        call = McpAsk(mcp, tool, lambda v: {"project": PROJECT, "key": v})
        out.append(Listing(f"MCP {tool}", lambda c=call, k=key: c("", k), ""))
    return out


def extra_calls(at: Setup) -> list[tuple[str, dict[str, Any]]]:
    """The MCP calls of the lists and of the readable records."""
    return [
        ("list_travelers", {"project": PROJECT, "limit": 500}),
        ("list_assignments", {"project": PROJECT, "limit": 500}),
        ("list_register", {"project": PROJECT, "register": "crews"}),
        ("get_traveler", {"project": PROJECT, "key": at.other.key}),
        ("get_assignment", {"project": PROJECT, "key": at.readable.key}),
    ]


# --- the clause -----------------------------------------------------------------------------------


def leak_lines(surfaces: list[Surface]) -> list[str]:
    return [
        f"LEAK {s.name}: {'; '.join(found)}" for s, found in compared(READER, surfaces) if found
    ]


def control(world: World, surfaces: list[Surface]) -> None:
    """Before the restriction: each door tells the two apart, but those of ``NEVER_TELLS``."""
    asked = [s for s in surfaces if s.door not in AFTER_ONLY]
    writers = [s for s in asked if s.door == f"SetTravelerLocation [{READER}]"]
    agent_proposals = [s for s in asked if s.door.startswith("MCP ")]  # already filed by the run
    quiet = [s for s in asked if s not in writers and s not in agent_proposals]
    events = world.events()
    found = compared(READER, quiet)
    check(world.events() == events, "a control that must be refused wrote events")
    found += compared(READER, writers) + compared(READER, agent_proposals)
    told = {s.name for s, differs in found if differs}
    register_b.NEVER_TELLS = {door: kinds for door, (kinds, _) in NEVER_TELLS.items()}
    alike = check_told(asked, told)
    ok(
        f"9. before the restriction {len(told)} of {len(asked)} surfaces tell the hidden record "
        f"from one never made ({alike} never do)"
    )
    for door, (kinds, why) in NEVER_TELLS.items():
        ok(f"9. (never tells apart: {door}: {', '.join(kinds)}: {why})")
    for door in AFTER_ONLY:
        ok(f"9. (no control: {door}: it would succeed and destroy the set-up; compared after)")


def cleared_and_disband(world: World, doors: Doors, at: Setup) -> list[str]:
    faults: list[str] = []
    for who in (CLEARED, ADMIN):
        for path in (
            f"travelers/{at.traveler.key}",
            f"assignments/{at.working.key}",
            f"assignments/{at.offered.key}",
        ):
            status, _ = world.api(who).get(f"/projects/{PROJECT}/{path}")
            check(status == 200, f"{who} reads {path}: {status}")
    ok(f"9. {CLEARED} and {ADMIN} still read the hidden traveler and its two assignments")
    reply = doors.post(ADMIN, "DisbandCrew", crew=at.crew)
    check(reply.status == 200, f"{ADMIN}: DisbandCrew {reply.status} {reply.body}")
    if at.named(reply.body):
        faults.append(f"LEAK the answer to DisbandCrew names {at.named(reply.body)}: {reply.body}")
    for one in crew_listings(doors, at):
        got = one.ask()
        check(got.status in (0, 200), f"{one.name} after the disband: {got.status}")
        if at.named(got.body) or KEYS.search(got.body):
            faults.append(f"LEAK {one.name} after the disband: {got.body[:400]}")
    for who in (READER, MEMBER):
        feed = feed_of(doors, who)
        check(at.other.key in feed, f"{who}'s feed lost the readable post")
        if at.named(feed) or WELD in feed:
            at_ = feed.find((at.named(feed) or [WELD])[0])
            faults.append(f"LEAK {who}'s feed: ...{feed[max(at_ - 200, 0) : at_ + 200]}...")
    full = feed_of(doors, ADMIN)
    check(at.traveler.key in full and at.working.key in full, f"{ADMIN}'s feed lost the posts")
    states = {}
    for a in (at.working, at.readable, at.offered):
        status, got = world.api(CLEARED).get(f"/projects/{PROJECT}/assignments/{a.key}")
        check(status == 200, f"{CLEARED} reads {a.key}: {status}")
        states[a.key] = got["row"]["state"]
    mine = doors.get(MEMBER, f"/projects/{PROJECT}/my-work", today=TODAY.isoformat())
    ok(
        f"9. {ADMIN} disbands the crew; the answer, the crew doors and the feeds of {READER} and "
        f"{MEMBER} name no hidden record"
    )
    ok(
        f"9. after the disband the open work stays: {states}; {MEMBER}'s my-work names "
        f"{sorted(set(KEYS.findall(mine.body))) or 'nothing'}"
    )
    return faults


def hidden(world: World) -> str:
    doors = Doors(world)
    token = os.environ["P2_RT2A_AGENT_TOKEN"]
    check(token.startswith("tla_"), "no agent token was issued")
    doors.tokens[AGENT] = token
    at = set_up(world)
    for who in (READER, LEAD, FOREMAN, MEMBER, CLEARED, ADMIN):
        world.api(who)
    lead = world.api(LEAD)
    for one in (at.traveler, at.working, at.other):
        lead.ok("PostToFeed", body=f"#{one.key} to be checked")
    doors.new_browsers(READER, LEAD, MEMBER)

    mcp = Mcp()
    surfaces = table(doors, at, mcp)
    all_lists = listings(doors, at, mcp)
    readable = readable_doors(doors, at, mcp)
    mcp.run([*extra_calls(at), *mcp_calls(surfaces)])
    control(world, surfaces)
    lists_before = listed(all_lists)
    readable_before = listed(readable)
    check(at.named(feed_of(doors, READER)) != [], f"{READER}'s feed never named a hidden record")

    command(
        world, ADMIN, "SetItemClass", item=at.weld.id, item_class="restricted",
        reason="demo clause 9",
    )  # fmt: skip
    ok(f"9. {ADMIN} sets {WELD} restricted")

    events = world.events()  # the same browser sessions: a new one has another CSRF token
    mcp.run([*extra_calls(at), *mcp_calls(surfaces)])
    leaks = leak_lines(surfaces)
    leaks += check_lists(at, all_lists, lists_before, listed(all_lists))
    now = listed(readable)
    leaks += [
        f"the readable record changed at {name}: {was.body[:300]!r} vs {now[name].body[:300]!r}"
        for name, was in readable_before.items()
        if was != now[name]
    ]
    check(world.events() == events, "a compared command or read wrote events")
    for leak in leaks:
        print(leak, file=sys.stderr, flush=True)
    if not leaks:
        ok(f"9. {len(surfaces)} surfaces answer for the hidden record as for one never made")
        ok(f"9. {len(all_lists)} lists lose exactly the hidden rows; the crew doors are unchanged")
        ok(f"9. {len(readable)} answers about {at.other.key} and {at.readable.key} are unchanged")
    after = cleared_and_disband(world, doors, at)
    for leak in after:
        print(leak, file=sys.stderr, flush=True)
    leaks += after
    check(not leaks, f"{len(leaks)} surfaces tell a hidden record from a missing one")
    return (
        f"{WELD} restricted: {len(surfaces)} surfaces answer for its traveler and two assignments "
        f"as for never-made ones for {READER}, {LEAD}, the foreman and the agent, {len(all_lists)} "
        f"lists lose exactly the hidden rows, no compared command wrote, the readable work answers "
        f"as before, {CLEARED} and {ADMIN} still read; the disband says nothing of it to a reader"
    )


def main(argv: list[str]) -> int:
    if argv != ["hidden"]:
        print("usage: p2_rt2a_demo_e.py hidden", file=sys.stderr)
        return 2
    world = World()
    try:
        line = hidden(world)
    finally:
        world.close()
    print(f"RESULT {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
