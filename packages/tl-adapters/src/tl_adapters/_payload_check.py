"""Strict payload validation at append (P2-GUARD): each event payload against its generated model.

Only the core events have a model. A module event is checked against the ``data.detail`` part of its
own catalog schema instead (P2-TOOLS-PV1): the reason is then the failed JSON Schema keyword and the
key is made of the schema's property names, never of payload text. Those schemas leave extra keys
open, and do not require a slot that a webhook body omits.

``TL_PAYLOAD_VALIDATION`` is ``off`` (default), ``collect`` or ``enforce``. ``collect`` records each
violation as ``(event_type, key, reason)`` in ``VIOLATIONS`` and logs it; the append goes on.
``enforce`` raises ``PayloadInvalid``. An event type the catalog does not know is reported (collect)
and never failed. The test session sets ``collect``, writes ``VIOLATIONS`` to
``.gate/payload-violations.txt`` and fails on one that ``tests/tools/payload_known.toml`` does not
list (root ``conftest.py``).
"""

from __future__ import annotations

import json
import logging
import os
import tomllib
from collections import Counter
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any

import tl_schema
from pydantic import BaseModel, ValidationError
from tl_core.ledger.hashing import canonical_json

log = logging.getLogger("tl.payload_validation")

#: ``(event_type, key, reason)`` -> number of times seen, for the whole process.
VIOLATIONS: Counter[tuple[str, str, str]] = Counter()
NO_CLASS = "no payload class"
MODES = ("off", "collect", "enforce")
GENERATED = Path(tl_schema.__file__).resolve().parent / "generated"

Triple = tuple[str, str, str]


class PayloadInvalid(ValueError):
    code = "payload_invalid"


def mode() -> str:
    value = os.environ.get("TL_PAYLOAD_VALIDATION", "off").strip().lower()
    return value if value in MODES else "off"


@cache
def catalog_index() -> dict[tuple[str, int], dict[str, Any]]:
    """``(event_type, schema_version)`` to the event's catalog index entry."""
    index = json.loads((GENERATED / "catalog" / "index.json").read_text(encoding="utf-8"))
    return {(e["event_type"], int(e["version"])): e for e in index["events"]}


@cache
def payload_classes() -> dict[tuple[str, int], type[BaseModel] | None]:
    """``(event_type, schema_version)`` to the generated payload class, or ``None`` if absent."""
    from tl_schema.generated import models

    found: dict[tuple[str, int], type[BaseModel] | None] = {}
    for key, entry in catalog_index().items():
        cls = getattr(models, entry["payload_class"], None)
        found[key] = cls if isinstance(cls, type) and issubclass(cls, BaseModel) else None
    return found


def compile_detail(document: dict[str, Any]) -> Any:
    """A validator for ``data.detail`` of one catalog schema document. References resolve within
    the document only: the empty registry keeps ``jsonschema`` from fetching anything."""
    from jsonschema import Draft202012Validator
    from referencing import Registry

    detail = document["properties"]["data"]["properties"]["detail"]
    if "$defs" in document:
        detail = {**detail, "$defs": document["$defs"]}
    return Draft202012Validator(
        detail, registry=Registry(), format_checker=Draft202012Validator.FORMAT_CHECKER
    )


@cache
def detail_validator(event_type: str, schema_version: int) -> Any:
    """The compiled validator of an event type and version, or ``None`` if the catalog has none."""
    entry = catalog_index().get((event_type, schema_version))
    if entry is None:
        return None
    path = GENERATED / "catalog" / entry["schema"]
    return compile_detail(json.loads(path.read_text(encoding="utf-8")))


def _schema_key(schema_path: Iterable[Any]) -> list[str]:
    """The failing place in the words of the schema: property names, ``[]`` for a list item and
    ``*`` for an open key (whose name is payload text)."""
    path = list(schema_path)
    words: list[str] = []
    steps = iter(enumerate(path))
    for at, step in steps:
        if step == "properties":
            words.append(str(next(steps)[1]))
        elif step in ("items", "prefixItems"):
            words.append("[]")
        elif step == "patternProperties":
            next(steps)
            words.append("*")
        elif step == "additionalProperties" and at < len(path) - 1:  # below an open key
            words.append("*")
    return words


def schema_problems(validator: Any, payload: dict[str, Any]) -> list[tuple[str, str]]:
    """``(key, keyword)`` per failure of the payload as the ledger stores it."""
    from referencing.exceptions import Unresolvable

    stored = json.loads(canonical_json(payload))
    found: dict[tuple[str, str], None] = {}
    try:
        for error in validator.iter_errors(stored):
            words = _schema_key(error.absolute_schema_path)
            if error.validator == "required":
                for name in error.validator_value:
                    if name not in error.instance:
                        found[(".".join([*words, name]), "required")] = None
            else:
                found[(".".join(words) or "-", str(error.validator))] = None
    except Unresolvable:
        return [("-", "$ref")]
    return list(found)


def check(event_type: str, schema_version: int, payload: dict[str, Any]) -> list[tuple[str, str]]:
    """``(key, reason)`` per violation; ``[(-, no payload class)]`` for a type the catalog does
    not know."""
    cls = payload_classes().get((event_type, schema_version))
    if cls is None:
        validator = detail_validator(event_type, schema_version)
        if validator is None:
            return [("-", NO_CLASS)]
        return schema_problems(validator, payload)
    try:
        cls.model_validate(payload)
    except ValidationError as exc:
        return [(".".join(str(p) for p in e["loc"]) or "-", e["type"]) for e in exc.errors()]
    return []


def validate_events(events: Iterable[Any]) -> None:
    """Apply the current mode to ``NewEvent``-like items (``event_type``, ``schema_version``,
    ``payload``). Does nothing when the mode is ``off``."""
    current = mode()
    if current == "off":
        return
    for event in events:
        problems = check(event.event_type, event.schema_version, event.payload)
        if current == "enforce":
            real = [p for p in problems if p[1] != NO_CLASS]
            if real:
                key, reason = real[0]
                raise PayloadInvalid(f"{event.event_type}: {key}: {reason}")
            continue
        for key, reason in problems:
            if VIOLATIONS[(event.event_type, key, reason)] == 0:
                log.warning("payload violation: %s %s %s", event.event_type, key, reason)
            VIOLATIONS[(event.event_type, key, reason)] += 1


def report_lines() -> list[str]:
    """Sorted ``event_type<TAB>key<TAB>reason<TAB>count`` lines."""
    return [f"{e}\t{k}\t{r}\t{n}" for (e, k, r), n in sorted(VIOLATIONS.items())]


def known_entries(path: Path) -> list[dict[str, str]]:
    """The entries of the known-violation list: ``event``, ``key``, ``reason``, ``why``."""
    return tomllib.loads(path.read_text(encoding="utf-8")).get("known", [])


def load_known(path: Path) -> set[Triple]:
    return {(e["event"], e["key"], e["reason"]) for e in known_entries(path)}


def unlisted(seen: Iterable[Triple], known: set[Triple]) -> list[Triple]:
    """The violations of ``seen`` that the list does not hold, sorted."""
    return sorted(set(seen) - known)
