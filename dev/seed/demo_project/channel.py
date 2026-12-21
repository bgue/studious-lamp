"""channel section: the roster of P2-FIELD, the two missing people, their module roles and two
stop-work permits in the area "crane zone B" (P2-FIELD-T06).

The people ``rgarcia`` (labourer) and ``lchen`` (area supervisor) are created with role ``user``,
as ``core`` creates the roster (the same account service, the hash before the write). Module roles
are granted by ``mokafor`` (the administrator): every person of the channel roster holds
``channel`` ``user``; ``hsato`` also holds ``channel`` ``superuser`` (the word ``channel.view`` is a
controller word); ``lchen`` holds ``permits`` ``user``, the lowest role that holds the word
``permits.suspend``. Two permits in the area ``crane zone B`` are requested by ``pnair``, approved
by ``ipetrov`` and issued by ``mokafor`` (the ``issued_by`` of the demo), all on ``TODAY``. The
section writes no channel binding and no channel event: the demo binds in its first clause.

Draws: none; the texts are fixed. Nothing reads the clock: every write is inside ``world.on``.
"""

from __future__ import annotations

import random
from datetime import timedelta
from typing import Any

from tl_adapters.db import open_uow
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_core.confidentiality import use_viewer, viewer_for_actor
from tl_core.modules import load_modules
from tl_mod_permits.commands import ApprovePermit, IssuePermit, RequestPermit
from tl_mod_permits.handlers.permit import (
    handle_approve_permit,
    handle_issue_permit,
    handle_request_permit,
)
from tl_mod_permits.kinds import KindRule

from dev.seed.demo_project.core import ADMIN, PASSWORD, PEOPLE
from dev.seed.demo_project.permits import KIND_CYCLE, ensure_kinds
from dev.seed.demo_project.registry import register
from dev.seed.demo_project.world import PROJECT, SOURCE, TODAY, World, actor_of

#: (username, display name, job): created here, not by ``core``
PEOPLE_NEW = (
    ("rgarcia", "Rob Garcia", "Labourer, civil"),
    ("lchen", "Lin Chen", "Area supervisor"),
)
#: the people of the channel roster, in the order their grants are written
ROSTER = ("rgarcia", "lchen", "pnair", "mokafor", "hsato")
CHANNEL = "channel"
PERMITS_MODULE = "permits"
CHANNEL_USER = "user"
CHANNEL_CONTROLLER = "superuser"  # the role that holds the controller words (module-roles.yaml)
CHANNEL_CONTROLLERS = ("hsato",)
SUPERVISOR = "lchen"
SUPERVISOR_PERMITS_ROLE = "user"  # the lowest role holding permits.suspend (user and superuser)
AREA = "crane zone B"
REQUESTER = "pnair"  # requests (the foreman); holder is the display name of the roster
APPROVER = "ipetrov"  # the controller of the permits module (approves)
ISSUER = ADMIN  # issues: the issued_by of the demo permits
#: (description, location) of the two permits, in order
PERMIT_TEXTS = (
    ("Lift and set pre-cast units under the crane", "Crane zone B, north pad"),
    ("Rig and sling steel for the crane pick", "Crane zone B, south pad"),
)
PERMIT_DAYS = 1  # needed_from TODAY, needed_until TODAY + 1, as the permits section does


def _names() -> dict[str, str]:
    known = {p.username: p.name for p in PEOPLE}
    known.update({username: name for username, name, _ in PEOPLE_NEW})
    return known


def _run(world: World, who: str, handler: Any, model: Any, **fields: Any) -> Any:
    """One permit command as ``who`` on ``TODAY``, read through ``who``'s own viewer (ADR-0016)."""
    with open_uow(world.target, readonly=True) as uow:
        viewer = viewer_for_actor(uow.conn(), actor_of(who))
    with world.on(TODAY), use_viewer(viewer):
        return world.run(handler, model, by=who, scope=PROJECT, **fields)


def _people(world: World) -> None:
    with world.on(TODAY):
        for username, name, _job in PEOPLE_NEW:
            prepared = prepare_password(PASSWORD, username=username)  # hash before the write
            with open_uow(world.target) as uow:
                accounts.create_account(
                    uow,
                    username=username,
                    display_name=name,
                    kind="person",
                    roles=["user"],
                    password=prepared,
                    by="svc:demo-project",
                )


def _grants(world: World) -> None:
    modules = {spec.name for spec in load_modules()}
    wanted: list[tuple[str, str, str]] = []  # (username, module, role)
    for username in ROSTER:
        wanted.append((username, CHANNEL, CHANNEL_USER))
        if username in CHANNEL_CONTROLLERS:
            wanted.append((username, CHANNEL, CHANNEL_CONTROLLER))
    wanted.append((SUPERVISOR, PERMITS_MODULE, SUPERVISOR_PERMITS_ROLE))
    with world.on(TODAY):
        for username, module, role in wanted:
            if module not in modules:
                continue
            account = world.scalar(
                "SELECT account_id FROM cur_account WHERE username = :u", u=username
            )
            with open_uow(world.target) as uow:
                grant_module_role(
                    uow,
                    GrantModuleRole(
                        actor=f"user:{ADMIN}",
                        source=SOURCE,
                        account_id=str(account),
                        project=PROJECT,
                        module=module,
                        role=role,
                        reason="demo project channel roster",
                    ),
                )


def _permit_kind(kinds: dict[str, KindRule]) -> KindRule:
    """The first kind of the pack's order whose issue needs no gas test and no isolation."""
    for code in KIND_CYCLE:
        if not kinds[code].needs_gas_test and not kinds[code].needs_isolation:
            return kinds[code]
    raise RuntimeError("no permit kind can be issued without a gas test or an isolation")


def _permits(world: World) -> None:
    rule = _permit_kind(ensure_kinds(world))
    kind = rule.code
    holder = _names()[REQUESTER]
    precautions = [p.id for p in rule.precautions]
    for description, location in PERMIT_TEXTS:
        made = _run(
            world,
            REQUESTER,
            handle_request_permit,
            RequestPermit,
            permit_kind=kind,
            area=AREA,
            location_text=location,
            work_description=description,
            holder=holder,
            needed_from=TODAY.isoformat(),
            needed_until=(TODAY + timedelta(days=PERMIT_DAYS)).isoformat(),
        )
        permit = str(made.stream_id)
        _run(world, APPROVER, handle_approve_permit, ApprovePermit, permit=permit)
        _run(
            world,
            ISSUER,
            handle_issue_permit,
            IssuePermit,
            permit=permit,
            precautions=precautions,
        )


def build(world: World, rng: random.Random) -> None:
    _people(world)
    _grants(world)
    _permits(world)
    print(f"channel {len(ROSTER)} people {len(PERMIT_TEXTS)} permits")


register("channel", build, needs=("channel.Binding", "permits.Permit"))
