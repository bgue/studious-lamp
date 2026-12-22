"""``ModuleSource`` to ``KitModule``: the shape, the names, then rules C1 to C8.

The rules are ``docs/build-spec/module-kit.md`` section 3. Nothing stops at the first problem: a
wrong value is reported with its key and left out, and the rest is still checked.
"""

from __future__ import annotations

import keyword
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, cast, get_args

from pydantic import BaseModel

from tl_schema.kit.ir import (
    ChildIR,
    ColumnIR,
    ColumnKind,
    CommandIR,
    Convert,
    EventIR,
    FilterIR,
    Hidden,
    HookName,
    InputIR,
    InputKind,
    KitModule,
    LinkIR,
    ListIR,
    Op,
    RecordIR,
    RowOp,
    Scalar,
    Source,
    Term,
    Value,
)
from tl_schema.kit.load import Class, KitSpecError, ModuleSource, Slot, Workflow, line

#: The same set as ``tl_core.modules.GENERIC_COMMANDS`` (a test holds them equal).
LINK_LIFE = ("AcceptLink", "DeclineLink", "RepinLink", "VerifyLink", "FlagLink", "RetractLink")
GENERIC_COMMANDS = frozenset(
    {
        "UpdateRecord",
        "VoidRecord",
        "SetPsetValues",
        "TransitionWorkflow",
        "AddLink",
        "SuggestLink",
        "AttachFile",
        *LINK_LIFE,
    }
)

IMPLICIT = ("record_id", "at", "feed_policy")  # C1: the engine's
TABLE_OWN = ("id", "scope", "last_seq")  # C1: the kit's
ENVELOPE = ("key", "title", "description", "status", "created_at", "updated_at", "version")
#: Fields every command model already has.
COMMAND_FIELDS = (
    "actor",
    "source",
    "scope",
    "correlation_id",
    "causation_id",
    "idempotency_key",
    "intent",
    "expected_version",
)
#: A command model's own attributes, which no field may shadow: pydantic's, and the validators of
#: ``tl_core``'s ``Command`` (a test holds these equal).
MODEL_NAMES = frozenset(dir(BaseModel)) | {"check_scope", "check_idempotency_key"}
#: Names an annotation of ``_kit.py`` uses: a field of the same name would hide it in the class.
ANNOTATION_NAMES = frozenset(
    "str int bool dict Line Block RecordId AwareTime Literal Any Field KitCommand".split()
)
#: Keys whose value may be null.
NULLABLE = ("const", "default")
#: Names ``_kit.py`` imports or defines, so no command may take one.
FILE_NAMES = frozenset(
    "Any Literal Field AwareTime KitCommand Line Block RecordId ChildIR ColumnIR CommandIR EventIR "
    "FilterIR Hidden InputIR KitModule LinkIR ListIR RecordIR RowOp Term Value KIT MODELS".split()
)
DATE_PATTERN = "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
NAME = re.compile(r"[a-z][a-z0-9_]*")
SLUG = re.compile(r"[a-z][a-z0-9-]*")
COMMAND_NAME = re.compile(r"[A-Z][A-Za-z0-9]*")
DELEGATION = re.compile(r"eligible|excluded:[a-z_]+")
TERM_OPS = ("ne", "lt", "lte", "gt", "gte", "null", "not_null")


def _taken(name: str) -> bool:
    return name.startswith("model_") or name in MODEL_NAMES | ANNOTATION_NAMES


#: The sources a hiding column may take, by the record's kind of ``hidden``. A source that is not
#: named here is refused, a new one included.
HIDING_SOURCES: dict[str, tuple[Source, ...]] = {
    "with_record": ("payload", "change", "item", "stream"),
    "own_class": ("payload", "change", "item", "const"),
}
_ALLOWED = {
    "with_record": "a payload field, change.<field>, an item field or the stream of another record",
    "own_class": "a payload field, change.<field>, an item field or a class written as const",
}


def hiding_refusal(
    kind: str, value: Value, *, update: bool, kept: bool, classes: tuple[str, ...]
) -> str:
    """Why ``value`` may not fill a hiding column; ``""`` when it may. ``kept``: the update's
    ``keep_if_null`` names the column. ``classes``: the column's list in the schema, if any."""
    takes = f"takes only {_ALLOWED[kind]}, with no default or conversion"
    if value.source not in HIDING_SOURCES[kind] or value.default is not None or value.convert:
        return takes
    if value.source == "item" and not value.name:
        return takes
    if value.source == "const":
        listed = not classes or value.const in classes
        return "" if value.const is not None and listed else takes
    never_null = value.source == "stream" or (value.source == "payload" and value.required)
    if update and not never_null and not kept:
        return "an update takes a required field, or keep_if_null names the column"
    return ""


def snake_case(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


class _Report:
    def __init__(self, problems: tuple[str, ...]) -> None:
        self.lines = list(problems)

    def __call__(self, path: str, what: str) -> None:
        self.lines.append(line(path, what))

    # --- shape: each answers an empty value after reporting a wrong one -------------------------

    def mapping(self, value: Any, path: str) -> dict[str, Any]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            self(path, "must be a map")
            return {}
        found: dict[str, Any] = {}
        for key, item in cast("dict[Any, Any]", value).items():
            if isinstance(key, str):
                found[key] = item
            else:
                self(path, f"key {key!r} is not text")
        return found

    def entries(self, value: Any, path: str) -> dict[str, Any]:
        """A map of named entries, without those that have no value (each reported)."""
        found = self.mapping(value, path)
        for key, item in found.items():
            if item is None:
                self(f"{path}.{key}", "has no value")
        return {key: item for key, item in found.items() if item is not None}

    def keys(
        self, value: Any, path: str, known: tuple[str, ...], required: tuple[str, ...] = ()
    ) -> dict[str, Any]:
        found = self.mapping(value, path)
        prefix = f"{path}." if path else ""
        for key, item in found.items():
            if key not in known:
                self(prefix + key, "unknown key")
            elif item is None and key not in NULLABLE:
                self(prefix + key, "has no value")
        if isinstance(value, dict):
            for key in required:
                if key not in found:
                    self(prefix + key, "missing required key")
        return found

    def text(self, value: Any, path: str) -> str:
        if value is None:
            return ""
        if not isinstance(value, str) or not value:
            self(path, "must be text")
            return ""
        return value

    def flag(self, value: Any, path: str) -> bool:
        if value is None:
            return False
        if not isinstance(value, bool):
            self(path, "must be true or false")
            return False
        return value

    def texts(self, value: Any, path: str) -> tuple[str, ...]:
        if value is None:
            return ()
        if not isinstance(value, list):
            self(path, "must be a list")
            return ()
        items = cast("list[Any]", value)
        found = tuple(v for v in items if isinstance(v, str) and v)
        if len(found) != len(items):
            self(path, "must hold only text")
        if len(set(found)) != len(found):
            self(path, "names a value twice")
        return found

    def field_name(self, value: str, path: str) -> bool:
        """A name that can be a field of a generated command model."""
        if not self.name(value, path):
            return False
        if _taken(value):
            self(path, f"'{value}' is taken by the generated model")
        return True

    def name(self, value: str, path: str) -> bool:
        if NAME.fullmatch(value) is None or keyword.iskeyword(value):
            self(path, f"{value!r} is not a name (lower-case letters, digits, _)")
            return False
        return True


@dataclass
class _Record:
    """What a record is before its columns are compiled."""

    name: str
    raw: dict[str, Any]
    cls: Class
    hidden: Hidden
    workflow: Workflow | None

    def slot(self, column: str) -> Slot | None:
        return next((s for s in self.cls.slots if s.column == column), None)

    @property
    def states(self) -> tuple[str, ...]:
        return self.workflow.states if self.workflow else ()


class _Compiler:
    def __init__(self, source: ModuleSource) -> None:
        self.source = source
        self.err = _Report(source.problems)
        self.tables = {c.table: c for c in source.tables.values()}
        self.records: dict[str, _Record] = {}
        self.record_names: tuple[str, ...] = ()
        #: (table, column) -> whether each op that fills it does so from the actor
        self.filled: dict[tuple[str, str], list[bool]] = {}
        self.events: tuple[str, ...] = ()

    # --- records, first half --------------------------------------------------------------------

    def bases(self, value: Any) -> None:
        self.record_names = tuple(self.err.mapping(value, "records"))
        if not self.record_names and value is not None:
            self.err("records", "declares no record")
        for name, raw in self.err.entries(value, "records").items():
            path = f"records.{name}"
            spec = self.err.keys(
                raw,
                path,
                (
                    "noun",
                    "plural",
                    "slug",
                    "view_word",
                    "agent_read",
                    "hidden",
                    "closed",
                    "while_open",
                    "columns",
                    "filters",
                    "lists",
                    "detail",
                    "children",
                    "export",
                    "export_word",
                ),
                ("noun", "hidden"),
            )
            cls = self.source.tables.get(name)
            if cls is None:
                self.err(path, f"no current-state class '{name}' in the module")
                continue
            if not cls.record_type or not cls.view:
                self.err(path, f"class '{name}' needs exactly one type in tl:record_types")
                continue
            flows = self.source.workflows.get(cls.record_type, ())
            if len(flows) > 1:
                self.err(path, f"more than one workflow for '{cls.record_type}'")
            record = _Record(name, spec, cls, Hidden(kind="open"), flows[0] if flows else None)
            record.hidden = self.hidden(record, spec.get("hidden"), f"{path}.hidden")
            self.records[name] = record
        for name, record in self.records.items():
            self.root(record, f"records.{name}.hidden")

    def hidden(self, record: _Record, value: Any, path: str) -> Hidden:
        spec = self.err.keys(value, path, ("own_class", "with_record", "root", "open"))
        kinds = [k for k in ("own_class", "with_record", "open") if k in spec]
        if value is not None and (len(kinds) != 1 or ("root" in spec and kinds != ["with_record"])):
            self.err(path, "must be one of own_class, with_record (with or without root), open")
        if len(kinds) != 1:
            return Hidden(kind="open")
        kind = kinds[0]
        if kind == "open":
            return Hidden(kind="open", reason=self.err.text(spec["open"], f"{path}.open"))
        column = self.err.text(spec[kind], f"{path}.{kind}")
        if column and record.slot(column) is None:
            self.err(f"{path}.{kind}", f"no column '{column}' in {record.cls.table}")
        root = self.err.text(spec.get("root"), f"{path}.root")
        if kind == "own_class":
            return Hidden(kind="own_class", column=column)
        return Hidden(kind="with_record", column=column, root=root)

    def root(self, record: _Record, path: str) -> None:
        root = record.hidden.root
        if not root:
            return
        target = self.records.get(root)
        if target is None:
            if root not in self.record_names:
                self.err(f"{path}.root", f"no record '{root}'")
        elif target.hidden.kind != "own_class":
            self.err(f"{path}.root", f"record '{root}' is not hidden by own_class")
        slot = record.slot(record.hidden.column)
        if slot is not None and not slot.required:
            self.err(f"{path}.with_record", f"column '{slot.column}' must be required with root")

    # --- events -----------------------------------------------------------------------------------

    def event(self, event_type: str, value: Any) -> EventIR | None:
        path = f"events.{event_type}"
        cls = self.source.events.get(event_type)
        if cls is None:
            self.err(path, f"no event class for '{event_type}' in the module")
            return None
        policy = ""
        for slot in cls.slots:
            if slot.name == "feed_policy":
                if slot.equals_string is None:
                    self.err(path, "slot feed_policy needs an equals_string")
                policy = slot.equals_string or ""
        entries: list[tuple[str, Any]] = (
            [(f"{path}[{i}]", v) for i, v in enumerate(cast("list[Any]", value))]
            if isinstance(value, list)
            else [(path, value)]
        )
        if not entries:
            self.err(path, "has no operation")
        ops: list[RowOp] = []
        read: set[str] = set()
        unused: set[str] = set()
        custom = False
        tables: tuple[str, ...] = ()
        fields = {s.name: s for s in cls.slots}
        sound = True  # field accounting only when every entry could be read
        for where, raw in entries:
            spec = self.err.keys(
                raw,
                where,
                (
                    "insert",
                    "update",
                    "delete_rows",
                    "insert_rows",
                    "rows",
                    "key",
                    "set",
                    "add",
                    "keep_if_null",
                    "if_present",
                    "custom",
                    "tables",
                    "unused",
                ),
            )
            for name in self.err.texts(spec.get("unused"), f"{where}.unused"):
                if name in IMPLICIT:
                    self.err(f"{where}.unused", f"'{name}' is the engine's")
                elif name not in fields:
                    self.err(f"{where}.unused", f"no payload field '{name}'")
                unused.add(name)
            kinds = [k for k in get_args(Op) if k in spec]
            if spec.get("custom") is not None:
                custom = True
                if not self.err.flag(spec["custom"], f"{where}.custom"):
                    self.err(f"{where}.custom", "is only ever true")
                for key in (*kinds, "rows", "key", "set", "add", "keep_if_null", "if_present"):
                    if key in spec:
                        self.err(f"{where}.{key}", "does not stand beside custom")
                if len(entries) > 1:
                    self.err(where, "a custom event has one entry")
                tables = self.err.texts(spec.get("tables"), f"{where}.tables")
                for table in tables:
                    if table not in self.tables:
                        self.err(f"{where}.tables", f"no table '{table}' in the module")
                continue
            if "tables" in spec:
                self.err(f"{where}.tables", "stands only beside custom: true")
            if len(kinds) != 1:
                self.err(where, "needs one of insert, update, delete_rows, insert_rows or custom")
                sound = False
                continue
            op = self.op(cast("Op", kinds[0]), spec, where, fields, read)
            if op is None:
                sound = False
            else:
                ops.append(op)
        if sound and not custom:
            for name in fields:
                if name not in read and name not in unused and name not in IMPLICIT:
                    self.err(path, f"payload field '{name}' is not kept and not under unused")
        return EventIR(
            event_type=event_type,
            ops=() if custom else tuple(ops),
            custom=custom,
            tables=tables,
            feed_policy=policy,
        )

    def target_table(self, kind: Op, spec: dict[str, Any], path: str) -> Class | None:
        where = f"{path}.{kind}"
        name = self.err.text(spec[kind], where)
        if not name:
            return None
        if kind in ("insert", "update"):
            record = self.records.get(name)
            if record is None and name not in self.record_names:
                self.err(where, f"no record '{name}'")
            return None if record is None else record.cls
        cls = self.tables.get(name)
        if cls is None:
            self.err(where, f"no table '{name}' in the module")
        return cls

    def op(
        self,
        kind: Op,
        spec: dict[str, Any],
        path: str,
        fields: Mapping[str, Slot],
        read: set[str],
    ) -> RowOp | None:
        allowed = {
            "insert": ("key", "set"),
            "update": ("key", "set", "add", "keep_if_null", "if_present"),
            "delete_rows": ("key",),
            "insert_rows": ("rows", "set"),
        }[kind]
        for word in ("rows", "key", "set", "add", "keep_if_null", "if_present"):
            if word in spec and word not in allowed:
                self.err(f"{path}.{word}", f"is not taken by {kind}")
        rows = ""
        if kind == "insert_rows":
            if "rows" not in spec:
                self.err(f"{path}.rows", "missing required key")
            rows = self.err.text(spec.get("rows"), f"{path}.rows")
            if rows and rows not in fields:
                self.err(f"{path}.rows", f"no payload field '{rows}'")
            read.add(rows)
        table = self.target_table(kind, spec, path)
        if table is None:
            # the table is unknown; its sources still count, so there is one line, not many
            for value in self.err.entries(spec.get("set"), f"{path}.set").values():
                self.value(value, f"{path}.set", fields, read, kind, None)
            return None
        columns = {s.column: s for s in table.slots}

        def column_of(name: str, where: str) -> Slot | None:
            slot = columns.get(name)
            if slot is None:
                self.err(where, f"no column '{name}' in {table.table}")
            return slot

        explicit: dict[str, Value] = {}
        named: set[str] = set()
        named.update(self.err.mapping(spec.get("set"), f"{path}.set"))
        for name, raw in self.err.entries(spec.get("set"), f"{path}.set").items():
            where = f"{path}.set.{name}"
            column = column_of(name, where)
            owned = ("scope", "last_seq") if kind == "insert_rows" else TABLE_OWN
            if name in owned:
                self.err(where, f"'{name}' is set by the kit")
            value = self.value(raw, where, fields, read, kind, column)
            if value is not None and column is not None and name not in owned:
                explicit[name] = value

        key: tuple[tuple[str, Value], ...] = ()
        row_id = Value(source="stream")
        raw_key = spec.get("key")
        if kind == "delete_rows":
            if "key" not in spec:
                self.err(f"{path}.key", "missing required key")
            parts: list[tuple[str, Value]] = []
            for name, raw in self.err.entries(raw_key, f"{path}.key").items():
                column = column_of(name, f"{path}.key.{name}")
                value = self.value(raw, f"{path}.key.{name}", fields, read, kind, column)
                if value is not None:
                    parts.append((name, value))
            key = tuple(parts)
            if raw_key is not None and not parts:
                self.err(f"{path}.key", "must name at least one column")
        elif raw_key is not None:
            if "id" not in columns:
                self.err(f"{path}.key", f"no column 'id' in {table.table}")
            row_id = self.value(raw_key, f"{path}.key", fields, read, kind, None) or row_id
        if kind == "update":
            key = (("id", row_id),)

        sets: list[tuple[str, Value]] = []
        if kind in ("insert", "update"):
            for slot in table.slots:
                field = fields.get(slot.column)
                if slot.column in TABLE_OWN or slot.column in IMPLICIT or field is None:
                    continue
                if slot.column in named:
                    continue
                read.add(field.name)
                convert: Convert | None = None
                if field.kind == "json" and slot.column.endswith("_json"):
                    convert = "json"
                sets.append(
                    (
                        slot.column,
                        Value(
                            source="payload",
                            name=field.name,
                            required=field.required,
                            convert=convert,
                        ),
                    )
                )
        if kind == "update":
            sets += list(explicit.items())
        elif kind == "insert":
            copied = dict(sets) | explicit
            sets = [("id", row_id)] if "id" in columns else []
            if "scope" in columns:
                sets.append(("scope", Value(source="scope")))
            sets += [(s.column, copied[s.column]) for s in table.slots if s.column in copied]
        elif kind == "insert_rows":
            if "scope" in columns:
                explicit["scope"] = Value(source="scope")
            sets = [(s.column, explicit[s.column]) for s in table.slots if s.column in explicit]

        add: list[tuple[str, int]] = []
        for name, step in self.err.entries(spec.get("add"), f"{path}.add").items():
            where = f"{path}.add.{name}"
            column_of(name, where)
            if name in named or name in dict(sets):
                self.err(where, f"'{name}' is also set by this update")
            if name in TABLE_OWN:
                self.err(where, f"'{name}' is set by the kit")
            if not isinstance(step, int) or isinstance(step, bool):
                self.err(where, "must be a whole number")
            else:
                add.append((name, step))
        kept: dict[str, tuple[str, ...]] = {}
        for key_name in ("keep_if_null", "if_present"):
            kept[key_name] = self.err.texts(spec.get(key_name), f"{path}.{key_name}")
            for name in kept[key_name]:
                if name not in dict(sets) and name not in named:
                    self.err(f"{path}.{key_name}", f"'{name}' is not set by this update")

        if kind in ("insert", "insert_rows"):
            sourced = {name for name, _ in sets} | named
            for slot in table.slots:
                own = TABLE_OWN if kind == "insert" else ("scope", "last_seq")
                if slot.required and slot.column not in own and slot.column not in sourced:
                    missing = f"required column '{slot.column}' of {table.table} has no source"
                    self.err(path, missing)
        for name, value in sets:
            from_actor = value.source == "actor" and value.convert is None
            self.filled.setdefault((table.table, name), []).append(from_actor)
        return RowOp(
            op=kind,
            table=table.table,
            key=key,
            set=tuple(sets),
            add=tuple(add),
            keep_if_null=kept["keep_if_null"],
            if_present=kept["if_present"],
            rows=rows,
        )

    def value(
        self,
        raw: Any,
        path: str,
        fields: Mapping[str, Slot],
        read: set[str],
        kind: Op,
        column: Slot | None,
    ) -> Value | None:
        """One source of the grammar; marks the payload field it reads."""
        default: Scalar = None
        convert: Convert | None = None
        if isinstance(raw, dict):
            spec = self.err.keys(raw, path, ("const", "from", "default", "convert"))
            if "const" in spec:
                if len(spec) > 1:
                    self.err(path, "const stands alone")
                if not isinstance(spec["const"], Scalar):
                    self.err(f"{path}.const", "must be a single value")
                    return None
                return Value(source="const", const=spec["const"])
            if "from" not in spec:
                self.err(path, "needs const or from")
                return None
            if isinstance(spec.get("default"), Scalar):
                default = spec.get("default")
            else:
                self.err(f"{path}.default", "must be a single value")
            if spec.get("convert") in get_args(Convert):
                convert = spec["convert"]
            elif "convert" in spec:
                self.err(f"{path}.convert", f"no conversion '{spec['convert']}'")
            raw = spec["from"]
        if not isinstance(raw, str):
            self.err(path, "must be a source")
            return None
        source, dot, name = raw.partition(".")
        if (
            source not in get_args(Source)
            or source == "const"
            or (bool(dot) != (source in ("payload", "change", "item")) and raw != "item")
            or (dot and not name)
        ):
            self.err(path, f"no source '{raw}'")
            return None
        if source in ("item", "position") and kind != "insert_rows":
            self.err(path, f"'{source}' is only for insert_rows")
        required = False
        if source == "payload":
            field = fields.get(name)
            if name in IMPLICIT:
                self.err(path, f"'{name}' is the engine's")
            elif field is None:
                self.err(path, f"no payload field '{name}'")
                return None
            else:
                required = field.required
                read.add(name)
                if (
                    convert is None
                    and field.kind == "json"
                    and column is not None
                    and column.column.endswith("_json")
                ):
                    convert = "json"
        elif source == "change":
            if "changes" not in fields:
                self.err(path, "the payload has no field 'changes'")
            read.add("changes")
        return Value(
            source=cast("Source", source),
            name=name,
            required=required,
            default=default,
            convert=convert,
        )

    # --- records, second half ---------------------------------------------------------------------

    def column(
        self,
        cls: Class,
        states: tuple[str, ...],
        name: str,
        label: str,
        spec: Mapping[str, Any],
        path: str,
    ) -> ColumnIR | None:
        ways = [k for k in ("column", "envelope", "ref_key", "ref_title") if k in spec]
        if len(ways) > 1:
            self.err(path, "takes one of column, envelope, ref_key, ref_title")
            return None
        way = ways[0] if ways else ""
        target = self.err.text(spec.get(way), f"{path}.{way}") if way else name
        if not target:
            return None
        envelope = way == "envelope"
        if not way and name in ("key", "state", "title", "created_at", "updated_at"):
            envelope, target = True, "status" if name == "state" else name
        if envelope:
            if target not in ENVELOPE:
                self.err(path, f"no envelope column '{target}'")
                return None
            kinds: dict[str, ColumnKind] = {
                "status": "state",
                "created_at": "datetime",
                "updated_at": "datetime",
                "version": "int",
            }
            return ColumnIR(name, label, "envelope", target, kinds.get(target, "text"))
        slot = next((s for s in cls.slots if s.column == target), None)
        if slot is None:
            self.err(path, f"no column '{target}' in {cls.table}")
            return None
        if way in ("ref_key", "ref_title"):
            return ColumnIR(name, label, way, target)
        if slot.is_id:
            self.err(path, f"'{target}' is an id: show it through ref_key or ref_title")
            return None
        by_kind: dict[str, ColumnKind] = {
            "enum": "enum",
            "integer": "int",
            "decimal": "decimal",
            "float": "decimal",
            "double": "decimal",
            "boolean": "bool",
            "datetime": "datetime",
        }
        kind: ColumnKind = by_kind.get(slot.kind, "text")
        fills = self.filled.get((cls.table, target))
        if kind == "text" and slot.pattern == DATE_PATTERN:
            kind = "date"
        elif kind == "text" and fills and all(fills):
            kind = "actor"
        return ColumnIR(name, label, "typed", target, kind)

    def term_column(
        self, record: _Record, columns: Mapping[str, ColumnIR], name: str, path: str
    ) -> ColumnIR | None:
        """The column a term, a filter or an order names: a declared one, else one of the table."""
        found = columns.get(name)
        if found is None:
            declared = record.raw.get("columns")
            if isinstance(declared, dict) and name in declared:
                return None  # declared and already refused
            if name in ENVELOPE or name == "state":
                target = "status" if name == "state" else name
                return ColumnIR(
                    name, name, "envelope", target, "state" if target == "status" else "text"
                )
            if record.slot(name) is not None:
                return ColumnIR(name, name, "typed", name)
            self.err(path, f"no column '{name}'")
            return None
        if found.source not in ("envelope", "typed"):
            self.err(path, f"'{name}' is a reference and cannot be compared")
            return None
        return found

    def term_values(self, record: _Record, column: ColumnIR, values: list[Any], path: str) -> None:
        if column.kind == "state" and record.workflow:
            for value in values:
                if value not in record.states:
                    self.err(path, f"no state '{value}'")

    def terms(
        self, record: _Record, columns: Mapping[str, ColumnIR], value: Any, path: str
    ) -> tuple[Term, ...]:
        if value is None:
            return ()
        if not isinstance(value, list):
            self.err(path, "must be a list of terms")
            return ()
        found: list[Term] = []
        for index, raw in enumerate(cast("list[Any]", value)):
            where = f"{path}[{index}]"
            if not isinstance(raw, dict) or len(cast("dict[Any, Any]", raw)) != 1:
                self.err(where, "a term names one column")
                continue
            ((name, test),) = cast("dict[Any, Any]", raw).items()
            column = self.term_column(record, columns, str(name), where)
            op = "eq"
            if isinstance(test, list):
                op, values = "in", cast("list[Any]", test)
            elif isinstance(test, dict):
                pairs = list(cast("dict[Any, Any]", test).items())
                # YAML reads a bare ``null`` key as None
                op = "null" if pairs and pairs[0][0] is None else str(pairs[0][0]) if pairs else ""
                if len(pairs) != 1 or op not in TERM_OPS:
                    self.err(where, f"a test is one of {', '.join(TERM_OPS)}")
                    continue
                values = [pairs[0][1]]
            else:
                values = [test]
            today = False
            if op in ("null", "not_null"):
                if values != [True]:
                    self.err(where, f"write {op}: true")
                values = []
            elif values == ["today"] and op != "in":
                today, values = True, []
            elif not values or "today" in values:
                self.err(where, "'today' and empty lists are not values of a list")
                continue
            if not all(isinstance(v, str | int | float) for v in values):
                self.err(where, "a value is text, a number or true or false")
                continue
            if column is None:
                continue
            self.term_values(record, column, values, where)
            found.append(
                Term(
                    source="envelope" if column.source == "envelope" else "typed",
                    column=column.column,
                    op=cast("Any", op),
                    values=tuple(values),
                    today=today,
                )
            )
        return tuple(found)

    def record(self, record: _Record) -> RecordIR:
        path = f"records.{record.name}"
        spec = record.raw
        err = self.err
        columns: dict[str, ColumnIR] = {}
        for name, raw in err.entries(spec.get("columns"), f"{path}.columns").items():
            where = f"{path}.columns.{name}"
            entry = err.keys(
                raw, where, ("label", "column", "envelope", "ref_key", "ref_title"), ("label",)
            )
            label = err.text(entry.get("label"), f"{where}.label")
            if err.name(name, where):
                made = self.column(record.cls, record.states, name, label, entry, where)
                if made is not None:
                    columns[name] = made
        raw_columns = spec.get("columns")
        declared = (
            tuple(cast("dict[str, Any]", raw_columns)) if isinstance(raw_columns, dict) else ()
        )

        def names(value: Any, where: str) -> tuple[str, ...]:
            found = err.texts(value, where)
            for name in found:
                if name not in declared:
                    err(where, f"no column '{name}'")
            return found

        def order(value: Any, where: str) -> tuple[tuple[str, Any], ...]:
            found: list[tuple[str, Any]] = []
            for entry in err.texts(value, where):
                name = entry.removeprefix("-")
                if name != "key" and name not in declared:
                    err(where, f"no column '{name}'")
                found.append((name, "desc" if entry.startswith("-") else "asc"))
            return tuple(found)

        filters: list[FilterIR] = []
        for name, raw in err.entries(spec.get("filters"), f"{path}.filters").items():
            where = f"{path}.filters.{name}"
            if not err.name(name, where):
                continue
            if raw == "choice":
                column = columns.get(name)
                if column is None:
                    if name not in declared:
                        err(where, f"no column '{name}'")
                    continue
                if column.source == "ref_key":
                    term = Term(source="typed", column=column.column, op="eq")
                    filters.append(FilterIR(name, column.label, "ref", (term,)))
                    continue
                if column.source not in ("envelope", "typed"):
                    err(where, f"'{name}' is a reference and cannot be compared")
                    continue
                slot = record.slot(column.column) if column.source == "typed" else None
                choices = slot.choices if slot else ()
                if column.kind == "state":
                    choices = record.states
                    if not choices:
                        err(where, "the record has no workflow")
                term = Term(
                    source="envelope" if column.source == "envelope" else "typed",
                    column=column.column,
                    op="eq",
                )
                filters.append(FilterIR(name, column.label, "choice", (term,), choices))
            elif isinstance(raw, dict):
                entry = err.keys(raw, where, ("label", "when"), ("label", "when"))
                label = err.text(entry.get("label"), f"{where}.label")
                terms = self.terms(record, columns, entry.get("when"), f"{where}.when")
                filters.append(FilterIR(name, label, "flag", terms))
            else:
                err(where, "is 'choice' or {label, when}")

        lists: list[ListIR] = []
        raw_lists = err.mapping(spec.get("lists"), f"{path}.lists")
        for name, raw in err.entries(spec.get("lists"), f"{path}.lists").items():
            where = f"{path}.lists.{name}"
            err.name(name, where)
            entry = err.keys(
                raw, where, ("label", "columns", "drop", "where", "order"), ("label", "columns")
            )
            shown = names(entry.get("columns"), f"{where}.columns")
            drop = err.texts(entry.get("drop"), f"{where}.drop")
            for column_name in drop:
                if "columns" in entry and column_name not in shown:
                    err(f"{where}.drop", f"'{column_name}' is not a column of the list")
            made = ListIR(
                name=name,
                label=err.text(entry.get("label"), f"{where}.label"),
                columns=shown,
                drop=drop,
                where=self.terms(record, columns, entry.get("where"), f"{where}.where"),
            )
            if entry.get("order"):
                made = replace(made, order=order(entry["order"], f"{where}.order"))
            lists.append(made)

        slug = err.text(spec.get("slug"), f"{path}.slug")
        view_word = err.text(spec.get("view_word"), f"{path}.view_word")
        if slug:
            if SLUG.fullmatch(slug) is None:
                err(f"{path}.slug", f"'{slug}' is not a slug (lower-case letters, digits, -)")
            if "view_word" not in spec:
                err(f"{path}.view_word", "missing required key (the record has a slug)")
            if "all" not in raw_lists:
                err(f"{path}.lists.all", "missing required key (the record has a slug)")
        platform = "names a platform word; use a word of the module, or user"
        if view_word == "company":  # the API refuses everyone on it
            err(f"{path}.view_word", platform)
        export = err.text(spec.get("export"), f"{path}.export") or "all"
        if export not in ("all", "cli", "none"):
            err(f"{path}.export", "is all, cli or none")
            export = "all"
        export_word = err.text(spec.get("export_word"), f"{path}.export_word")
        if export_word and not slug:
            err(f"{path}.export_word", "needs a slug")
        elif export_word and export == "none":
            err(f"{path}.export_word", "there is no export to guard")
        elif export_word in ("company", "admin"):  # the doors would not read it alike
            err(f"{path}.export_word", platform)
        closed = err.texts(spec.get("closed"), f"{path}.closed")
        for state in closed:
            if state not in record.states:
                err(f"{path}.closed", f"no state '{state}'")
        while_open: set[str] = set()
        for name in err.texts(spec.get("while_open"), f"{path}.while_open"):
            if name == "link_life":
                while_open.update(LINK_LIFE)
            elif name in GENERIC_COMMANDS:
                while_open.add(name)
            else:
                err(f"{path}.while_open", f"no generic command '{name}'")
        noun = err.text(spec.get("noun"), f"{path}.noun")
        raw_detail = spec.get("detail")
        sections: tuple[tuple[str, tuple[str, ...]], ...] = ()
        if raw_detail is None:
            detail = tuple(columns)
        elif isinstance(raw_detail, dict):
            sections = tuple(
                (title, names(listed, f"{path}.detail.{title}"))
                for title, listed in err.entries(raw_detail, f"{path}.detail").items()
            )
            detail = tuple(name for _, listed in sections for name in listed)
            for title, listed in sections:
                if not title.strip() or not listed:
                    err(f"{path}.detail.{title}", "is a section with no title or no column")
            if len(set(detail)) != len(detail):
                err(f"{path}.detail", "shows a column in two sections")
        else:
            detail = names(raw_detail, f"{path}.detail")
        return RecordIR(
            name=record.name,
            record_type=record.cls.record_type,
            table=record.cls.table,
            view=record.cls.view,
            noun=noun,
            plural=err.text(spec.get("plural"), f"{path}.plural") or f"{noun}s",
            hidden=record.hidden,
            slug=slug,
            view_word=view_word,
            agent_read=err.flag(spec.get("agent_read"), f"{path}.agent_read"),
            states=record.states,
            closed=closed,
            while_open=tuple(sorted(while_open)),
            columns=tuple(columns.values()),
            filters=tuple(filters),
            lists=tuple(lists),
            detail=detail,
            sections=sections,
            children=self.children(record, path),
            export=cast("Any", export),
            export_word=export_word,
        )

    def children(self, record: _Record, path: str) -> tuple[ChildIR, ...]:
        err = self.err
        found: list[ChildIR] = []
        raw_children = err.entries(record.raw.get("children"), f"{path}.children")
        for name, raw in raw_children.items():
            where = f"{path}.children.{name}"
            err.name(name, where)
            entry = err.keys(
                raw,
                where,
                ("label", "record", "table", "by", "columns", "order"),
                ("label", "by", "columns", "order"),
            )
            label = err.text(entry.get("label"), f"{where}.label")
            of_record = err.text(entry.get("record"), f"{where}.record")
            of_table = err.text(entry.get("table"), f"{where}.table")
            if ("record" in entry) == ("table" in entry):
                err(where, "needs one of record, table")
                continue
            cls: Class | None = None
            if of_record:
                target = self.records.get(of_record)
                if target is None and of_record not in self.record_names:
                    err(f"{where}.record", f"no record '{of_record}'")
                cls = target.cls if target else None
            elif of_table:
                cls = self.tables.get(of_table)
                if cls is None:
                    err(f"{where}.table", f"no table '{of_table}' in the module")
                elif cls.record_type:  # its rows would be read past the viewer's filter
                    err(f"{where}.table", f"'{cls.name}' is a record: use record")
                    continue
            if cls is None:
                continue
            table_columns = {s.column for s in cls.slots}
            parent = err.text(entry.get("by"), f"{where}.by")
            if parent and parent not in table_columns:
                err(f"{where}.by", f"no column '{parent}' in {cls.table}")
            columns: list[ColumnIR] = []
            for column_name, text in err.entries(entry.get("columns"), f"{where}.columns").items():
                at = f"{where}.columns.{column_name}"
                if not of_record and column_name not in table_columns:
                    err(at, f"no column '{column_name}' in {cls.table}")
                    continue
                way: dict[str, Any] = {}
                if not of_record:
                    way = {"column": column_name}
                made = self.column(cls, (), column_name, err.text(text, at), way, at)
                if made is not None:
                    columns.append(made)
            order = err.texts(entry.get("order"), f"{where}.order")
            for column_name in order:
                if column_name not in table_columns and not (of_record and column_name == "key"):
                    err(f"{where}.order", f"no column '{column_name}' in {cls.table}")
            found.append(
                ChildIR(
                    name=name,
                    label=label,
                    table=cls.table,
                    parent_column=parent,
                    columns=tuple(columns),
                    order=order,
                    record=of_record,
                )
            )
        return tuple(found)

    # --- who may read what a record shows or holds ------------------------------------------------

    def closed_children(self, records: list[RecordIR]) -> None:
        """A child list shows rows under the parent's words: none may be a register that is closed
        to someone who reads the parent."""
        by_name = {r.name: r for r in records}
        for record in records:
            for child in record.children:
                of = by_name.get(child.record)
                if not record.slug or of is None or not of.slug:
                    continue
                if of.view_word != record.view_word or (record.agent_read and not of.agent_read):
                    self.err(
                        f"records.{record.name}.children.{child.name}",
                        f"'{of.name}' is a register closed to people or agents who read "
                        f"'{record.name}'",
                    )

    def hiding_columns(self, records: list[RecordIR], events: list[EventIR]) -> None:
        """The column that hides a record has a source (every declared insert for ``with_record``,
        some write for ``own_class``: an unset class is the open one), takes only what
        ``hiding_refusal`` allows, and never names the row itself."""
        for record in records:
            column = record.hidden.column
            if not column:  # open, or a column already refused
                continue
            kind = record.hidden.kind
            path = f"records.{record.name}.hidden.{kind}"
            slot = self.records[record.name].slot(column)
            ops = [(e.event_type, op) for e in events for op in e.ops if op.table == record.table]
            for event_type, op in ops:
                if column in dict(op.add):
                    self.err(path, f"{event_type} adds to column '{column}'")
                value = dict(op.set).get(column)
                if value is None:
                    continue
                row_id = dict(op.key if op.op == "update" else op.set).get("id")
                if kind == "with_record" and value == row_id:
                    self.err(path, f"column '{column}' is the row's own id in {event_type}")
                    continue
                refusal = hiding_refusal(
                    kind,
                    value,
                    update=op.op == "update",
                    kept=column in op.keep_if_null,
                    classes=slot.choices if slot else (),
                )
                if refusal:
                    self.err(path, f"column '{column}' in {event_type}: {refusal}")
            written = [op for _, op in ops if op.op in ("insert", "insert_rows")]
            if kind == "with_record":
                if not all(column in dict(op.set) for op in written):
                    self.err(path, f"an insert of {record.name} gives column '{column}' no source")
            else:
                custom = any(e.custom and record.table in e.tables for e in events)
                if not custom and not any(column in dict(op.set) for _, op in ops):
                    self.err(path, f"nothing writes column '{column}', so no record has a class")

    def other_streams(self, records: list[RecordIR], events: list[EventIR]) -> None:
        """A record with its own class is written only by events of its own stream: the history
        of another record's stream is read by everyone who reads that record."""
        classed = {r.table: r for r in records if r.hidden.kind == "own_class"}
        for event in events:
            for op in event.ops:
                record = classed.get(op.table)
                if record is None or op.op == "delete_rows":
                    continue
                row_id = dict(op.key if op.op == "update" else op.set).get("id")
                if op.op == "insert_rows" or (row_id is not None and row_id.source != "stream"):
                    self.err(
                        f"events.{event.event_type}",
                        f"'{record.name}' has a class of its own and is written here from another "
                        "record's stream, whose history every reader of that record sees",
                    )

    # --- commands ---------------------------------------------------------------------------------

    def command(self, name: str, value: Any, delegation: str) -> CommandIR | None:
        path = f"commands.{name}"
        err = self.err
        if COMMAND_NAME.fullmatch(name) is None or name in FILE_NAMES or keyword.iskeyword(name):
            err(path, f"'{name}' is not a command name")
        spec = err.keys(
            value,
            path,
            (
                "create",
                "act",
                "custom",
                "word",
                "label",
                "doc",
                "inputs",
                "move",
                "from",
                "event",
                "computed",
                "title",
                "links",
                "hooks",
                "delegation",
                "propose_tool",
                "confirm",
                "target",
            ),
            ("word", "label", "doc"),
        )
        kinds = [k for k in ("create", "act", "custom") if k in spec]
        if len(kinds) != 1:
            err(path, "needs one of create, act, custom")
            return None
        kind = kinds[0]
        refused = {
            "create": ("move", "from", "target"),
            "act": ("title", "links"),
            "custom": ("move", "computed", "title", "links", "hooks"),
        }[kind]
        for key in refused:
            if key in spec:
                err(f"{path}.{key}", f"is not taken by a {kind} command")
                del spec[key]
        record_name = err.text(spec[kind], f"{path}.{kind}")
        record = self.records.get(record_name)
        if record is None:
            if record_name and record_name not in self.record_names:
                err(f"{path}.{kind}", f"no record '{record_name}'")
            return None

        event = err.text(spec.get("event"), f"{path}.event")
        if "event" not in spec and kind != "custom":
            err(f"{path}.event", "missing required key")
        payload_class = self.source.events.get(event)
        if event and payload_class is None:
            err(f"{path}.event", f"no event '{event}' in the module")
        elif event and event not in self.events:
            err(f"{path}.event", f"event '{event}' has no entry under events")
        fields = {s.name: s for s in payload_class.slots} if payload_class else {}

        hooks = err.texts(spec.get("hooks"), f"{path}.hooks")
        for hook in hooks:
            if hook not in get_args(HookName):
                err(f"{path}.hooks", f"no hook '{hook}'")
        computed = err.texts(spec.get("computed"), f"{path}.computed")
        for field in computed:
            if field in IMPLICIT and field != "at":
                err(f"{path}.computed", f"'{field}' is the engine's")
            elif payload_class and field not in fields:
                err(f"{path}.computed", f"no payload field '{field}'")
        if computed and "prepare" not in hooks:
            err(f"{path}.computed", "needs the prepare hook")

        inputs: list[InputIR] = []
        raw_inputs = err.mapping(spec.get("inputs"), f"{path}.inputs")
        for input_name, raw in err.entries(spec.get("inputs"), f"{path}.inputs").items():
            made = self.input(input_name, raw, f"{path}.inputs.{input_name}", record, fields)
            if made is not None:
                inputs.append(made)

        target = err.text(spec.get("target"), f"{path}.target")
        if kind == "act" and not target:
            target = snake_case(record.name)
        if target:
            err.field_name(target, f"{path}.target")
            if target in raw_inputs or target in COMMAND_FIELDS:
                err(f"{path}.target", f"'{target}' is already a field of the command")

        states, transitions = self.moves(record, kind, spec, path)

        title = err.text(spec.get("title"), f"{path}.title")
        if kind == "create":
            if not title and "title" in raw_inputs:
                title = "title"
            if title:
                made = next((i for i in inputs if i.name == title), None)
                if title not in raw_inputs:
                    err(f"{path}.title", f"no input '{title}'")
                elif made and made.kind not in ("line", "text"):
                    err(f"{path}.title", f"input '{title}' is not text")
            elif "prepare" not in hooks:
                err(path, "a create needs a title input or the prepare hook")

        links: list[LinkIR] = []
        raw_links = spec.get("links")
        if raw_links is not None and not isinstance(raw_links, list):
            err(f"{path}.links", "must be a list")
            raw_links = None
        for index, raw in enumerate(cast("list[Any]", raw_links or [])):
            where = f"{path}.links[{index}]"
            pairs = list(cast("dict[Any, Any]", raw).items()) if isinstance(raw, dict) else []
            if len(pairs) != 1:
                err(where, "is {relation: input}")
                continue
            relation, to = str(pairs[0][0]), str(pairs[0][1])
            if relation not in self.source.relations:
                err(where, f"no relation '{relation}'")
            end = next((i for i in inputs if i.name == to), None)
            if to not in raw_inputs:
                err(where, f"no input '{to}'")
            elif end and end.kind != "record":
                err(where, f"input '{to}' is not a record")
            links.append(LinkIR(relation=relation, to=to))

        payload: tuple[str, ...] = ()
        if payload_class and kind != "custom":
            payload = tuple(
                s.name
                for s in payload_class.slots
                if s.name in raw_inputs and s.name not in computed and s.name not in IMPLICIT
            )
            for slot in payload_class.slots:
                if (
                    slot.required
                    and slot.name not in IMPLICIT
                    and slot.name not in computed
                    and slot.name not in raw_inputs
                ):
                    err(path, f"required event field '{slot.name}' is no input and not computed")
            for slot in payload_class.slots:
                copied = next((i for i in inputs if i.name == slot.name), None)
                if slot.required and slot.name in payload and copied and not copied.required:
                    err(
                        f"{path}.inputs.{slot.name}",
                        "is optional but the event field it fills is required",
                    )
            ends = {link.to for link in links}
            for input_name in raw_inputs:
                read = input_name in (*payload, title, *ends) or _taken(input_name)
                if not hooks and not read:
                    err(
                        f"{path}.inputs.{input_name}",
                        "is not copied, the title, a link's end or read by a hook",
                    )

        mark = err.text(spec.get("delegation"), f"{path}.delegation") or delegation
        if "delegation" in spec and DELEGATION.fullmatch(mark) is None:
            err(f"{path}.delegation", "is 'eligible' or 'excluded:<reason>'")
        return CommandIR(
            name=name,
            kind=cast("Any", kind),
            record=record.name,
            word=err.text(spec.get("word"), f"{path}.word"),
            label=err.text(spec.get("label"), f"{path}.label"),
            doc=err.text(spec.get("doc"), f"{path}.doc"),
            inputs=tuple(inputs),
            target=target,
            states=states,
            transitions=transitions,
            event=event,
            payload=payload,
            computed=computed,
            title=title,
            links=tuple(links),
            hooks=cast("tuple[HookName, ...]", hooks),
            delegation=mark,
            propose_tool=err.text(spec.get("propose_tool"), f"{path}.propose_tool"),
            confirm=err.text(spec.get("confirm"), f"{path}.confirm"),
        )

    def moves(
        self, record: _Record, kind: str, spec: Mapping[str, Any], path: str
    ) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...]]:
        """C4: the states an act takes and the (state, transition) pairs it runs."""
        err = self.err
        flow = record.workflow
        written = err.texts(spec.get("from"), f"{path}.from")
        for state in written:
            if state not in record.states:
                err(f"{path}.from", f"no state '{state}'")
        if kind == "act" and flow and spec.get("from") == []:
            err(f"{path}.from", "names no state")
        if kind == "act" and flow is None:
            err(
                f"{path}.act",
                f"record '{record.name}': the record has no states, so no act is ever allowed",
            )
            return written, ()
        move = spec.get("move")
        if move is None:
            if kind == "act" and flow and "from" not in spec:
                err(f"{path}.from", "missing required key (no move names the states)")
            return written, ()
        if flow is None:
            err(f"{path}.move", f"record '{record.name}' has no workflow")
            return written, ()
        if isinstance(move, str):
            if move not in flow.transitions:
                err(f"{path}.move", f"no transition '{move}'")
                return written, ()
            takes = flow.transitions[move]
            states = written or takes
            for state in states:
                if state in record.states and state not in takes:
                    err(f"{path}.from", f"transition '{move}' does not take state '{state}'")
            return states, tuple((s, move) for s in states)
        pairs: list[tuple[str, str]] = []
        if "from" not in spec:
            err(f"{path}.from", "missing required key (move is a map)")
        for state, transition in err.entries(move, f"{path}.move").items():
            where = f"{path}.move.{state}"
            if state not in record.states:
                err(where, f"no state '{state}'")
            elif written and state not in written:
                err(where, f"state '{state}' is not in from")
            if not isinstance(transition, str) or transition not in flow.transitions:
                err(where, f"no transition '{transition}'")
            else:
                if state in record.states and state not in flow.transitions[transition]:
                    err(where, f"transition '{transition}' does not take state '{state}'")
                pairs.append((state, transition))
        return written, tuple(pairs)

    def input(
        self, name: str, value: Any, path: str, record: _Record, fields: Mapping[str, Slot]
    ) -> InputIR | None:
        """C5."""
        err = self.err
        if name in COMMAND_FIELDS:
            err(path, f"'{name}' is already a field of every command")
        elif not err.field_name(name, path):
            return None
        spec = err.keys(
            value,
            path,
            (
                "label",
                "max",
                "pattern",
                "choices",
                "record",
                "in",
                "required",
                "kind",
                "help",
            ),
            ("label",),
        )
        column = record.slot(name)
        typed = [s for s in (fields.get(name), column) if s is not None]
        choices = err.texts(spec.get("choices"), f"{path}.choices")
        types: tuple[str, ...] = ()
        if "record" in spec:
            raw = spec["record"]
            types = err.texts([raw] if isinstance(raw, str) else raw, f"{path}.record")
            if not types:
                err(f"{path}.record", "names no record type")
            for record_type in types:
                if record_type not in self.source.record_types:
                    err(f"{path}.record", f"no record type '{record_type}'")

        derived: InputKind = "line"
        for slot in typed:
            by_kind: dict[str, InputKind] = {
                "datetime": "datetime",
                "integer": "int",
                "boolean": "bool",
                "decimal": "decimal",
                "float": "decimal",
                "double": "decimal",
                "json": "json",
                "enum": "choice",
            }
            found = by_kind.get(slot.kind) or ("date" if slot.pattern == DATE_PATTERN else None)
            if found:
                derived = found
                break
        if "record" in spec:
            derived = "record"
        elif "choices" in spec:
            derived = "choice"
        kind: InputKind = derived
        written = err.text(spec.get("kind"), f"{path}.kind")
        if written:
            if written not in get_args(InputKind):
                err(f"{path}.kind", f"no kind '{written}'")
            elif ("record" in spec and written != "record") or (
                "choices" in spec and written != "choice"
            ):
                err(f"{path}.kind", f"is '{derived}' here")
            elif written == "record" and "record" not in spec:
                err(f"{path}.record", "missing required key (the kind is record)")
            else:
                kind = cast("InputKind", written)
        if kind == "choice" and not choices:
            choices = next((s.choices for s in typed if s.choices), ())
            if not choices:
                err(f"{path}.choices", "missing required key (the kind is choice)")

        states = err.texts(spec.get("in"), f"{path}.in")
        if "in" in spec:
            if kind != "record":
                err(f"{path}.in", "is only for a record input")
            else:
                for state in states:
                    for record_type in types:
                        flows = self.source.workflows.get(record_type, ())
                        if not any(state in f.states for f in flows):
                            err(f"{path}.in", f"no state '{state}' of '{record_type}'")

        maximum: int | None = None
        pattern = err.text(spec.get("pattern"), f"{path}.pattern")
        if kind in ("line", "text"):
            raw_max = spec.get("max")
            if raw_max is not None:
                if isinstance(raw_max, int) and not isinstance(raw_max, bool) and raw_max >= 1:
                    maximum = raw_max
                else:
                    err(f"{path}.max", "must be a whole number from 1")
            elif column is not None:
                match = re.fullmatch(r"\^(?:\.|\[\\s\\S\])\{1,([0-9]+)\}\$", column.pattern)
                maximum = int(match.group(1)) if match else None
            if maximum is None and raw_max is None:
                err(f"{path}.max", "missing required key (no column pattern gives a length)")
            if pattern:
                try:
                    re.compile(pattern)
                except re.error:
                    err(f"{path}.pattern", "is not a regular expression")
        else:
            for key in ("max", "pattern"):
                if key in spec:
                    err(f"{path}.{key}", "is only for line and text inputs")
            pattern = ""
        return InputIR(
            name=name,
            label=err.text(spec.get("label"), f"{path}.label"),
            kind=kind,
            required=err.flag(spec.get("required"), f"{path}.required"),
            max_length=maximum,
            pattern=pattern,
            choices=choices if kind == "choice" else (),
            record_types=types,
            record_states=states,
            help=err.text(spec.get("help"), f"{path}.help"),
        )

    # --- the module -------------------------------------------------------------------------------

    def run(self) -> KitModule:
        err = self.err
        source = self.source
        spec = err.keys(
            source.spec,
            "",
            ("kit", "module", "delegation", "projector", "records", "events", "commands"),
            ("kit", "module", "records", "events", "commands"),
        )
        if not isinstance(source.spec, dict):
            err("", "must be a map")
            raise KitSpecError(err.lines)
        if "kit" in spec and spec["kit"] != 1:
            err("kit", "must be 1")
        if "module" in spec and spec["module"] != source.name:
            err("module", f"must be '{source.name}', the directory it is in")
        delegation = err.text(spec.get("delegation"), "delegation") or "excluded:act"
        if DELEGATION.fullmatch(delegation) is None:
            err("delegation", "is 'eligible' or 'excluded:<reason>'")

        self.bases(spec.get("records"))
        raw_events = err.mapping(spec.get("events"), "events")
        self.events = tuple(raw_events)
        events = [self.event(name, value) for name, value in raw_events.items()]
        records = [self.record(r) for r in self.records.values()]
        slugs: set[str] = set()
        for record in records:
            if record.slug and record.slug in slugs:
                err(f"records.{record.name}.slug", f"slug '{record.slug}' is used twice")
            slugs.add(record.slug)
        made = [e for e in events if e is not None]
        self.closed_children(records)
        self.hiding_columns(records, made)
        self.other_streams(records, made)
        commands = [
            self.command(name, value, delegation)
            for name, value in err.entries(spec.get("commands"), "commands").items()
        ]

        first = self.record_names[0] if self.record_names else ""
        projector = err.text(spec.get("projector"), "projector")
        projector = projector or f"{source.name}_{snake_case(first)}"
        if first:
            err.name(projector, "projector")
        if err.lines:
            raise KitSpecError(err.lines)
        return KitModule(
            name=source.name,
            projector=projector,
            records=tuple(records),
            events=tuple(e for e in events if e is not None),
            commands=tuple(c for c in commands if c is not None),
        )


def compile_kit(source: ModuleSource) -> KitModule:
    """The module as data; ``KitSpecError`` with every problem."""
    return _Compiler(source).run()
