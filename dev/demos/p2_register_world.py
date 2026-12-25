"""The shared contract of the P2-REGISTER demo drivers (tickets P2-REGISTER-T11 and T12).

``World`` (the ledger in TL_DB, the server at TL_DEMO_URL, the demo people's password and their
``tl`` sessions), ``publish_and_adopt``, ``issue_code`` and the small reads. The ``Api`` and the
browser are those of the P2-RT1 drivers. The driver never imports ``dev.seed``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import check, miss, ok  # noqa: E402
from p2_rt1_world import BASE_ADDRESS, PLATFORM_FILE, Api  # noqa: E402
from p2_rt1_world import World as ServedWorld  # noqa: E402
from tl_adapters.backend import open_backend  # noqa: E402
from tl_adapters.db import as_target  # noqa: E402

__all__ = ["Api", "World", "check", "miss", "ok"]

REPO = Path(__file__).resolve().parents[2]
PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
PACKAGE = "co.acme.techreg.piping"
PACK_DIR = REPO / "dev" / "seed" / "demo_project" / "data"
ADMIN = "mokafor"


class World(ServedWorld):
    """``ServedWorld`` of P2-RT1 with the settings of this demo and the CLI of each person."""

    def __init__(self) -> None:
        self.backend = open_backend(as_target(os.environ["TL_DB"]))
        self.url = os.environ["TL_DEMO_URL"]
        self.password = os.environ["P2_REGISTER_PASSWORD"]
        self.workdir = Path(os.environ["P2_REGISTER_WORKDIR"])
        self._apis: dict[str, Api] = {}

    def tl(self, who: str, *args: str) -> tuple[int, list[str]]:
        """``tl`` with that person's session: the exit code and the lines of stdout and stderr."""
        env = {**os.environ, "TL_SESSION_FILE": str(self.workdir / f"session-{who}.json")}
        done = subprocess.run(
            ["tl", *args], env=env, capture_output=True, text=True, timeout=300, check=False
        )
        lines = (done.stdout + done.stderr).splitlines()
        return done.returncode, [line for line in lines if "UV_NATIVE_TLS" not in line]

    def tl_ok(self, who: str, *args: str) -> list[str]:
        code, lines = self.tl(who, *args)
        if code != 0:
            miss(f"tl {' '.join(args)} exited {code}: {lines[-5:]}")
        return lines

    def item(self, key: str) -> str:
        """The record id of the register item with that key."""
        sql = (
            "SELECT id FROM cur_core_record "
            "WHERE key = :k AND scope = :s AND type = 'techreg.Item' AND NOT voided"
        )
        return str(self.one(sql, k=key, s=SCOPE)["id"])


def publish_and_adopt(world: World, content: str, version: str, *, additive: bool) -> None:
    """The pack through the schema registry: ``lhartmann`` drafts, analyses and submits it (the
    approver is never the author), ``mokafor`` approves, publishes and adopts it for P200. A
    change that is not ``additive`` must be refused until the impact digest is given."""
    author, admin = world.api("lhartmann"), world.api(ADMIN)
    drafted = author.ok("DraftSchemaPackage", scope="company", content=content)
    package = str(drafted["stream_id"])
    author.ok("AnalyseSchemaPackage", scope="company", package_id=package)
    author.ok("SubmitSchemaPackage", scope="company", package_id=package)
    admin.ok("ApproveSchemaPackage", scope="company", package_id=package)
    admin.ok("PublishSchemaPackage", scope="company", package_id=package, auto_adopt=False)
    ok(f"{PACKAGE}@{version} is published")
    pin = {"scope": "company", "project": PROJECT, "package": PACKAGE, "version": version}
    status, got = admin.command("AdoptSchemaPackage", **pin)
    check(additive == (status == 200), f"adopting {version} without the digest: {status}")
    if not additive:
        said = str(got.get("message"))
        found = re.search(r"pass its digest \(([0-9a-f]{64})\)", said)
        check(status == 409 or status == 422, f"adopting {version} answered {status} {said}")
        check(found is not None, f"adopting {version}: {said}")
        assert found is not None
        report = f"/projects/{PROJECT}/schema/impact"
        status, impact = admin.get(report, package=PACKAGE, version=version)
        check(status == 200, f"the impact report answered {status}")
        canon = json.dumps(impact, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()
        check(digest == found[1], "the impact report is not the one the refusal names")
        ok(f"adopting {version} without the impact digest is refused")
        admin.ok("AdoptSchemaPackage", **pin, impact_sha256=digest)
    row = world.one(
        "SELECT semver AS v FROM cur_schemareg_adoption WHERE project = :p AND package = :n",
        p=PROJECT,
        n=PACKAGE,
    )
    check(row["v"] == version, f"P200 pins {row['v']}, not {version}")
    ok(f"P200 has adopted {PACKAGE}@{version}")


def issue_code(world: World, key: str) -> str:
    """A scan code for the item, from the label ``tl qr label`` writes. The base address is a
    scratch copy of the platform settings."""
    shipped = PLATFORM_FILE.read_text(encoding="utf-8")
    check(shipped.count(BASE_ADDRESS) == 1, "the base-address entry is not where the demo expects")
    url = "https://tl.demo.example"
    scratch = world.workdir / "platform-web.yaml"
    scratch.write_text(
        shipped.replace(BASE_ADDRESS, BASE_ADDRESS.replace('default: ""', f'default: "{url}"')),
        "utf-8",
    )
    os.environ["TL_SETTINGS_PLATFORM_FILE"] = str(scratch)
    label = world.workdir / f"label-{key}.html"
    args = ("qr", "label", key, "--project", PROJECT, "-o", str(label), "--force")
    world.tl_ok("lhartmann", *args)
    page = label.read_text(encoding="utf-8")
    found = re.search(r'class="code">([^<]+)<', page)
    if found is None:
        miss(f"no code on the label of {key}")
    return str(found[1]).replace("-", "").replace(" ", "")


def cells(row: dict[str, Any], *names: str) -> tuple[Any, ...]:
    return tuple(row[name] for name in names)
