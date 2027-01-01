"""The shared contract of the P2-RT1 demo drivers (tickets P2-RT1-T5c1 and T5c2).

``World`` (the ledger in TL_DB, the server at TL_DEMO_URL, the demo people's password), ``Api``
(the JSON API as one person), ``Work``, ``refused``, ``ensure_iwp``, ``assignment_key`` and the
small helpers. ``p2_rt1_demo.py`` holds the dispatcher and the clauses. The driver never imports
``dev.seed``: the constants are copied from ``dev/seed/demo_project/route.py``.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target
from tl_core import confidentiality as cf
from tl_core.sitetime import DEFAULT_ZONE
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import Web, check, miss  # noqa: E402

PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
PACKAGE = "co.acme.routes@1.0.0"
PACKAGE_NAME = PACKAGE.partition("@")[0]  # what a command takes
ROUTE_ID = "concrete-pour"
WORK_ITEM = "Driver pour slab"  # the scope item clause 2 makes
OFFERED = ("formwork", "rebar", "embeds")
STEP_NAMES = ("Formwork", "Reinforcement", "Embeds")
TODAY = datetime.now(ZoneInfo(DEFAULT_ZONE)).date()  # the site's day, not the one of UTC
PLATFORM_FILE = Path(__file__).resolve().parents[2] / "schema" / "settings" / "platform.yaml"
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
            "SELECT l.to_id AS id FROM cur_links l JOIN cur_awp_iwp i ON i.id = l.to_id "
            "WHERE l.from_id = :i AND l.relation = 'belongs_to' AND l.status = 'active'"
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
