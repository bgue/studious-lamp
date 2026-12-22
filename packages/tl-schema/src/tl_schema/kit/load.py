# pyright: basic
"""Read one module for the kit compiler: ``kit.yaml``, its LinkML classes and the workflows.

Everything LinkML knows is copied into plain values here, so the ``SchemaView`` is dropped before
compiling. LinkML is imported inside the functions: importing ``tl_schema.kit`` must not need it.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import chdir
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from tl_schema.modules import ModuleRoot

SPEC_FILE = "kit.yaml"


class KitSpecError(ValueError):
    """A wrong spec: every problem at once, one line each."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("\n".join(problems))


def line(path: str, what: str) -> str:
    return f"{SPEC_FILE}: {path}: {what}" if path else f"{SPEC_FILE}: {what}"


@dataclass(frozen=True)
class Slot:
    name: str
    column: str  # the column it is in its class's table
    kind: str  # "string", "integer", "boolean", "datetime", "decimal", "enum", "json", ...
    required: bool = False
    pattern: str = ""
    equals_string: str | None = None
    choices: tuple[str, ...] = ()  # enum values
    is_id: bool = False  # range Ulid


@dataclass(frozen=True)
class Class:
    name: str
    slots: tuple[Slot, ...]  # induced, in LinkML order
    table: str = ""  # current-state classes only
    view: str = ""
    record_type: str = ""


@dataclass(frozen=True)
class Workflow:
    record_type: str
    states: tuple[str, ...]
    transitions: Mapping[str, tuple[str, ...]]  # name -> the ``from`` states as written


@dataclass(frozen=True)
class ModuleSource:
    name: str
    spec: Any  # the parsed kit.yaml
    tables: Mapping[str, Class]  # class name -> current-state class of this module
    events: Mapping[str, Class]  # event type -> payload class of this module
    workflows: Mapping[str, tuple[Workflow, ...]]  # record type -> workflows
    record_types: frozenset[str]  # every record type of the repository
    relations: frozenset[str]
    problems: tuple[str, ...] = field(default=())  # found while reading


def _duplicates(node: yaml.Node | None, path: str, found: list[str], seen: set[int]) -> None:
    if node is None or id(node) in seen:
        return
    seen.add(id(node))
    if isinstance(node, yaml.MappingNode):
        keys: set[tuple[str, str]] = set()
        for key, value in node.value:
            name = str(key.value) if isinstance(key, yaml.ScalarNode) else "?"
            where = f"{path}.{name}" if path else name
            if (key.tag, name) in keys:
                found.append(line(where, "duplicate key"))
            keys.add((key.tag, name))
            _duplicates(value, where, found, seen)
    elif isinstance(node, yaml.SequenceNode):
        for index, value in enumerate(node.value):
            _duplicates(value, f"{path}[{index}]", found, seen)


def parse_spec(text: str) -> tuple[Any, list[str]]:
    """The YAML value and one line per duplicate key."""
    found: list[str] = []
    try:
        _duplicates(yaml.compose(text, Loader=yaml.SafeLoader), "", found, set())
        return yaml.safe_load(text), found
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"line {mark.line + 1}" if mark is not None else ""
        what = getattr(exc, "problem", None) or "cannot be read"
        raise KitSpecError([line(where, f"not readable YAML: {what}")]) from exc


def _yaml_file(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    return value if isinstance(value, dict) else {}


def _annotation(element: Any, tag: str) -> str:
    annotations = element.annotations
    if not annotations:
        return ""
    try:
        return str(annotations[tag].value)
    except KeyError:
        return ""


def _slot(view: Any, slot: Any) -> Slot:
    is_json = bool(_annotation(slot, "tl:json"))
    column = _annotation(slot, "tl:column") or (f"{slot.name}_json" if is_json else slot.name)
    rng = slot.range or "string"
    choices: tuple[str, ...] = ()
    if is_json or slot.multivalued:
        kind = "json"
    elif rng in view.all_enums():
        kind = "enum"
        choices = tuple(str(v) for v in view.get_enum(rng).permissible_values)
    elif rng in view.all_types():
        kind = str(view.type_ancestors(rng)[-1]).lower()
    else:
        kind = "json"  # a class, ``Any`` included
    return Slot(
        name=str(slot.name),
        column=column,
        kind=kind,
        required=bool(slot.required or slot.identifier),
        pattern=str(slot.pattern or ""),
        equals_string=None if slot.equals_string is None else str(slot.equals_string),
        choices=choices,
        is_id=rng == "Ulid",
    )


def _classes(root: ModuleRoot) -> tuple[dict[str, Class], dict[str, Class]]:
    """``(current-state classes by name, payload classes by event type)`` of the module."""
    from linkml_runtime.utils.schemaview import SchemaView

    from tl_schema.generate import release_schema_views
    from tl_schema.generators import ddl

    tables: dict[str, Class] = {}
    events: dict[str, Class] = {}
    try:
        with chdir(root.directory):
            view = SchemaView(root.file)
            names = view.all_classes()  # loads the imports: schema_map is partial before
            own = {
                s.id
                for s in (view.schema_map or {}).values()
                if _annotation(s, "tl:module") == root.name
            }
            for class_name in names:
                definition = view.get_class(class_name)
                if definition is None or definition.from_schema not in own:
                    continue
                current = bool(_annotation(definition, "tl:current_state"))
                event_type = _annotation(definition, "tl:event_type")
                if not current and not event_type:
                    continue
                slots = tuple(_slot(view, s) for s in view.class_induced_slots(class_name))
                if event_type:
                    events[event_type] = Class(name=str(class_name), slots=slots)
                if current:
                    types = _annotation(definition, "tl:record_types")
                    tables[str(class_name)] = Class(
                        name=str(class_name),
                        slots=slots,
                        table=ddl.table_name(view, class_name),
                        view=ddl.view_name(view, class_name) or "",
                        record_type="" if "," in types else types.strip(),
                    )
    finally:
        release_schema_views()
    return tables, events


def _record_types(schema: Path) -> set[str]:
    """Every ``tl:record_types`` annotation of the core and module schema files."""
    found: set[str] = set()
    for path in [*schema.glob("core/*.yaml"), *schema.glob("modules/*/*.yaml")]:
        if path.name == SPEC_FILE:
            continue
        for definition in (_yaml_file(path).get("classes") or {}).values():
            value = ((definition or {}).get("annotations") or {}).get("tl:record_types")
            if value:
                found.update(part.strip() for part in str(value).split(","))
    return found


def _workflows(directory: Path) -> dict[str, tuple[Workflow, ...]]:
    found: dict[str, tuple[Workflow, ...]] = {}
    for path in sorted(directory.glob("*.yaml")):
        data = _yaml_file(path)
        record_type = str(data.get("record_type", ""))
        workflow = Workflow(
            record_type=record_type,
            states=tuple(str(s["name"]) for s in data.get("states") or []),
            transitions={
                str(t["name"]): tuple(str(s) for s in t.get("from") or [])
                for t in data.get("transitions") or []
            },
        )
        found[record_type] = (*found.get(record_type, ()), workflow)
    return found


def load_module(root: ModuleRoot, workflows: Path) -> ModuleSource:
    """Read ``root/kit.yaml``, the module's classes and every workflow in ``workflows``.

    The schema directory is the one that holds ``modules/<name>``.
    """
    spec, problems = parse_spec((root.directory / SPEC_FILE).read_text(encoding="utf-8"))
    tables, events = _classes(root)
    schema = root.directory.parent.parent
    flows = _workflows(workflows)
    links = _yaml_file(schema / "core" / "links.yaml")
    relations = links.get("enums", {}).get("LinkRelation", {}).get("permissible_values", {})
    return ModuleSource(
        name=root.name,
        spec=spec,
        tables=tables,
        events=events,
        workflows=flows,
        record_types=frozenset(_record_types(schema) | set(flows)),
        relations=frozenset(str(r) for r in relations),
        problems=tuple(problems),
    )
