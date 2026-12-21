"""siteforms section: the form author of the SITEFORMS demo and the controller grant for forms.

The account ``jdoe`` (Jordan Doe, forms author) is created with role ``user``, as ``channel``
creates its people (the same account service, the hash before the write). Every ``user`` account
derives ``user`` on every module, so ``jdoe`` needs no grant to edit a form template. The
controller ``lhartmann`` is granted ``forms`` ``superuser``, the role that holds
``forms.template.publish`` and, later, ``forms.distribute``. The grant is written by ``mokafor``
(the administrator).

The section writes no record and no event beyond those two account facts: no template, no
submission and no permit. A missing ``forms`` module is skipped silently, as ``channel`` skips a
missing ``permits`` module.

Draws: none; the texts are fixed. Nothing reads the clock: every write is inside ``world.on``.
"""

from __future__ import annotations

import random

from tl_adapters.db import open_uow
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_core.modules import load_modules

from dev.seed.demo_project.core import ADMIN, PASSWORD
from dev.seed.demo_project.registry import register
from dev.seed.demo_project.world import PROJECT, SOURCE, TODAY, World

#: (username, display name, job): created here, not by ``core``; the job is a comment only,
#: ``create_account`` does not store it
PEOPLE_NEW = (("jdoe", "Jordan Doe", "Forms author"),)
CONTROLLER = "lhartmann"
FORMS_MODULE = "forms"
CONTROLLER_ROLE = "superuser"  # the role that holds forms.template.publish (module-roles.yaml)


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
    if FORMS_MODULE not in modules:
        return
    with world.on(TODAY):
        account = world.scalar(
            "SELECT account_id FROM cur_account WHERE username = :u", u=CONTROLLER
        )
        with open_uow(world.target) as uow:
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor=f"user:{ADMIN}",
                    source=SOURCE,
                    account_id=str(account),
                    project=PROJECT,
                    module=FORMS_MODULE,
                    role=CONTROLLER_ROLE,
                    reason="demo project siteforms controller",
                ),
            )


def build(world: World, rng: random.Random) -> None:
    _people(world)
    _grants(world)
    print("siteforms 1 person 1 grant")


register("siteforms", build, needs=("forms.Template",))
