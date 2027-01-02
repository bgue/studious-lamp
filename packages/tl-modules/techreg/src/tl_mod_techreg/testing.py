"""Helpers the register tests share (P2-REGISTER S1).

``use_rules`` installs the rules ``CreateItem`` reads for the length of a block, in place of the
adopted package's ``techreg.item_types`` (S2).

``ItemWorld`` is a ledger with the people of the register tests and the calls of the register
commands, run as the dispatcher runs them: the access word first, the intent, then the handler as
that person's viewer, one unit of work each. People: ``ada`` admin; ``uma`` and ``rob`` users;
``vera`` a viewer (no create word); ``dora`` the document controller (reads restricted items);
``con`` a register controller. The test package binds the property set ``weld`` to ``techreg.Item``.
``set_class`` appends the item's own ``Item.ClassSet`` for one item alone, for tests of the reads;
``SetItemClass`` is the command.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.intent import check_intent, intent_scope
from tl_core.ledger import NewEvent
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.util import new_ulid
from tl_testkit.kit.conformance import KitCase
from tl_testkit.kit.world import CLEARED, LEAD, KitWorld
from tl_testkit.quality.punch_world import SCOPE, World

from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import parse_mapping
from tl_mod_techreg.module import TECHREG_COMMANDS, spec
from tl_mod_techreg.names import ITEM, ITEM_CLASS_SET
from tl_mod_techreg.rules import (
    CreditRule,
    ItemTypeRule,
    NumberingRule,
    PackRules,
    StaticRules,
    installed,
)

REPO = Path(__file__).resolve().parents[5]
FIXTURES = REPO / "schema" / "fixtures"
PACK = "co.test.register@1.0.0"
SPEC = {c.model.__name__: c for c in TECHREG_COMMANDS}

#: A line, its isos, their welds: the three item types of the tests.
LINE = ItemTypeRule("piping.line", (), NumberingRule("external"))
ISO = ItemTypeRule("piping.iso", ("piping.line",), NumberingRule("external"))
WELD = ItemTypeRule(
    "piping.weld",
    ("piping.iso",),
    NumberingRule("composed", field="allocated"),
    required_psets=(),
    credit=CreditRule("inch-dia", "psets.weld.size_in"),
)
RULES = (LINE, ISO, WELD)
#: ``RULES`` with a route on the weld: the route of the test package (``write_package``).
ROUTED = (LINE, ISO, replace(WELD, route="test-weld"))


@contextmanager
def use_rules(rules: PackRules | Iterable[ItemTypeRule]) -> Iterator[None]:
    """Read ``rules`` (a ``PackRules`` or item type rules) inside the block."""
    reader = StaticRules(rules) if isinstance(rules, Iterable) else rules
    with installed(reader):
        yield


@contextmanager
def case_world(tmp: Path) -> Iterator[None]:
    """What ``CASE`` needs: the test package as the schema provider and ``ROUTED`` as the rules
    (``CreateTravelers`` makes nothing without a route)."""
    with provider(tmp), use_rules(ROUTED):
        yield


def write_package(directory: Path) -> None:
    """A company package that binds the property set ``weld`` to ``techreg.Item`` and has a route
    of one step for welds."""
    data: dict[str, Any] = {
        "package": "co.test.register",
        "version": "1.0.0",
        "kind": "company",
        "title": "Register test package",
        "description": "Binds one property set to the register item.",
        "psets": {
            "weld": {
                "label": "Weld",
                "description": "Weld data of a register item.",
                "applies_to": [ITEM],
                "enforcement": "advisory",
                "adoption": "mandatory",
                "custom_section": {"allowed": False},
                "properties": {
                    "size_in": {
                        "label": "Nominal size",
                        "description": "Nominal size in inches.",
                        "range": "decimal",
                    },
                    "welder": {
                        "label": "Welder",
                        "description": "The welder's stamp.",
                        "range": "string",
                    },
                },
            }
        },
        "routes": [
            {
                "id": "test-weld",
                "version": 1,
                "title": "Test weld",
                "applies_to": {"record_type": ITEM, "subtype": "piping.weld"},
                "dial": "controlled",
                "steps": [
                    {
                        "key": "weld",
                        "name": "Weld",
                        "instruction": "Weld the joint.",
                        "credit": {"weight": 100},
                    }
                ],
            }
        ],
    }
    (directory / "co.test.register@1.0.0.yaml").write_text(yaml.safe_dump(data), "utf-8")


@contextmanager
def provider(tmp: Path) -> Iterator[Path]:
    """The company fixtures plus the test package, as the process-wide schema provider."""
    directory = tmp / "schema"
    directory.mkdir()
    for path in FIXTURES.glob("*.yaml"):
        shutil.copy(path, directory / path.name)
    write_package(directory)
    with use_provider(DirectorySchemaProvider(directory)):
        yield directory


class ItemWorld(World):
    """The people above and the register commands."""

    def people(self) -> None:
        self.person("ada", ("admin",))
        self.person("uma", ("user",))
        self.person("rob", ("user",))
        self.person("dora", ("user", "document_controller"))
        self.person("vera", ("user",))
        self.person("con", ("user",))
        for name, module, role in (
            ("vera", "*", "viewer"),
            ("con", "techreg", "superuser"),
        ):
            self._grant(name, module, role)

    def _grant(self, name: str, module: str, role: str) -> None:
        from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
        from tl_core.auth.queries import find_account

        with open_uow(self.db) as uow:
            account = find_account(uow.conn(), username=name)
            assert account is not None
        with open_uow(self.db) as uow:
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:ada",
                    source="test",
                    account_id=account.account_id,
                    project=SCOPE,
                    module=module,
                    role=role,
                    reason="test",
                ),
            )

    def create(self, who: str, **fields: Any) -> Any:
        """``CreateItem`` as ``who``: access word, intent, handler, one unit of work."""
        return self.run(who, "CreateItem", **fields)

    def run(self, who: str, name: str, **fields: Any) -> Any:
        spec = SPEC[name]
        cmd = spec.model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
        with open_uow(self.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            viewer = cf.viewer_for_actor(conn, cmd.actor)
            cmd = check_intent(cmd, conn, viewer)
            with cf.use_viewer(viewer), intent_scope(cmd.intent):
                return spec.handler(uow, cmd)

    def item(self, key: str, item_type: str, parent: str | None = None, who: str = "uma",
             **more: Any) -> str:  # fmt: skip
        """The id of a new item with an external or composed key."""
        made = self.create(who, item_type=item_type, pack=PACK, key=key, parent_id=parent, **more)
        return str(made.stream_id)

    def set_class(self, item_id: str, to: str, act: str | None = None) -> None:
        """Append the item's own ``Item.ClassSet`` (what ``SetItemClass`` writes per item)."""
        with cf.system_view(), open_uow(self.db) as uow:
            version = int(
                uow.conn()
                .execute(
                    text("SELECT version FROM cur_core_record WHERE id=:i"),
                    {"i": item_id},
                )
                .scalar_one()
            )
            uow.append(
                stream_id=item_id,
                stream_type=ITEM,
                scope=SCOPE,
                expected_version=version,
                events=[
                    NewEvent(
                        event_type=ITEM_CLASS_SET,
                        payload={
                            "record_id": item_id,
                            "class": to,
                            "reason": "test",
                            "act_id": act or new_ulid(),
                            "feed_policy": "none",
                        },
                    )
                ],
                actor="user:dora",
                source="test",
                correlation_id=new_ulid(),
                causation_id=None,
            )

    def state(self, record: str) -> str:
        found = self.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=record)
        return "Active" if found is None else str(found)

    def has(self, key: str) -> bool:
        return int(self.scalar("SELECT count(*) FROM cur_core_record WHERE key = :k", k=key)) > 0

    def run_sql(self, sql: str, **params: Any) -> None:
        """A projection write (a test makes a voided or a superseded item without the command)."""
        with open_uow(self.db) as uow:
            uow.conn().execute(text(sql), params)

    def item_id(self, key: str) -> str:
        return str(self.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=key))

    def created_payload(self, item_id: str) -> dict[str, Any]:
        raw = self.scalar(
            "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Item.Created'",
            i=item_id,
        )
        return dict(json.loads(raw) if isinstance(raw, str) else raw)

    def item_row(self, item_id: str) -> dict[str, Any]:
        return self.rows("SELECT * FROM cur_techreg_item WHERE id = :i", i=item_id)[0]


# --- the conformance case of the module kit -----------------------------------------------------


def _key(prefix: str) -> str:
    """A new key that holds no record id (a typed id is refused, P2-READY S3b)."""
    return f"{prefix}-{new_ulid()[-12:]}"


def _line(world: KitWorld) -> str:
    """A top item made through ``CreateItem`` (the rules of the caller's ``use_rules``)."""
    made = world.call("CreateItem", item_type=LINE.key, pack=PACK, key=_key("L")).stream_id
    return str(made)


#: One new parent for each ledger and project: ``KitCase.answers`` are asked between two event
#: counts, so the parent a supersede names is made with the record, not when it is asked for.
_PARENTS: dict[tuple[str, str], str] = {}


def _new_parent(world: KitWorld) -> str:
    key = (str(world.db), world.scope)
    if key not in _PARENTS:
        _PARENTS[key] = _line(world)
    return _PARENTS[key]


def _iso(world: KitWorld) -> str:
    """An iso under a new line with one weld under it: the record page has a parent key and a row
    of its items."""
    iso = world.call(
        "CreateItem", item_type=ISO.key, pack=PACK, key=_key("I"), parent_id=_line(world)
    ).stream_id
    world.call("CreateItem", item_type=WELD.key, pack=PACK, parent_id=str(iso))
    _new_parent(world)
    return str(iso)


#: The import of one new line. The rows are made for each ask (a key is used once); the digest
#: is the plan of the same rows as the suite's lead reads it (a read, no write).
_IMPORT_MAP = {"name": "lines", "item_type": LINE.key, "columns": [{"column": "Key", "to": "key"}]}
_IMPORT_ROWS: list[dict[str, Any]] = []


def _import_rows(world: KitWorld) -> list[dict[str, Any]]:
    _IMPORT_ROWS[:] = [{"line": 2, "cells": {"Key": _key("L")}}]
    return list(_IMPORT_ROWS)


def _import_digest(world: KitWorld) -> str:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{LEAD}")):
            mapping = parse_mapping(_IMPORT_MAP)
            return make_plan(conn, world.scope, PACK, mapping, _IMPORT_ROWS).plan.digest()


CASE = KitCase(
    spec=spec,
    make=_iso,
    answers={
        "CreateItem": {
            "item_type": ISO.key,
            "pack": PACK,
            "key": lambda world: _key("I"),
            "parent_id": _line,
        },
        "SetItemClass": {"item_class": "restricted", "reason": "Held for the client"},
        "ReviseRegisterItem": {"revision": "D"},
        "SupersedeItem": {
            "key": lambda world: _key("I"),
            "reason": "Key change",
            "parent_id": _new_parent,
        },
        "VoidItem": {"reason": "Entered twice"},
        "CreateTravelers": {"under": _iso},
        "ApplyRegisterImport": {
            "pack": PACK,
            "mapping": _IMPORT_MAP,
            "rows": _import_rows,
            "plan_digest": _import_digest,
            "skip_invalid": False,
            "run": "kit",
        },
    },
    paths={"Active": (), "Superseded": ("SupersedeItem",), "Void": ("VoidItem",)},
    actors={"SetItemClass": CLEARED},  # the lead may not restrict: they could not read it after
    unreached={
        "Item.ReconfigFlagged": "a revise with a live traveler appends it",
        "Item.SampleSelected": "P2-REGISTER REG-2 (sampling) appends it",
    },
)

__all__ = [
    "CASE",
    "PACK",
    "ROUTED",
    "RULES",
    "ItemWorld",
    "case_world",
    "provider",
    "use_rules",
]
