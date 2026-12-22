"""Fake arguments for the layout-lint sweep (P2-TOOLS-T6).

``fake(cls, kind)`` builds an instance of any pydantic model or dataclass from its type hints, in
one of four kinds that stand for the row shapes a screen meets:

- ``full``: every field filled, every list two entries long;
- ``minimal``: required fields only (short words), optional fields none, lists empty;
- ``empty``: identity fields (number, title, name) kept, other texts blank, numbers zero, optional
  fields none, lists empty;
- ``hidden``: what the viewer's class filter leaves of a record: every text blank (the sweep
  checks that the builder does not crash; it does not lint the page).

``builder_calls(name)`` makes the calls the sweep runs for one page builder (``module.function``):
each of the four kinds, in plain and in technical display. Arguments come from the builder's own
type hints; ``OVERRIDES`` names the ones a type cannot say (a ``kind`` word), and ``EXCLUDED`` the
functions called ``*_page`` that do not return a ``Page``. A builder whose arguments have no fake
fails the sweep by name: a new screen adds its type to ``_value`` or an override here.
"""

from __future__ import annotations

import ast
import dataclasses
import enum
import importlib
import sys
import types
import typing
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, get_args, get_origin, get_type_hints

from pydantic import BaseModel

KINDS = ("full", "minimal", "empty", "hidden")
_WORDS = ("Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel")
_NOW = datetime(2026, 11, 2, 9, 30, tzinfo=UTC)


IDENTITY_FIELDS = frozenset(
    {"id", "number", "code", "title", "name", "subject", "display_name", "state", "status", "kind"}
)
_NUMBER_PARTS = ("hours", "quantity", "percent", "amount", "qty")
_DATE_SUFFIXES = ("_on", "_at", "_date", "_by_date")
_DATE_NAMES = frozenset({"date", "since", "due", "needed_by", "need_by", "start", "finish"})


class _Ctx:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.n = 0

    def word(self, name: str) -> str:
        self.n += 1
        if name in IDENTITY_FIELDS and self.kind in ("minimal", "empty"):
            return _WORDS[self.n % len(_WORDS)]
        if name == "delivery" and self.kind == "minimal":
            return "Courier"  # never the word an id happens to get from the cycle
        if any(part in name for part in _NUMBER_PARTS):
            return "2.5" if self.kind in ("full", "minimal") else ""
        if name in _DATE_NAMES or name.endswith(_DATE_SUFFIXES):
            return "2026-11-02" if self.kind != "hidden" else ""
        if self.kind == "full":
            return f"{_WORDS[self.n % len(_WORDS)]} {name.replace('_', ' ')}"
        if self.kind == "minimal":
            return _WORDS[self.n % len(_WORDS)]
        return ""


def _value(tp: Any, name: str, ctx: _Ctx, depth: int) -> Any:  # noqa: PLR0911, PLR0912
    origin = get_origin(tp)
    args = get_args(tp)
    if tp is Any or tp is object:
        return None if ctx.kind != "full" else ctx.word(name)
    if origin in (typing.Union, types.UnionType):
        inner = [a for a in args if a is not type(None)]
        if type(None) in args and ctx.kind != "full":
            return None
        return _value(inner[0], name, ctx, depth)
    if origin is Literal:
        return args[0]
    if origin is typing.Annotated:
        return _value(args[0], name, ctx, depth)
    if origin in (list, Sequence, set, frozenset, tuple, typing.Sequence):
        if ctx.kind != "full" or depth > 3:
            return origin() if origin in (list, set, frozenset, tuple) else []
        if origin is tuple and args and args[-1] is not Ellipsis:
            return tuple(_value(a, name, ctx, depth + 1) for a in args)
        item = args[0] if args else str
        out = [_value(item, name, ctx, depth + 1) for _ in range(2)]
        return tuple(out) if origin is tuple else out
    if origin in (dict, Mapping):
        if ctx.kind != "full" or len(args) != 2:
            return {}
        if args[1] is Any:  # a free-form row: the keys a violation or a field list reads
            return {
                "segment": "area", "message": ctx.word("message"), "level": "error",
                "cost_code": "C-100", "amount": "2.5",
            }  # fmt: skip
        return {ctx.word("key"): _value(args[1], name, ctx, depth + 1)}
    if tp is str:
        return ctx.word(name)
    if tp is bool:
        return ctx.kind == "full"
    if tp is int:
        return 2 if ctx.kind == "full" else 0
    if tp is float:
        return 2.5 if ctx.kind == "full" else 0.0
    if tp is Decimal:
        return Decimal("2.5") if ctx.kind == "full" else Decimal(0)
    if tp is datetime:
        return _NOW
    if tp is date:
        return _NOW.date()
    if tp is time:
        return _NOW.timetz()
    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        return list(tp)[0]
    if isinstance(tp, type) and (issubclass(tp, BaseModel) or dataclasses.is_dataclass(tp)):
        return fake(tp, ctx.kind, _ctx=ctx, _depth=depth + 1)
    raise TypeError(f"no fake for {tp!r} ({name})")


def fake(cls: type, kind: str = "full", *, _ctx: _Ctx | None = None, _depth: int = 0) -> Any:
    """An instance of ``cls`` (pydantic model or dataclass) in one of ``KINDS``."""
    if kind not in KINDS:
        raise ValueError(kind)
    ctx = _ctx or _Ctx(kind)
    if issubclass(cls, BaseModel):
        names = list(cls.model_fields)
        hints = {name: field.annotation for name, field in cls.model_fields.items()}
    else:
        hints = get_type_hints(
            cls, globalns=_namespace(sys.modules[cls.__module__]), include_extras=True
        )
        names = [f.name for f in dataclasses.fields(cls) if f.init]
    values = {name: _value(hints[name], name, ctx, _depth) for name in names}
    return cls(**values)


SRC = Path(__file__).resolve().parents[2] / "src" / "tl_tui"

# Functions named ``*_page`` that are not Page builders, with the reason.
EXCLUDED: dict[str, str] = {
    "scaffold_text.register_page": "returns table rows and a summary line, not a Page",
}

# Arguments a type cannot say: builder -> parameter -> value for a kind.
OVERRIDES: dict[str, dict[str, Callable[[str], Any]]] = {}
# Builders that take a free-form row, not a typed one: the calls are written out.
CUSTOM: dict[str, Callable[[], list[tuple[str, bool, Callable[[], Any]]]]] = {}


def _integration_calls() -> list[tuple[str, bool, Callable[[], Any]]]:
    from tl_testkit.tui import rows_integration as rows
    from tl_tui.integration_text import detail_page

    samples = {
        "apps": rows.app, "endpoints": rows.endpoint, "rules": rows.rule, "actions": rows.action,
        "enrichers": rows.enricher, "invocations": rows.invocation,
        "deliveries": rows.delivery, "enrichments": rows.enrichment,
    }  # fmt: skip
    calls: list[tuple[str, bool, Callable[[], Any]]] = []
    for kind, make in samples.items():
        for technical in (False, True):
            calls.append(
                (
                    f"{kind}/{'technical' if technical else 'plain'}",
                    technical,
                    lambda kind=kind, make=make, technical=technical: detail_page(
                        kind, make(), technical=technical
                    ),
                )
            )
    return calls


CUSTOM["integration_text.detail_page"] = _integration_calls


def _typed_calls(
    make: Callable[[str, bool], Any],
) -> Callable[[], list[tuple[str, bool, Callable[[], Any]]]]:
    def calls() -> list[tuple[str, bool, Callable[[], Any]]]:
        return [
            (
                f"{kind}/{'technical' if technical else 'plain'}",
                technical,
                lambda kind=kind, technical=technical: make(kind, technical),
            )
            for technical in (False, True)
            for kind in KINDS
        ]

    return calls


def _rows_page(kind: str, technical: bool) -> Any:
    from tl_tui.details import DetailRow, rows_page

    rows = [fake(DetailRow, kind) for _ in range(2 if kind == "full" else 1)]
    return rows_page(rows, identity="P123-X-0001 · Title", state="Open", technical=technical)


def _source_page(kind: str, technical: bool) -> Any:
    from tl_mod_correspondence.views import RegisterLineView
    from tl_tui.widgets.correspondence_screen import CorrespondenceScreen

    return CorrespondenceScreen._source_page(fake(RegisterLineView, kind))  # noqa: SLF001


def _kit_page(kind: str, technical: bool) -> Any:
    from tl_core.kit.reads import KitDetail
    from tl_core.kit.registry import find_register
    from tl_tui import kit_ui
    from tl_tui.display import Labels

    register = find_register("scaffolds")
    assert register is not None
    words = {"key": "P123-SCF-0001", "subject": "Scaffold at unit 4", "state": "In Use"}
    filled = {"date": "2026-11-02", "actor": "user:uma", "int": 2, "enum": "green"}

    def row(columns: Any, held: bool) -> dict[str, Any]:
        return {
            c.name: words.get(c.name, filled.get(c.kind, f"Alpha {c.name}") if held else None)
            for c in columns
        }

    held = kind == "full"
    children = {
        child.name: [row(child.columns, held) for _ in range(4 if held else 0)]
        for child in register.record.children
    }
    detail = KitDetail(row={**row(register.record.columns, held), "version": 1}, children=children)
    return kit_ui.page(register, detail, Labels(), technical=technical, panel=True)


# Page builders outside ``*_text.py``, swept by name.
OUTSIDE: dict[str, Callable[[], list[tuple[str, bool, Callable[[], Any]]]]] = {
    "details.rows_page": _typed_calls(_rows_page),
    "correspondence_screen._source_page": _typed_calls(_source_page),
    "kit_ui.page": _typed_calls(_kit_page),
}
CUSTOM.update(OUTSIDE)

# Functions outside ``*_text.py`` that return a Page or a panel and are not swept, with the reason.
OUTSIDE_EXCLUDED: dict[str, str] = {
    "work_order_backlog._read": "widget method that only calls wo_page",
    "record_page.page": "the base's hook: the subclass builds its page with a builder swept above",
    "punch_log.page": "RecordPage hook that only calls punch_page",
    "permit_log.page": "RecordPage hook that only calls permit_page",
    "inspection_log.page": "RecordPage hook that only calls inspection_page",
    "iwp_register.page": "RecordPage hook that only calls iwp_page",
    "requisition_register.page": "RecordPage hook that only calls req_page",
    "register_page.page": "returns kit_ui.page, which OUTSIDE sweeps as kit_ui.page",
    "item_library._projects_unread": "wraps item_page's page with a note, no text of its own",
}


def discover_outside() -> list[str]:
    """Every function or method outside ``*_text.py`` annotated ``-> Page`` (``module.name``).
    ``panel_text`` widget methods (one per log screen) are not listed: each calls a builder swept
    above, except movement's, which is recorded in the report."""
    found: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if path.name.endswith("_text.py"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module = path.parent.name if path.name == "__init__.py" else path.stem
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            if node.returns is not None and ast.unparse(node.returns) == "Page":
                found.append(f"{module}.{node.name}")
    return sorted(set(found))


def discover() -> list[str]:
    """Every top-level ``def *_page`` in ``tl_tui/*_text.py`` as ``module.function``."""
    found: list[str] = []
    for path in sorted(SRC.glob("*_text.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found.extend(
            f"{path.stem}.{node.name}"
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name.endswith("_page")
        )
    return found


def _namespace(module: Any) -> dict[str, Any]:
    """The module's globals plus the imports it makes only for type checking."""
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    space: dict[str, Any] = dict(vars(module))
    for node in tree.body:
        if isinstance(node, ast.If) and ast.unparse(node.test) == "TYPE_CHECKING":
            exec(compile(ast.Module(node.body, []), module.__file__, "exec"), space)  # noqa: S102
    return space


def builder_calls(name: str) -> list[tuple[str, bool, Callable[[], Any]]]:
    """``(label, technical, call)`` for each kind in plain and technical display."""
    if name in CUSTOM:
        return CUSTOM[name]()
    mod_name, func_name = name.split(".")
    module = importlib.import_module(f"tl_tui.{mod_name}")
    func = getattr(module, func_name)
    import inspect

    hints = get_type_hints(func, globalns=_namespace(module))
    params = inspect.signature(func).parameters
    calls: list[tuple[str, bool, Callable[[], Any]]] = []
    for technical in (False, True):
        for kind in KINDS:

            def call(kind: str = kind, technical: bool = technical) -> Any:
                ctx = _Ctx(kind)
                args: dict[str, Any] = {}
                for pname, param in params.items():
                    if pname in OVERRIDES.get(name, {}):
                        args[pname] = OVERRIDES[name][pname](kind)
                    elif pname == "technical":
                        args[pname] = technical
                    elif pname == "panel":
                        args[pname] = True
                    elif param.default is inspect.Parameter.empty:
                        args[pname] = _value(hints[pname], pname, ctx, 0)
                return func(**args)

            calls.append((f"{kind}/{'technical' if technical else 'plain'}", technical, call))
    return calls
