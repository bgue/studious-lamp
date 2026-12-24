"""techreg section of P200 (P2-REGISTER T04): the technical register, built through the real
commands.

``ipetrov`` drafts, analyses and submits the piping pack (``data/``), the administrator ``mokafor``
approves, publishes and adopts it for P200, and grants ``lhartmann`` the ``techreg`` superuser role
(``techreg.import``, ``techreg.item.classify``). ``lhartmann`` makes the section's own ``PIP`` IWP
in an existing piping CWP (the first Released one by key, else the first by key; none: a CWP of
the section's own, in the first work area by code), one ``piping``
scope item for the welds of each line (unit ``in`` of the company list, the diameter side of
inch-dia; one hour for each 20 inches, so the IWP stays inside ``awp.iwp.size_hours``) and adds
them to that IWP, which stays Draft. The items come in through ``ApplyRegisterImport``, one
unit of work for each type: 10 lines, 100 isos, 2,000 welds, every tenth weld with heat treatment.
``mokafor`` then restricts one iso, and with it its welds. Draws: the weld sizes only. Every event
falls on its day through ``world.on(day)``, before TODAY.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from tl_adapters.db import open_uow
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.confidentiality import use_viewer, viewer_for_actor
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command, CommandResult
from tl_mod_awp.commands import AddIwpScope, CreateCwp, CreateIwp, CreateScopeItem
from tl_mod_awp.handlers.cwp import handle_create_cwp
from tl_mod_awp.handlers.iwp import handle_create_iwp
from tl_mod_awp.handlers.scope import handle_add_iwp_scope, handle_create_scope_item
from tl_mod_awp.names import CWP
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage, handle_adopt_schema_package
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
    handle_analyse_schema_package,
    handle_approve_schema_package,
    handle_draft_schema_package,
    handle_publish_schema_package,
    handle_submit_schema_package,
)
from tl_mod_schemareg.source import LedgerRegistrySource
from tl_mod_techreg.commands import ApplyRegisterImport, SetItemClass
from tl_mod_techreg.handlers.classify import handle_set_item_class
from tl_mod_techreg.handlers.imports import handle_apply_register_import, make_plan
from tl_mod_techreg.imports.mapping import parse_mapping
from tl_schema.registry import default_schema_dir

from dev.seed.demo_project.core import ADMIN
from dev.seed.demo_project.registry import register
from dev.seed.demo_project.world import PROJECT, SOURCE, TODAY, World, actor_of

PACKAGE = "co.acme.techreg.piping"
VERSION = "1.0.0"
PACK = f"{PACKAGE}@{VERSION}"
PACK_FILE = Path(__file__).resolve().parent / "data" / f"{PACK}.yaml"
COMPANY = "company"
AUTHOR = "ipetrov"  # drafts, analyses and submits the pack (approval refuses the author)
IMPORTER = "lhartmann"  # imports the register and makes its scope items
COMMODITY = "piping"
SCOPE_UOM = "in"
DISCIPLINE = "PIP"
INCHES_PER_HOUR = 20
LINES = 10
ISOS = 10  # for each line
WELDS = 20  # for each iso
SIZES = (2, 3, 4, 6, 8, 10, 12)  # nominal inches
PWHT_EVERY = 10
PACK_DAY = TODAY - timedelta(days=20)
SCOPE_DAY = TODAY - timedelta(days=18)
IMPORT_DAY = TODAY - timedelta(days=17)  # lines, then isos and welds on the two days after
CLASS_DAY = TODAY - timedelta(days=14)
_CWP_SQL = (
    "SELECT r.id FROM cur_core_record r JOIN cur_awp_cwp c ON c.id = r.id "
    "WHERE r.scope = :s AND r.type = :t AND r.voided = :v AND c.discipline = :d "
    "ORDER BY CASE WHEN r.status = 'Released for IWP development' THEN 0 ELSE 1 END, r.key"
)
_CWA_SQL = "SELECT code FROM cur_awp_cwa WHERE scope = :s AND retired = :v ORDER BY code"


def _run(
    world: World,
    who: str,
    day: date,
    handler: Any,
    model: type[Command],
    scope: str = PROJECT,
    **fields: Any,
) -> CommandResult:
    """One command as ``who`` on ``day``, read through ``who``'s own viewer (ADR-0016)."""
    with open_uow(world.target, readonly=True) as uow:
        viewer = viewer_for_actor(uow.conn(), actor_of(who))
    with world.on(day), use_viewer(viewer):
        return world.run(handler, model, by=who, scope=scope, **fields)


def _adopt_pack(world: World) -> None:
    """Publish the piping pack through the registry and adopt it for P200."""
    content = PACK_FILE.read_text(encoding="utf-8")
    drafted = _run(world, AUTHOR, PACK_DAY, handle_draft_schema_package, DraftSchemaPackage,
                   scope=COMPANY, content=content)  # fmt: skip
    package_id = str(drafted.stream_id)
    for who, handler, model in (
        (AUTHOR, handle_analyse_schema_package, AnalyseSchemaPackage),
        (AUTHOR, handle_submit_schema_package, SubmitSchemaPackage),
        (ADMIN, handle_approve_schema_package, ApproveSchemaPackage),
        (ADMIN, handle_publish_schema_package, PublishSchemaPackage),
    ):
        _run(world, who, PACK_DAY, handler, model, scope=COMPANY, package_id=package_id)
    _run(world, ADMIN, PACK_DAY, handle_adopt_schema_package, AdoptSchemaPackage, scope=COMPANY,
         project=PROJECT.split(":", 1)[1], package=PACKAGE, version=VERSION)  # fmt: skip


def _grant(world: World) -> None:
    account = world.scalar("SELECT account_id FROM cur_account WHERE username = :u", u=IMPORTER)
    with world.on(PACK_DAY), open_uow(world.target) as uow:
        grant_module_role(
            uow,
            GrantModuleRole(
                actor=actor_of(ADMIN),
                source=SOURCE,
                account_id=str(account),
                project=PROJECT,
                module="techreg",
                role="superuser",
                reason="demo project register controller",
            ),
        )


def _piping_cwp(world: World) -> str:
    """The piping work package of the section's IWP: an existing one, else one made here."""
    found = world.rows(_CWP_SQL, s=PROJECT, t=CWP, v=False, d=DISCIPLINE)
    if found:
        return str(found[0]["id"])
    areas = world.rows(_CWA_SQL, s=PROJECT, v=False)
    if not areas:
        raise RuntimeError("the awp section left no work area")
    made = _run(world, IMPORTER, SCOPE_DAY, handle_create_cwp, CreateCwp,
                discipline=DISCIPLINE, title="Piping welds of the technical register",
                cwa_code=str(areas[0]["code"]))  # fmt: skip
    return str(made.stream_id)


def _scope_items(world: World, lines: list[str], inches: list[int]) -> list[str]:
    """The section's own piping IWP and one weld scope item for each line, added to it; returns the
    keys of the items."""
    cwp = _piping_cwp(world)
    iwp = _run(world, IMPORTER, SCOPE_DAY, handle_create_iwp, CreateIwp,
               discipline=DISCIPLINE, title="Weld package of the technical register",
               cwp_id=cwp)  # fmt: skip
    made: list[CommandResult] = []
    for line, total in zip(lines, inches, strict=True):
        made.append(
            _run(
                world,
                IMPORTER,
                SCOPE_DAY,
                handle_create_scope_item,
                CreateScopeItem,
                commodity=COMMODITY,
                description=f"Welds of line {line}",
                qty=str(total),
                uom=SCOPE_UOM,
                est_hours=f"{total / INCHES_PER_HOUR:.1f}",
                cwp_id=cwp,
            )
        )
    _run(world, IMPORTER, SCOPE_DAY, handle_add_iwp_scope, AddIwpScope,
         iwp=str(iwp.stream_id), items=[str(m.stream_id) for m in made])  # fmt: skip
    return [str(m.key) for m in made]


def _import(
    world: World,
    day: date,
    name: str,
    item_type: str,
    columns: list[tuple[str, str, str]],
    cells: list[dict[str, str]],
) -> None:
    """One type through the import door: plan as the importer, then apply that plan."""
    mapping = {
        "name": name,
        "item_type": item_type,
        "columns": [{"column": c, "to": to, "type": kind} for c, to, kind in columns],
    }
    rows = [{"line": n, "cells": row} for n, row in enumerate(cells, 2)]
    with open_uow(world.target, readonly=True) as uow:
        viewer = viewer_for_actor(uow.conn(), actor_of(IMPORTER))
        with use_viewer(viewer):
            plan = make_plan(uow.conn(), PROJECT, PACK, parse_mapping(mapping), rows).plan
    _run(world, IMPORTER, day, handle_apply_register_import, ApplyRegisterImport, pack=PACK,
         mapping=mapping, rows=rows, plan_digest=plan.digest(), run=f"demo-{name}")  # fmt: skip


def _register(world: World, rng: random.Random) -> None:
    lines = [f"PL-{2001 + n}" for n in range(LINES)]
    isos = [(f"{line}-I{n:02d}", line) for line in lines for n in range(1, ISOS + 1)]
    sizes = [rng.choice(SIZES) for _ in range(len(isos) * WELDS)]
    per_line = ISOS * WELDS
    scope = _scope_items(
        world, lines, [sum(sizes[i : i + per_line]) for i in range(0, len(sizes), per_line)]
    )
    _import(
        world,
        IMPORT_DAY,
        "lines",
        "piping.line",
        [
            ("Line", "key", "string"),
            ("Size", "psets.piping_line.size", "decimal"),
            ("Service", "psets.piping_line.service", "string"),
        ],
        [{"Line": line, "Size": "12", "Service": "Hydrocarbon"} for line in lines],
    )
    _import(
        world,
        IMPORT_DAY + timedelta(days=1),
        "isos",
        "piping.iso",
        [("Iso", "key", "string"), ("Line", "parent", "string")],
        [{"Iso": iso, "Line": line} for iso, line in isos],
    )
    welds = [
        {
            "Iso": iso,
            "Weld": f"W{n:02d}",
            "Scope": scope[i // ISOS],
            "Size": str(sizes[i * WELDS + n - 1]),
            "PWHT": "true" if (i * WELDS + n) % PWHT_EVERY == 0 else "false",
        }
        for i, (iso, _line) in enumerate(isos)
        for n in range(1, WELDS + 1)
    ]
    _import(
        world,
        IMPORT_DAY + timedelta(days=2),
        "welds",
        "piping.weld",
        [
            ("Iso", "parent", "string"),
            ("Weld", "local_no", "string"),
            ("Scope", "scope_item", "string"),
            ("Size", "psets.weld.size_in", "decimal"),
            ("PWHT", "psets.weld.pwht_required", "bool"),
        ],
        welds,
    )
    _run(world, ADMIN, CLASS_DAY, handle_set_item_class, SetItemClass,
         item=world.id_of(isos[-1][0]), item_class="restricted",
         reason="client confidential isometric")  # fmt: skip
    print(f"techreg {LINES} lines {len(isos)} isos {len(welds)} welds, 1 restricted iso")


def build(world: World, rng: random.Random) -> None:
    # the pack's item types are read through the provider's registry: this section's provider
    # carries the ledger registry for the length of the section, as ``route`` does. The source keeps
    # its default time to live (an in-process publish or adopt is still seen at once): with ttl=0
    # every one of the 2,000 rows re-reads it and the section takes over its 60 s
    provider = DirectorySchemaProvider(default_schema_dir())
    provider.attach_registry(
        LedgerRegistrySource(lambda readonly=False: open_uow(world.target, readonly=readonly))
    )
    with use_provider(provider):
        _adopt_pack(world)
        _grant(world)
        _register(world, rng)


register("techreg", build, needs=("techreg.Item", "awp.ScopeItem"))
