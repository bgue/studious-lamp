"""route section: the concrete-pour route of P200 (P2-RT1 T5a), built through the real commands.

The administrator ``mokafor`` publishes ``co.acme.routes@1.0.0`` through the schema registry. The
author (``ipetrov``, the document controller) drafts, analyses and submits it, because approval
refuses the author. ``mokafor`` then adopts it for P200, before the first traveler. For the first
two ``concrete`` scope items of P200 in key order, ``lhartmann`` creates a traveler on the route
``concrete-pour`` version 1. On the first traveler, ``lhartmann`` offers the formwork, rebar and
embeds steps to ``pnair`` for the two days from TODAY, and ``pnair`` accepts. The second traveler
stays Open with no assignment. Nothing is recorded or confirmed here: the demo script does that.
When P200 has fewer than two concrete scope items, the section first creates them through the
scope-item command (decision D37). If no concrete item is found after that, the section says so in
one line and builds nothing. Draws: none; every event falls on its day through ``world.on(day)``,
never after TODAY.
"""

from __future__ import annotations

import random
from datetime import timedelta
from pathlib import Path
from typing import Any

from tl_adapters.db import open_uow
from tl_core.confidentiality import use_viewer, viewer_for_actor
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_mod_assign.commands import AcceptAssignment, Line, OfferAssignment
from tl_mod_assign.handlers.life import handle_accept_assignment
from tl_mod_assign.handlers.offer import handle_offer_assignment
from tl_mod_awp.commands import CreateScopeItem
from tl_mod_awp.handlers.scope import handle_create_scope_item
from tl_mod_route.commands import CreateTraveler
from tl_mod_route.handlers.create import handle_create_traveler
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
from tl_schema.registry import default_schema_dir

from dev.seed.demo_project.core import ADMIN
from dev.seed.demo_project.registry import register
from dev.seed.demo_project.world import PROJECT, TODAY, World, actor_of

REPO = Path(__file__).resolve().parents[3]
PACKAGE_FILE = REPO / "schema" / "fixtures" / "packages" / "co.acme.routes@1.0.0.yaml"
PACKAGE = "co.acme.routes@1.0.0"
ROUTE_ID = "concrete-pour"
ROUTE_VERSION = 1
COMPANY = "company"
COMMODITY = "concrete"
TRAVELERS = 2  # the first concrete scope items in key order get a traveler
AUTHOR = "ipetrov"  # drafts, analyses and submits the package (approval refuses the author)
FIELD = "lhartmann"  # creates the travelers and offers the work (awp and quality superuser)
ASSIGNEE = "pnair"  # the civil foreman who accepts the offer
OFFERED_STEPS = ("formwork", "rebar", "embeds")
PUBLISH_DAY = TODAY - timedelta(days=12)
TRAVELER_DAY = TODAY - timedelta(days=10)  # the first traveler; the second follows a day later
OFFER_DAY = TODAY - timedelta(days=9)
ACCEPT_DAY = TODAY - timedelta(days=8)
NO_ITEMS_NOTE = "route: no concrete scope items of P200"
#: D37: the section creates the concrete items it needs when P200 has fewer than TRAVELERS of them
SCOPE_DAY = TODAY - timedelta(days=14)
SCOPE_QTY = "12"
SCOPE_UOM = "m3"
SCOPE_HOURS = "8.0"
_ITEMS_SQL = (
    "SELECT r.id AS id, r.key AS key FROM cur_core_record r "
    "JOIN cur_awp_scope_item s ON s.id = r.id "
    "WHERE r.scope = :s AND r.type = 'awp.ScopeItem' AND s.commodity = :c AND r.voided = :v "
    "ORDER BY r.key"
)


def _run(
    world: World,
    who: str,
    day: Any,
    handler: Any,
    model: type[Command],
    scope: str = PROJECT,
    **fields: Any,
) -> Any:
    """One command as ``who`` on ``day``, read through ``who``'s own viewer (ADR-0016)."""
    with open_uow(world.target, readonly=True) as uow:
        viewer = viewer_for_actor(uow.conn(), actor_of(who))
    with world.on(day), use_viewer(viewer):
        return world.run(handler, model, by=who, scope=scope, **fields)


def _publish(world: World) -> None:
    """Draft, analyse, submit, approve and publish the route package through the registry."""
    content = PACKAGE_FILE.read_text(encoding="utf-8")
    drafted = _run(
        world,
        AUTHOR,
        PUBLISH_DAY,
        handle_draft_schema_package,
        DraftSchemaPackage,
        scope=COMPANY,
        content=content,
    )
    package = str(drafted.stream_id)
    _run(
        world,
        AUTHOR,
        PUBLISH_DAY,
        handle_analyse_schema_package,
        AnalyseSchemaPackage,
        scope=COMPANY,
        package_id=package,
    )
    _run(
        world,
        AUTHOR,
        PUBLISH_DAY,
        handle_submit_schema_package,
        SubmitSchemaPackage,
        scope=COMPANY,
        package_id=package,
    )
    _run(
        world,
        ADMIN,
        PUBLISH_DAY,
        handle_approve_schema_package,
        ApproveSchemaPackage,
        scope=COMPANY,
        package_id=package,
    )
    _run(
        world,
        ADMIN,
        PUBLISH_DAY,
        handle_publish_schema_package,
        PublishSchemaPackage,
        scope=COMPANY,
        package_id=package,
    )


def _adopt(world: World) -> None:
    """P200 adopts the published route package (ADR-0070 d6); its approver does it."""
    name, version = PACKAGE.split("@")
    _run(
        world,
        ADMIN,
        PUBLISH_DAY,
        handle_adopt_schema_package,
        AdoptSchemaPackage,
        scope=COMPANY,
        project=PROJECT.removeprefix("project:"),
        package=name,
        version=version,
    )


def _concrete_items(world: World) -> list[dict[str, Any]]:
    return world.rows(_ITEMS_SQL, s=PROJECT, c=COMMODITY, v=False)


def _create_items(world: World, count: int) -> list[str]:
    """``count`` concrete scope items of P200 through the scope-item command (D37), by the field
    engineer on ``SCOPE_DAY``; the fixed values draw no random numbers."""
    made: list[str] = []
    for number in range(1, count + 1):
        result = _run(
            world,
            FIELD,
            SCOPE_DAY,
            handle_create_scope_item,
            CreateScopeItem,
            commodity=COMMODITY,
            description=f"Slab pour line {number:02d}",
            qty=SCOPE_QTY,
            uom=SCOPE_UOM,
            est_hours=SCOPE_HOURS,
        )
        made.append(str(result.stream_id))
    return made


def build(world: World, rng: random.Random) -> None:
    items = _concrete_items(world)
    if len(items) < TRAVELERS:
        _create_items(world, TRAVELERS - len(items))
        items = _concrete_items(world)
    if not items:
        print(NO_ITEMS_NOTE)
        return
    # the route is resolved through the provider's registry: this section's provider carries the
    # ledger registry for the length of the section (the demo's directory provider is unchanged)
    provider = DirectorySchemaProvider(default_schema_dir())
    factory = _factory(world)
    provider.attach_registry(LedgerRegistrySource(factory, ttl=0))
    with use_provider(provider):
        _publish(world)
        _adopt(world)
        travelers: list[str] = []
        for index, item in enumerate(items[:TRAVELERS]):
            made = _run(
                world,
                FIELD,
                TRAVELER_DAY + timedelta(days=index),
                handle_create_traveler,
                CreateTraveler,
                subject_id=str(item["id"]),
                route_package=PACKAGE.partition("@")[0],
                route_id=ROUTE_ID,
                route_version=ROUTE_VERSION,
            )
            travelers.append(str(made.stream_id))
        first = travelers[0]
        offer = _run(
            world,
            FIELD,
            OFFER_DAY,
            handle_offer_assignment,
            OfferAssignment,
            assignee_id=actor_of(ASSIGNEE),
            window_start=TODAY.isoformat(),
            window_end=(TODAY + timedelta(days=1)).isoformat(),
            lines=[Line(kind="step", traveler_id=first, step_key=key) for key in OFFERED_STEPS],
        )
        _run(
            world,
            ASSIGNEE,
            ACCEPT_DAY,
            handle_accept_assignment,
            AcceptAssignment,
            assignment_id=str(offer.stream_id),
        )


def _factory(world: World) -> Any:
    """An ``open_uow`` factory for the registry source, on the demo's ledger."""

    def factory(readonly: bool = False) -> Any:
        return open_uow(world.target, readonly=readonly)

    return factory


register("route", build, needs=("route.Traveler", "assign.Assignment", "awp.ScopeItem"))
