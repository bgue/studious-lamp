"""Driver for dev/demos/P2-REGISTER.sh: demo clause 6 and the credit legs of 2, 4 and 9 (ticket
P2-REGISTER-T12b).

Modes, in the order the script runs them, after every other clause: ``scope`` (leg of 2),
``credit`` (6), ``refuse`` (leg of 4), ``restricted`` (leg of 9). The welds of this driver are its
own (``ISO``), so the figures of the other clauses do not move. The shared contract is
``p2_register_world.py``; the helpers that record a step are those of ``p2_register_demo.py``.

Every expected percent is worked out here, exact with ``Fraction``, from the quantities of the
file this driver writes and the credit weights of the route in the pack. None is copied from an
answer of the program.
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_register_demo import (  # noqa: E402
    FIXTURES,
    MAPS,
    PWHT_STEPS,
    STEPS,
    filled_form,
    history,
    pack,
    record_id_of,
    steps_by_key,
    travelers_of,
)
from p2_register_world import (  # noqa: E402
    ADMIN,
    PACK_DIR,
    PACKAGE,
    PROJECT,
    SCOPE,
    World,
    check,
    ok,
)
from p2_rt1_world import TODAY  # noqa: E402

PACK_2 = f"{PACKAGE}@1.1.0"
ROUTE_ID = "cs-butt-weld"
ISO = "CW-7202-01"
IWP_TITLE = "Register credit package"
ITEM_TITLE = "Register credit welds"
#: Weld number: (size in inches, heat treatment). The quantity of a weld is its inch-dia.
WELDS: dict[str, tuple[int, bool]] = {
    "W11": (2, False),
    "W12": (3, False),
    "W13": (4, True),
    "W14": (6, False),
    "W15": (8, False),
    "W16": (10, False),
}
CONFIRMED = ("W11", "W12", "W13", "W14")  # fit-up and weld recorded and confirmed
RECORDED = "W15"  # recorded, never confirmed
#: The successor of a superseded weld is numbered by the program: the first field weld of the iso.
SUPERSEDED, SUCCESSOR, SUCCESSOR_SIZE = "W14", "FW01", 5
SECRET = "W11"  # the member clause 9 restricts: confirmed, so it moves the figure
DONE_STEPS = (("fitup", "weld-fitup-record"), ("weld", "weld-record"))
TAKEN = "scope item takes credit another way"
DOER = "the person who did a step may not confirm it"
READER = "treyes"


def key_of(number: str) -> str:
    return f"{ISO}-{number}"


# --- the figure, worked out here ------------------------------------------------------------------


def weights() -> dict[str, int]:
    """The credit weight of each step of the butt weld route, as the pack 1.1.0 writes it."""
    doc = yaml.safe_load(pack("1.1.0"))
    route = next(r for r in doc["routes"] if r["id"] == ROUTE_ID)
    return {step["key"]: int(step["credit"]["weight"]) for step in route["steps"]}


def steps_included(heat: bool) -> list[str]:
    """A weld of this file has no radiography sample, and heat treatment only when it says so."""
    return PWHT_STEPS if heat else STEPS


def share(number: str) -> Fraction:
    """The part of a weld that fit-up and weld earn: their weights over those of its steps."""
    by_step = weights()
    heat = WELDS[number][1]
    done = sum(by_step[step] for step, _ in DONE_STEPS)
    return Fraction(done, sum(by_step[step] for step in steps_included(heat)))


def figure(confirmed: tuple[str, ...], sizes: dict[str, int]) -> tuple[Fraction, int]:
    """``(sum of inch-dia x confirmed weight, sum of inch-dia)`` over the members ``sizes``."""
    done = sum((sizes[n] * share(n) for n in confirmed if n in sizes), Fraction(0))
    return done, sum(sizes.values())


def percent(found: tuple[Fraction, int]) -> str:
    """One decimal, half-up: the one rounding, at the end."""
    tenths = math.floor(found[0] / found[1] * 1000 + Fraction(1, 2))
    return f"{tenths // 10}.{tenths % 10}"


def file_sizes() -> dict[str, int]:
    return {number: size for number, (size, _) in WELDS.items()}


def sizes_after_supersede() -> dict[str, int]:
    sizes = file_sizes()
    del sizes[SUPERSEDED]
    sizes[SUCCESSOR] = SUCCESSOR_SIZE
    return sizes


def said(found: tuple[Fraction, int]) -> str:
    return f"({found[0]}) of {found[1]} inch-dia = {percent(found)}%"


# --- what the run has made ------------------------------------------------------------------------


def one_titled(world: World, record_type: str, title: str) -> dict[str, Any]:
    return world.one(
        "SELECT id, key FROM cur_core_record WHERE type = :t AND scope = :s AND title = :n "
        "AND NOT voided",
        t=record_type,
        s=SCOPE,
        n=title,
    )


def the_iwp(world: World) -> dict[str, Any]:
    return one_titled(world, "awp.IWP", IWP_TITLE)


def the_scope_item(world: World) -> dict[str, Any]:
    return one_titled(world, "awp.ScopeItem", ITEM_TITLE)


def read(world: World, who: str, path: str) -> Any:
    status, body = world.api(who).get(path)
    check(status == 200, f"{who}: GET {path} answered {status} {str(body)[:200]}")
    return body


def iwp_path(world: World, tail: str = "") -> str:
    return f"/projects/{PROJECT}/awp/iwps/{the_iwp(world)['key']}{tail}"


def check_figure(world: World, want: str, when: str, who: str = "lhartmann") -> None:
    """The package's percent as read now, its one line and the stored figure all say ``want``."""
    body = read(world, who, iwp_path(world, "/progress"))
    lines = [(i["key"], str(i["pct"])) for i in body["items"]]
    check(str(body["pct"]) == want, f"{who} {when}: the package reads {body['pct']}, not {want}")
    line = [(the_scope_item(world)["key"], want)]
    check(lines == line, f"{who} {when}: its lines read {lines}, not {line}")
    stored = world.one(
        "SELECT earned_pct AS p FROM cur_awp_iwp_progress WHERE iwp_id = :i", i=the_iwp(world)["id"]
    )["p"]
    check(str(stored) == want, f"{when}: the stored figure is {stored}, not {want}")


# --- clause 2, the credit leg ---------------------------------------------------------------------


def write_file(world: World, scope_item: str) -> tuple[Path, Path]:
    """The weld file of this driver and its map: the shipped weld map with ``scope_item``."""
    mapping = yaml.safe_load((MAPS / "register-piping-welds.yaml").read_text(encoding="utf-8"))
    mapping["name"] = "piping-welds-scoped"
    mapping["columns"].append({"column": "SCOPE ITEM", "to": "scope_item"})
    head = [c["column"] for c in mapping["columns"]]
    by_target = {
        "parent": lambda n: ISO,
        "local_no": lambda n: n,
        "psets.weld.size_in": lambda n: str(WELDS[n][0]),
        "psets.weld.schedule": lambda n: "40",
        "psets.weld.weld_type": lambda n: "BW",
        "psets.weld.shop_or_field": lambda n: "shop",
        "psets.weld.pwht_required": lambda n: "yes" if WELDS[n][1] else "no",
        "revision": lambda n: "C",
        "scope_item": lambda n: scope_item,
    }
    rows = [",".join(by_target[c["to"]](n) for c in mapping["columns"]) for n in WELDS]
    csv_path, map_path = world.workdir / "welds-scoped.csv", world.workdir / "welds-scoped.yaml"
    csv_path.write_text("\n".join([",".join(head), *rows]) + "\n", encoding="utf-8")
    map_path.write_text(yaml.safe_dump(mapping, sort_keys=False), encoding="utf-8")
    return csv_path, map_path


def members(world: World, scope_item_id: str) -> list[str]:
    rows = world.rows(
        "SELECT r.key AS k FROM cur_links l JOIN cur_core_record r ON r.id = l.from_id "
        "WHERE l.to_id = :i AND l.relation = 'belongs_to' AND l.source = 'rule' "
        "AND l.status = 'active' ORDER BY r.key",
        i=scope_item_id,
    )
    return [str(r["k"]) for r in rows]


def scope(world: World) -> str:
    # the discipline of a package and the commodity of a scope item are codes of standards, which
    # section core lacks
    awp_lists = FIXTURES / "standards" / "co.acme.awp@1.1.0.yaml"
    for standards in (PACK_DIR / "standards.yaml", awp_lists):
        world.tl_ok(ADMIN, "standards", "load", str(standards))
    ok("mokafor loads the standards of P200 and of awp (disciplines, commodities)")
    api = world.api("lhartmann")
    iwp = api.ok(
        "CreateIwp",
        discipline="PIP",
        title=IWP_TITLE,
        planned_start=TODAY.isoformat(),
        foreman="user:cbrooks",
    )
    item = api.ok(
        "CreateScopeItem",
        commodity="piping",
        description=ITEM_TITLE,
        qty=str(sum(file_sizes().values())),
        uom="in",
        est_hours="40.0",
    )
    api.ok("AddIwpScope", iwp=str(iwp["stream_id"]), items=[str(item["stream_id"])])
    found = the_scope_item(world)
    ok(f"the package {the_iwp(world)['key']} holds the weld scope item {found['key']}")
    csv_path, map_path = write_file(world, str(found["key"]))
    args = (
        "techreg", "import", str(csv_path), "--map", str(map_path),
        "--pack", PACK_2, "--project", PROJECT,
    )  # fmt: skip
    plan = world.tl_ok("lhartmann", *args)
    head = plan[0].split()
    size = len(WELDS)
    check(f"new={size}" in head and "invalid=0" in head, f"the plan says {plan[0]}")
    done = world.tl_ok("lhartmann", *args, "--apply")
    said_ = f"created={size}  changed=0  skipped=0  nonconforming=0"
    check(done[-1].endswith(said_), f"the apply says {done[-1]}")
    keys = [key_of(n) for n in WELDS]
    linked = members(world, str(found["id"]))
    check(linked == keys, f"belongs_to the scope item: {linked}, not {keys}")
    ok(f"each of {', '.join(keys)} has its belongs_to link to {found['key']}")
    check_figure(world, percent(figure((), file_sizes())), "after the import")
    return (
        f"a weld file with a scope_item column: new={size}, {size} belongs_to links to "
        f"{found['key']}; its package reads 0.0%"
    )


# --- clause 6 -------------------------------------------------------------------------------------


def traveler(world: World, number: str) -> tuple[str, str]:
    """``(key, record id)`` of the one traveler of a weld of this driver."""
    found = travelers_of(world, key_of(number))
    check(len(found) == 1, f"{key_of(number)} has {len(found)} travelers")
    key = str(found[0]["key"])
    return key, record_id_of(world, key)


def make_travelers(world: World) -> None:
    api = world.api("lhartmann")
    for number, (_, heat) in WELDS.items():
        api.ok(
            "CreateTraveler",
            subject_id=world.item(key_of(number)),
            route_package=PACKAGE,
            route_id=ROUTE_ID,
            route_version=1,
        )
        key, _ = traveler(world, number)
        steps = list(steps_by_key(world, key))
        check(steps == steps_included(heat), f"{key_of(number)} has the steps {steps}")


def record_step(world: World, who: str, number: str, step: str, form: str) -> str:
    """``who`` records the step with cbrooks's form; the id of the fact event."""
    key, record_id = traveler(world, number)
    photo_on = record_id_of(world, steps_by_key(world, key)["visual"]["inspection_key"])
    evidence = filled_form(world, form, record_id, photo_on)
    world.api(who).ok("RecordStep", traveler_id=record_id, step_key=step, evidence=evidence)
    facts = [
        e
        for e in history(world, record_id)
        if e["event_type"] == "Step.Recorded" and e["payload"]["step_key"] == step
    ]
    check(len(facts) == 1, f"{key_of(number)} {step} has {len(facts)} facts")
    check(facts[0]["payload"]["recorded_by"] == f"user:{who}", f"{number}: not recorded by {who}")
    return str(facts[0]["event_id"])


def confirm_args(world: World, number: str, step: str, fact: str) -> dict[str, Any]:
    _, record_id = traveler(world, number)
    return {
        "traveler_id": record_id,
        "step_key": step,
        "attempt": 1,
        "seen_fact_event_ids": [fact],
    }


def confirm_weld(world: World, number: str) -> None:
    for step, form in DONE_STEPS:
        fact = record_step(world, "cbrooks", number, step, form)
        world.api("lhartmann").ok("ConfirmStep", **confirm_args(world, number, step, fact))
    key, _ = traveler(world, number)
    states = {k: v["state"] for k, v in steps_by_key(world, key).items()}
    check((states["fitup"], states["weld"]) == ("confirmed", "confirmed"), f"{number}: {states}")


def record_without_confirming(world: World, want: str) -> None:
    """lhartmann records fit-up and weld of ``RECORDED`` and may not confirm either."""
    before_figure = the_iwp_events(world)
    for step, form in DONE_STEPS:
        fact = record_step(world, "lhartmann", RECORDED, step, form)
        events = world.events()
        args = confirm_args(world, RECORDED, step, fact)
        status, got = world.api("lhartmann").command("ConfirmStep", **args)
        check(status == 403 and got.get("message") == DOER, f"own confirm: {status} {got}")
        check(world.events() == events, "the refused confirmation wrote events")
    check_figure(world, want, f"with {key_of(RECORDED)} recorded")
    check(the_iwp_events(world) == before_figure, "recording a step moved the stored figure")
    ok(
        f"lhartmann records fit-up and weld of {key_of(RECORDED)} and may not confirm them "
        f"(403: {DOER}); the package still reads {want}%"
    )


def the_iwp_events(world: World) -> int:
    return int(
        world.one(
            "SELECT COUNT(*) AS n FROM events WHERE stream_id = :i "
            "AND event_type = 'IWP.ProgressRecorded'",
            i=the_iwp(world)["id"],
        )["n"]
    )


def supersede(world: World) -> None:
    old = key_of(SUPERSEDED)
    world.api("lhartmann").ok(
        "SupersedeItem",
        item=world.item(old),
        reason="cut out and re-made",
        values={"weld": {"size_in": SUCCESSOR_SIZE}},
    )
    found = travelers_of(world, key_of(SUCCESSOR))
    check(found == [], f"the successor has the travelers {found}")
    linked = members(world, str(the_scope_item(world)["id"]))
    check({old, key_of(SUCCESSOR)} <= set(linked), f"the links after the supersede: {linked}")
    ok(f"{old} (confirmed) is superseded by {key_of(SUCCESSOR)}; both hold a belongs_to link")


def credit(world: World) -> str:
    make_travelers(world)
    ok(f"each of the {len(WELDS)} welds has its traveler; {key_of('W13')} has the step pwht")
    sizes = file_sizes()
    done: tuple[str, ...] = ()
    for number in CONFIRMED:
        confirm_weld(world, number)
        done += (number,)
        want = figure(done, sizes)
        check_figure(world, percent(want), f"after {key_of(number)}")
        ok(f"lhartmann confirms fit-up and weld of {key_of(number)}: {said(want)}")
        if len(done) == 2:
            record_without_confirming(world, percent(want))
    all_four = figure(CONFIRMED, sizes)
    supersede(world)
    after = figure(CONFIRMED, sizes_after_supersede())
    check_figure(world, percent(after), "after the supersede")
    ok(f"one of {key_of(SUPERSEDED)} and {key_of(SUCCESSOR)} counts: {said(after)}")
    shares = f"{share('W11')} a weld, {share('W13')} with pwht"
    return (
        f"confirmed weight {shares}, inch-dia {sum(sizes.values())}: after fit-up and weld on "
        f"{len(CONFIRMED)} welds the package reads {said(all_four)}; {key_of(RECORDED)} recorded "
        f"and unconfirmed adds nothing and its recorder cannot confirm; after the supersede of "
        f"{key_of(SUPERSEDED)} (6 in) by {key_of(SUCCESSOR)} ({SUCCESSOR_SIZE} in) "
        f"{said(after)}"
    )


# --- clause 4, the credit leg ---------------------------------------------------------------------


def refuse(world: World) -> str:
    api = world.api("lhartmann")
    item = the_scope_item(world)
    want = percent(figure(CONFIRMED, sizes_after_supersede()))
    iso = world.item(ISO)
    attempts: tuple[tuple[str, str, dict[str, Any]], ...] = (
        (
            "a traveler on the scope item",
            "CreateTraveler",
            {
                "subject_id": str(item["id"]),
                "route_package": PACKAGE,
                "route_id": ROUTE_ID,
                "route_version": 1,
            },
        ),
        (
            "a spool into the scope item",
            "CreateItem",
            {
                "item_type": "piping.spool",
                "pack": PACK_2,
                "parent_id": iso,
                "key": key_of("S01"),
                "local_no": "S01",
                "scope_item": str(item["key"]),
            },
        ),
    )
    for label, command, fields in attempts:
        before = world.events()
        status, got = api.command(command, **fields)
        check(
            status == 409 and got.get("message") == TAKEN,
            f"{label}: {status} {json.dumps(got)[:300]}",
        )
        check(world.events() == before, f"{label}: the refused command wrote events")
        ok(f"{label} is refused ({status}: {TAKEN}), nothing written")
    check_figure(world, want, "after the refusals")
    return f"a traveler on {item['key']} and a spool into it are refused: {TAKEN}; nothing written"


# --- clause 9, the credit leg ---------------------------------------------------------------------


def percent_reads(world: World, who: str) -> dict[str, str]:
    """What ``who`` reads of the package and its figure: API and command line."""
    number = str(the_iwp(world)["key"])
    out = {
        f"GET {tail or 'iwp'}": json.dumps(read(world, who, iwp_path(world, tail)), sort_keys=True)
        for tail in ("", "/scope", "/progress")
    }
    for verb in ("show", "scope", "progress"):
        lines = world.tl_ok(who, "awp", "iwp", verb, number, "--project", PROJECT)
        out[f"tl awp iwp {verb}"] = "\n".join(lines)
    return out


def other_reads(world: World, who: str) -> dict[str, str]:
    """The other doors of the package: its record and its scope item's (the members' links end
    there), history, links, thread, pages and work pack.
    Scanned for the restricted member only; nothing is asserted on who or when in the history."""
    iwp = the_iwp(world)
    records = {"record": iwp["id"], "scope item": the_scope_item(world)["id"]}
    out = {
        f"GET {name}{tail}": json.dumps(read(world, who, f"/records/{record_id}{tail}"))
        for name, record_id in records.items()
        for tail in ("", "/history", "/links", "/trace", "/activity", "/thread")
    }
    status, feed = world.api(who).get("/feed", scope=SCOPE, record_id=iwp["id"])
    check(status == 200, f"{who}: the feed of the package answered {status}")
    out["GET feed"] = json.dumps(feed)
    status, page = world.web(who).get(f"/web/p/{PROJECT}/records/{iwp['id']}")
    check(status == 200, f"{who}: the web page of the package answered {status}")
    out["web record page"] = page.decode("utf-8", "replace")
    target = world.workdir / f"pack-{who}.html"
    args = ("awp", "iwp", "pack", str(iwp["key"]), "--project", PROJECT, "--out", str(target))
    out["tl awp iwp pack (stdout)"] = "\n".join(world.tl_ok(who, *args))
    out["tl awp iwp pack (file)"] = target.read_text(encoding="utf-8")
    return out


def can_open(world: World, who: str, record_id: str) -> int:
    status, _ = world.api(who).get(f"/records/{record_id}")
    return status


def restricted(world: World) -> str:
    key = key_of(SECRET)
    member = world.item(key)
    trav_key, trav_id = traveler(world, SECRET)
    needles = {
        "key": key,
        "id": member,
        "traveler key": trav_key,
        "traveler id": trav_id,
    }
    found = figure(CONFIRMED, sizes_after_supersede())
    want = percent(found)
    # the figure would differ if the member were left out: this check tells a filtered one apart
    without = sizes_after_supersede()
    del without[SECRET]
    filtered = percent(figure(CONFIRMED, without))
    check(filtered != want, "the restricted member would not move the figure")
    check(can_open(world, READER, member) == 200, f"{READER} cannot open {key} beforehand")
    before = {who: percent_reads(world, who) for who in (READER, ADMIN)}
    for who in (READER, ADMIN):
        check_figure(world, want, "before the restriction", who)
    ok(f"before the restriction {READER} and {ADMIN} both read {want}%")

    world.api(ADMIN).ok(
        "SetItemClass", item=member, item_class="restricted", reason="demo clause 9, credit leg"
    )
    status = can_open(world, READER, member)
    check(status == 404, f"{READER} opens the restricted {key}: {status}")
    check(can_open(world, ADMIN, member) == 200, f"{ADMIN} cannot open {key}")
    ok(f"{ADMIN} sets {key} restricted: {READER} gets 404 for it, {ADMIN} opens it")

    after = {who: percent_reads(world, who) for who in (READER, ADMIN)}
    for who in (READER, ADMIN):
        check_figure(world, want, "with a restricted member", who)
        for door, text in after[who].items():
            check(text == before[who][door], f"{who}: {door} changed with the restriction")
    for door, text in after[READER].items():
        check(text == after[ADMIN][door], f"{door} differs between {READER} and {ADMIN}")
    ok(
        f"with {key} restricted both still read {want}% ({filtered}% without it); "
        f"{len(after[READER])} reads are equal between them and unchanged"
    )
    reads = {**after[READER], **other_reads(world, READER)}
    check(str(the_iwp(world)["key"]) in reads["web record page"], "the web page names no package")
    leaks = [
        f"{door}: the {what} of the restricted member"
        for door, text in reads.items()
        for what, needle in needles.items()
        if needle in text
    ]
    check(not leaks, f"LEAK to {READER}: {leaks}")
    ok(f"no key, title or id of {key} or its traveler is in {len(reads)} package reads of {READER}")
    return (
        f"the package reads {said(found)} for {READER} and {ADMIN}, before and after {key} is "
        f"restricted ({filtered}% without it); {len(reads)} package reads of {READER} hold no key, "
        f"title or id of it; {len(after[READER])} percent reads are unchanged by the restriction"
    )


CLAUSES: dict[str, Callable[[World], str]] = {
    "scope": scope,
    "credit": credit,
    "refuse": refuse,
    "restricted": restricted,
}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in CLAUSES:
        print(f"usage: p2_register_demo_c.py {'|'.join(CLAUSES)}", file=sys.stderr)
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
