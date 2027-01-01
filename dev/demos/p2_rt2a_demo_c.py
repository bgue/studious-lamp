"""Driver for dev/demos/P2-RT2A.sh: demo clause 7 of P2-RT2A (ticket P2-RT2A-T8b).

Mode ``reconfigure``: a traveler on co.acme.routes@1.0.0 version 1 is reconfigured to version 2 of
the 1.1.0 edition, on the web. The edition is published and adopted first (ipetrov drafts, analyses
and submits; mokafor approves, publishes and adopts, with the impact digest when the registry asks
for it). mokafor previews (the step names: Slump test added, Reinforcement changed) and keeps the
delta hash. lhartmann offers Reinforcement to odoyle, which makes that preview stale: the kept hash
is refused with nothing written. lhartmann's POST of a fresh hash is refused. mokafor previews
again and applies: the traveler is on version 2 and has the slump step. lhartmann sets the location
and the traveler page shows it.

Prints ``ok <what>`` lines and a final ``RESULT <line>``; a miss prints ``FAIL`` and exits 1. Every
act goes through the web form as a user would; the ledger is only read (versions, event counts).
The clause makes its own scope item and traveler (by title, as ``p2_rt1_demo.create`` does for its
item), so it does not depend on the clauses before it.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import Web, check, ok  # noqa: E402
from p2_rt1_demo import run_clause  # noqa: E402
from p2_rt1_world import (  # noqa: E402
    ITEM_SQL,
    PACKAGE,
    PACKAGE_NAME,
    PROJECT,
    ROUTE_ID,
    SCOPE,
    TODAY,
    World,
    ensure_iwp,
    steps_of,
)
from p2_rt2a_demo import refused_web  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
EDITION_FILE = REPO / "schema" / "fixtures" / "packages" / "co.acme.routes@1.1.0.yaml"
EDITION = "co.acme.routes"  # the package name the registry pins by
EDITION_VERSION = "1.1.0"
TITLE = "Reconfigure slab"  # the scope item the clause makes
ADMIN = "mokafor"
AUTHOR = "ipetrov"  # drafts, analyses and submits the edition; the approver is never the author
ASSIGNEE = "user:odoyle"
NEW_VERSION = "2"
# the preview names the added step by its key (Added line); the changed step by its name
ADDED = "slump"
CHANGED = "Reinforcement"
STALE = "the traveler changed; preview again"
REASON = "second edition: slump test added, rebar weight lower"
LOCATION = "Grid C4, level 2"
REFUSED_STATUSES = (403, 409, 422)


def publish_edition(world: World) -> None:
    """The 1.1.0 edition through the schema registry and adopted for P200. The registry may refuse
    the adoption until the impact digest is given; the digest is the one the refusal names."""
    pinned = world.rows(
        "SELECT semver AS v FROM cur_schemareg_adoption WHERE project = :p AND package = :n",
        p=PROJECT,
        n=EDITION,
    )
    if pinned and pinned[0]["v"] == EDITION_VERSION:
        ok(f"P200 has adopted {EDITION}@{EDITION_VERSION} already")
        return
    author, admin = world.api(AUTHOR), world.api(ADMIN)
    content = EDITION_FILE.read_text(encoding="utf-8")
    drafted = author.ok("DraftSchemaPackage", scope="company", content=content)
    package = str(drafted["stream_id"])
    author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
    author.ok("SubmitSchemaPackage", scope="company", package_id=package)
    admin.ok("ApproveSchemaPackage", scope="company", package_id=package)
    admin.ok("PublishSchemaPackage", scope="company", package_id=package, auto_adopt=False)
    ok(f"{EDITION}@{EDITION_VERSION} is published")
    pin = {"scope": "company", "project": PROJECT, "package": EDITION, "version": EDITION_VERSION}
    status, got = admin.command("AdoptSchemaPackage", **pin)
    if status == 200:
        ok(f"adopting {EDITION_VERSION} needed no impact digest")
    else:
        said = str(got.get("message")) if isinstance(got, dict) else str(got)
        found = re.search(r"pass its digest \(([0-9a-f]{64})\)", said)
        check(status in (409, 422) and found is not None, f"adopting: {status} {said}")
        assert found is not None
        report = f"/projects/{PROJECT}/schema/impact"
        status, impact = admin.get(report, package=EDITION, version=EDITION_VERSION)
        check(status == 200, f"the impact report answered {status}")
        canon = json.dumps(impact, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()
        check(digest == found[1], "the impact report is not the one the refusal names")
        ok(f"adopting {EDITION_VERSION} without the impact digest is refused")
        admin.ok("AdoptSchemaPackage", **pin, impact_sha256=digest)
    row = world.one(
        "SELECT semver AS v FROM cur_schemareg_adoption WHERE project = :p AND package = :n",
        p=PROJECT,
        n=EDITION,
    )
    check(row["v"] == EDITION_VERSION, f"P200 pins {row['v']}, not {EDITION_VERSION}")
    ok(f"P200 has adopted {EDITION}@{EDITION_VERSION}")


def traveler(world: World) -> tuple[str, str]:
    """The traveler of the scope item TITLE on route version 1 of PACKAGE: id and key."""
    api = world.api("lhartmann")
    items = world.rows(ITEM_SQL, s=SCOPE, t=TITLE)
    if items:
        item_id = str(items[0]["id"])
    else:
        made = api.ok(
            "CreateScopeItem",
            commodity="concrete",
            description=TITLE,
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
    found = world.one(
        "SELECT r.id AS id, r.key AS key, t.route_version AS v FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE t.subject_id = :i",
        i=item_id,
    )
    check(int(found["v"]) == 1, f"the traveler is on version {found['v']}, not 1")
    ok(f"{TITLE}: its IWP link and a traveler {found['key']} on {PACKAGE} version 1")
    return str(found["id"]), str(found["key"])


def hidden(page: str, name: str) -> str:
    """The value of the hidden input ``name`` of a page."""
    tag = re.search(rf'<input[^>]*name="{name}"[^>]*>', page)
    check(tag is not None, f"the page has no hidden field {name}")
    assert tag is not None
    value = re.search(r'value="([^"]*)"', tag.group(0))
    check(value is not None, f"the hidden field {name} has no value")
    assert value is not None
    return html.unescape(value.group(1))


def preview(mo_web: Web, base: str) -> tuple[str, str]:
    """The reconfiguration preview of the traveler as the page renders it: its text and hash."""
    status, page = mo_web.get(f"{base}/reconfiguration")
    shown = page.decode("utf-8", "replace")
    check(status == 200, f"the reconfiguration page answered {status}")
    return shown, hidden(shown, "delta_hash")


def reconfigure(world: World) -> str:
    traveler_id, key = traveler(world)
    base = f"/web/p/{PROJECT}/travelers/{key}"
    publish_edition(world)
    mo, lh = world.web(ADMIN), world.web("lhartmann")

    shown, kept = preview(mo, base)
    check(hidden(shown, "target_version") == NEW_VERSION, "the preview is not version 2")
    check(ADDED in shown and CHANGED in shown, "the preview does not name the slump and rebar")
    ok(f"mokafor's preview: {ADDED} added, {CHANGED} changed; the delta hash is kept")

    lh.get(base)  # the traveler page: the CSRF token of the page
    status, headers, _ = lh.post(
        f"{base}/offer",
        [
            ("csrf", lh.csrf()),
            ("assignee", ASSIGNEE),
            ("window_start", TODAY.isoformat()),
            ("window_end", (TODAY + timedelta(days=1)).isoformat()),
            ("step", "rebar"),
        ],
    )
    check(status == 200 and "hx-redirect" in headers, f"the offer answered {status}")
    ok(f"lhartmann offers {CHANGED} to odoyle: the traveler changed")

    before = world.events()
    got = mo.post(
        f"{base}/reconfiguration",
        [
            ("csrf", mo.csrf()),
            ("target_version", NEW_VERSION),
            ("delta_hash", kept),
            ("reason", REASON),
        ],
    )
    refused_web(world, before, got, STALE, "mokafor applies the kept hash")

    shown, fresh = preview(mo, base)
    check(fresh != kept, "the preview again has the same hash")
    before = world.events()
    status, _, body = lh.post(
        f"{base}/reconfiguration",
        [
            ("csrf", lh.csrf()),
            ("target_version", NEW_VERSION),
            ("delta_hash", fresh),
            ("reason", REASON),
        ],
    )
    check(status in REFUSED_STATUSES, f"lhartmann's reconfiguration answered {status}")
    check(world.events() == before, "lhartmann's refused reconfiguration wrote events")
    ok(f"lhartmann applies a fresh hash: refused ({status}), nothing written")

    shown, fresh = preview(mo, base)
    check(
        CHANGED in shown and "assign" in shown.lower(),
        f"{CHANGED} is not shown kept by assignment",
    )
    ok(f"mokafor previews again: {CHANGED} kept, the assignment is why")
    status, _, body = mo.post(
        f"{base}/reconfiguration",
        [
            ("csrf", mo.csrf()),
            ("target_version", NEW_VERSION),
            ("delta_hash", fresh),
            ("reason", REASON),
        ],
    )
    shown_reply = html.unescape(body.decode("utf-8", "replace"))
    check(status == 200 and "! " not in shown_reply, f"mokafor's reconfiguration answered {status}")
    row = world.one(
        "SELECT route_version AS v FROM cur_route_traveler WHERE id = :i", i=traveler_id
    )
    check(int(row["v"]) == 2, f"the traveler is on version {row['v']}, not 2")
    check("slump" in steps_of(world, key), "the traveler has no slump step")
    ok("mokafor applies version 2: the traveler is on version 2 with the slump step")

    status, _ = lh.get(base)
    check(status == 200, f"the traveler page answered {status}")
    status, _, body = lh.post(f"{base}/location", [("csrf", lh.csrf()), ("location", LOCATION)])
    check(status == 200, f"the location answered {status}")
    status, page = lh.get(base)
    check(LOCATION in html.unescape(page.decode("utf-8", "replace")), "the page does not show it")
    ok(f"lhartmann sets the location {LOCATION}; the traveler page shows it")
    return (
        f"traveler {key} is on version 2 with the slump step; the stale hash and a fresh hash "
        "from lhartmann were refused with nothing written; the location is shown"
    )


CLAUSES: dict[str, Callable[[World], str]] = {"reconfigure": reconfigure}

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode in CLAUSES:
        run_clause(mode, CLAUSES)
    else:
        print("usage: p2_rt2a_demo_c.py reconfigure", file=sys.stderr)
        raise SystemExit(2)
