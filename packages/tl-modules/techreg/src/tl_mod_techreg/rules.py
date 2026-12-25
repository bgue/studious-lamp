"""The rules of an item type, read through one seam (D5; ADR-0043).

``CreateItem`` knows nothing of packages: it asks ``current_rules().rule(conn, scope, pack,
item_type)`` and gets an ``ItemTypeRule`` or ``None``. The default is ``AdoptedPackRules``: the
``techreg.item_types`` section of the pack (``name@version``) the project has adopted.
``StaticRules`` is a fixed table of rules, for tests.

A new item names a pack version in force. An existing item keeps the version it was made with, so
its rule is read with ``item_rule``: that version when in force, else the version of the same pack
name that is, beside the rule it was made with.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Final, Literal, Protocol, cast, get_args

from sqlalchemy import Connection
from tl_core.schema_provider import get_provider
from tl_schema.packages import ItemTypeDef, PackageDoc, RouteDef
from tl_schema.registry import PackageError, PackageRegistry

NumberingKind = Literal["external", "composed", "allocated"]
#: The layer ``SetPsetValues`` writes a value to.
Layer = Literal["standard", "custom", "project"]
NUMBERING_KINDS: Final = get_args(NumberingKind)


@dataclass(frozen=True)
class NumberingRule:
    """How the key of an item of the type is made (design 3.4).

    ``external``: the key is given as it is. ``composed``: ``{parent.key}-{local}``. ``allocated``:
    ``{parent.key}-FW{seq:02}`` through the allocator. ``field`` is the rule a field-added item of
    the type takes when it differs from the import rule (a weld is composed by import and
    ``allocated`` in the field); ``CreateItem`` is the field door. ``pattern`` names the numbering
    pattern the import checks a key against.
    """

    rule: NumberingKind
    field: NumberingKind | None = None
    pattern: str | None = None

    @property
    def for_create(self) -> NumberingKind:
        return self.rule if self.field is None else self.field


@dataclass(frozen=True)
class CreditRule:
    """The unit of an item's credit quantity and, optionally, where the quantity is read from
    (``psets.<pset>.<property>`` of the item's own values). With neither, a ``count`` is 1."""

    unit: str
    source: str | None = None


@dataclass(frozen=True)
class ItemTypeRule:
    key: str
    parents: tuple[str, ...]
    numbering: NumberingRule
    required_psets: tuple[str, ...] = ()
    credit: CreditRule = field(default_factory=lambda: CreditRule("count"))
    #: ``<set>.<property>`` names an item needs before a traveler is made for it.
    required_values: tuple[str, ...] = ()
    #: The id of the route items of the type follow, in the package of the type.
    route: str | None = None


@dataclass(frozen=True)
class RuleOfItem:
    """The rule of an existing item: ``rule`` of the version in force and, when that is not the
    item's own version (``upgraded``), ``made``, the rule of its own."""

    rule: ItemTypeRule | None
    upgraded: bool = False
    made: ItemTypeRule | None = None

    def same_measure(self, unit: str | None) -> bool:
        """Whether a quantity held in ``unit`` still stands: unit and source are as before."""
        return (
            self.rule is not None
            and self.made is not None
            and unit == self.rule.credit.unit
            and self.made.credit.source == self.rule.credit.source
        )


class PackRules(Protocol):
    def rule(
        self, conn: Connection, scope: str, pack: str, item_type: str
    ) -> ItemTypeRule | None: ...

    def version_in_force(self, scope: str, pack: str) -> str | None:
        """``pack`` (``name@version``) when ``scope`` has it in force, else the version of the
        same pack name that is, else ``None``."""
        ...

    def of_item(self, conn: Connection, scope: str, pack: str, item_type: str) -> RuleOfItem:
        """The rule of an existing item made with ``pack``; see ``item_rule``."""
        ...


class StaticRules:
    """A fixed table of rules, the same for every scope and pack."""

    def __init__(self, rules: Iterable[ItemTypeRule] = ()) -> None:
        self._rules = {r.key: r for r in rules}

    def rule(self, conn: Connection, scope: str, pack: str, item_type: str) -> ItemTypeRule | None:
        return self._rules.get(item_type)

    def version_in_force(self, scope: str, pack: str) -> str | None:
        return pack

    def of_item(self, conn: Connection, scope: str, pack: str, item_type: str) -> RuleOfItem:
        return RuleOfItem(self._rules.get(item_type))


def _in_force(scope: str) -> tuple[PackageRegistry | None, list[PackageDoc]]:
    """The registry and the documents in force for ``scope``: ``registry().adopted(scope, pins)``
    with the pins the registry holds, and the directory's versions when the pins do not fit (as
    ``permits.kinds`` reads). A scope the registry cannot read, or a process with no registry, has
    none."""
    provider = get_provider()
    registry_of = getattr(provider, "registry", None)
    if registry_of is None:
        return None, []
    registry: PackageRegistry = registry_of()
    pins_of = getattr(provider, "pins_of", None)
    pins: dict[str, str] = dict(pins_of(scope)) if pins_of is not None else {}
    try:
        try:
            return registry, registry.adopted(scope, pins)
        except PackageError:
            if not pins:
                raise
            return registry, registry.adopted(scope)
    except (PackageError, ValueError):
        return registry, []


def _as_rule(item: ItemTypeDef) -> ItemTypeRule | None:
    """The rule of one item type; ``None`` when its numbering is unknown (publish refuses that, a
    directory file may still hold it)."""
    kind, field_kind = item.numbering.rule, item.numbering.field
    if kind not in NUMBERING_KINDS or field_kind not in (None, *NUMBERING_KINDS):
        return None
    return ItemTypeRule(
        item.key,
        tuple(item.parents),
        NumberingRule(
            cast(NumberingKind, kind),
            cast("NumberingKind | None", field_kind),
            item.numbering.pattern,
        ),
        tuple(item.required_psets),
        CreditRule(item.credit.unit, item.credit.source),
        tuple(item.required_values),
        item.route,
    )


def item_type_def(scope: str, pack: str, item_type: str) -> ItemTypeDef | None:
    """The item type of the package ``pack`` (``name@version``) as ``scope`` has adopted it."""
    for doc in _in_force(scope)[1]:
        if doc.key() == pack:
            return _type_of(doc, item_type)
    return None


def _type_of(doc: PackageDoc, item_type: str) -> ItemTypeDef | None:
    return next((i for i in doc.item_types if i.key == item_type), None)


def _of_name(docs: list[PackageDoc], pack: str) -> PackageDoc | None:
    """``pack`` (``name@version``) among ``docs``, else the version of the same package name."""
    name = pack.partition("@")[0]
    exact = next((d for d in docs if d.key() == pack), None)
    return exact or next((d for d in docs if d.package == name), None)


def _rule_of(doc: PackageDoc, item_type: str) -> ItemTypeRule | None:
    found = _type_of(doc, item_type)
    return None if found is None else _as_rule(found)


def package_of_item(scope: str, pack: str) -> PackageDoc | None:
    """The package of an existing item: ``pack`` (``name@version``) as ``scope`` has adopted it,
    else the version of the same package name in force (an item keeps the version it was made
    with). The card and the rules read through this."""
    return _of_name(_in_force(scope)[1], pack)


def packages_of_items(scope: str, packs: Iterable[str]) -> dict[str, PackageDoc | None]:
    """``package_of_item`` of each of ``packs``, with one read of what is in force."""
    docs = _in_force(scope)[1]
    return {pack: _of_name(docs, pack) for pack in packs}


def route_of_type(doc: PackageDoc, item_type: str) -> tuple[ItemTypeDef, RouteDef | None] | None:
    """The item type of ``doc`` and the route its items follow (the highest version ``doc``
    carries; ``None`` when the type names none). ``None``: ``doc`` has not the type. A route is
    only ever taken from the pack of its own type: two packs may use one type key."""
    item = _type_of(doc, item_type)
    if item is None:
        return None
    versions = [r for r in doc.routes if r.id == item.route]
    return item, max(versions, key=lambda r: r.version, default=None)


class AdoptedPackRules:
    """The item types of the package ``pack`` (``name@version``) as ``scope`` has adopted it. A pack
    the scope has not adopted knows no item type, whoever else has adopted it."""

    def rule(self, conn: Connection, scope: str, pack: str, item_type: str) -> ItemTypeRule | None:
        found = item_type_def(scope, pack, item_type)
        return None if found is None else _as_rule(found)

    def version_in_force(self, scope: str, pack: str) -> str | None:
        doc = package_of_item(scope, pack)
        return None if doc is None else doc.key()

    def of_item(self, conn: Connection, scope: str, pack: str, item_type: str) -> RuleOfItem:
        registry, docs = _in_force(scope)  # one read for both versions
        doc = _of_name(docs, pack)
        if registry is None or doc is None:
            return RuleOfItem(None)
        rule = _rule_of(doc, item_type)
        if doc.key() == pack:
            return RuleOfItem(rule)
        name, _, version = pack.partition("@")
        try:
            made = _rule_of(registry.get(name, version), item_type)
        except PackageError:
            made = None
        return RuleOfItem(rule, True, made)


_RULES: ContextVar[PackRules | None] = ContextVar("tl_techreg_rules", default=None)
_ADOPTED: Final = AdoptedPackRules()


def current_rules() -> PackRules:
    """The rules ``CreateItem`` reads: the adopted pack's, or what a test has installed."""
    found = _RULES.get()
    return _ADOPTED if found is None else found


@contextmanager
def installed(rules: PackRules) -> Iterator[None]:
    """Read ``rules`` inside the block (``tl_mod_techreg.testing.use_rules`` wraps it)."""
    token = _RULES.set(rules)
    try:
        yield
    finally:
        _RULES.reset(token)


def item_rule(conn: Connection, scope: str, pack: str, item_type: str) -> RuleOfItem:
    """The rule of an existing item made with ``pack``; ``rule`` is ``None`` when the scope has no
    version of that pack name, or the version in force has not the type."""
    return current_rules().of_item(conn, scope, pack, item_type)
