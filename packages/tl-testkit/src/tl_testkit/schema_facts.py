"""What the schema declares, read from the YAML with a plain loader (P2-KIT-S12).

Tests compare the generators and the module registry with these facts, so nothing here may import
``tl_schema.generators``: the few naming rules (table names, offline values) are written out again
on purpose. Every ``*.yaml`` of ``schema/core`` and of a module directory is read, whether or not a
root imports it, so a file the generators never load shows up as a difference.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from tl_schema.resources import schema_root

#: The generic record type: class ``Record`` of the core schema, which names no record types.
CORE_RECORD = "core.Record"


def _load(path: Path) -> dict[str, Any]:
    document: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    return document if isinstance(document, dict) else {}


def module_names() -> frozenset[str]:
    """The directories of ``schema/modules`` that have a ``module.yaml``."""
    return frozenset(p.parent.name for p in (schema_root() / "modules").glob("*/module.yaml"))


@cache
def _classes() -> tuple[tuple[str, str, dict[str, Any]], ...]:
    """``(module, class name, class)`` for every class a schema file defines itself."""
    root = schema_root()
    directories = [root / "core", *(root / "modules" / m for m in sorted(module_names()))]
    found: list[tuple[str, str, dict[str, Any]]] = []
    for directory in directories:
        for path in sorted(directory.glob("*.yaml")):
            document = _load(path)
            classes: dict[str, Any] = document.get("classes") or {}
            if not classes:
                continue
            module = str((document.get("annotations") or {}).get("tl:module", directory.name))
            found.extend((module, name, body or {}) for name, body in classes.items())
    return tuple(found)


def _annotations(body: dict[str, Any]) -> dict[str, Any]:
    return body.get("annotations") or {}


def _named_types(body: dict[str, Any]) -> Iterator[str]:
    for part in str(_annotations(body).get("tl:record_types") or "").split(","):
        if part.strip():
            yield part.strip()


def record_types() -> frozenset[str]:
    return frozenset({CORE_RECORD, *(t for _, _, body in _classes() for t in _named_types(body))})


def offline_classes() -> dict[str, str]:
    """``{record type: tl:offline}``; a class naming several types leaves each to its subclass."""
    own = {(module, name): body for module, name, body in _classes()}
    found = {CORE_RECORD: str(_annotations(own["core", "Record"]).get("tl:offline"))}
    for module, _, body in _classes():
        for record_type in _named_types(body):
            source = own.get((module, record_type.removeprefix(f"{module}.")), body)
            found[record_type] = str(_annotations(source).get("tl:offline"))
    return found


def _current_state() -> Iterator[tuple[str, str, dict[str, Any]]]:
    for module, name, body in _classes():
        if str(_annotations(body).get("tl:current_state")).lower() == "true":
            yield module, re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower(), body


def tables() -> frozenset[str]:
    """``tl:table``, else ``cur_<module>_<class in snake case>``, of every current-state class."""
    return frozenset(
        str(_annotations(body).get("tl:table") or f"cur_{module}_{snake}")
        for module, snake, body in _current_state()
    )


def views() -> frozenset[str]:
    """``v_<module>_<class>``: a module's current-state class that holds records."""
    return frozenset(
        f"v_{module}_{snake}"
        for module, snake, body in _current_state()
        if module != "core" and any(_named_types(body))
    )


def ddl_files() -> list[str]:
    """The DDL paths under ``generated/``, sorted: each table and view in both dialects."""
    names = tables() | views()
    return sorted(f"ddl/{d}/{name}.sql" for d in ("postgres", "sqlite") for name in names)


def events() -> frozenset[tuple[str, int]]:
    """``(tl:event_type, tl:event_version)`` of every event class; the version defaults to 1."""
    return frozenset(
        (
            str(_annotations(body)["tl:event_type"]),
            int(_annotations(body).get("tl:event_version") or 1),
        )
        for _, _, body in _classes()
        if "tl:event_type" in _annotations(body)
    )


def setting_keys() -> list[str]:
    """The keys of ``schema/settings/platform.yaml``, in file order."""
    return [str(s["key"]) for s in _load(schema_root() / "settings" / "platform.yaml")["settings"]]


def kit_commands() -> dict[str, dict[str, str]]:
    """``{module: {command: access word}}`` for every module that has a ``kit.yaml``."""
    return {
        module: {
            name: str(body["word"])
            for name, body in _load(schema_root() / "modules" / module / "kit.yaml")[
                "commands"
            ].items()
        }
        for module in sorted(module_names())
        if (schema_root() / "modules" / module / "kit.yaml").is_file()
    }


def kit_command_names() -> list[str]:
    """Every command of every kit module, sorted."""
    return sorted(name for commands in kit_commands().values() for name in commands)
