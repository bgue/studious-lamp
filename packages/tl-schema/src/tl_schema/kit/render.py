"""``KitModule`` to the text of ``_kit.py``.

The code is written compactly, with no trailing commas but the one a tuple of one needs, and
``ruff format`` lays it out: the result is what an editor would leave.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Any, cast

from tl_schema.kit import ir
from tl_schema.kit.ir import CommandIR, InputIR, KitModule

REPO = Path(__file__).resolve().parents[5]
DATE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
DECIMAL_PATTERN = r"^-?[0-9]{1,12}(\.[0-9]{1,6})?$"


def _value(value: object, used: set[str]) -> str:
    """Python source of an IR value; records the IR class names it needs."""
    if isinstance(value, tuple):
        items = [_value(v, used) for v in cast("tuple[object, ...]", value)]
        return f"({items[0]},)" if len(items) == 1 else f"({', '.join(items)})"
    if type(value).__module__ == ir.__name__:
        return _dataclass(value, used)
    return repr(value)


def _dataclass(value: Any, used: set[str]) -> str:
    name = type(value).__name__
    used.add(name)
    args: list[str] = []
    for field in fields(value):
        item = getattr(value, field.name)
        if field.default is not MISSING and item == field.default:
            continue
        if isinstance(value, CommandIR) and field.name == "doc":
            args.append(f'doc={value.name}.__doc__ or ""')
        else:
            args.append(f"{field.name}={_value(item, used)}")
    return f"{name}({', '.join(args)})"


def _annotation(item: InputIR, used: set[str]) -> str:
    """``name: type`` with its ``Field(...)`` for one input."""
    constraints: list[str] = []
    match item.kind:
        case "line":
            kind = "Line"
        case "text":
            kind = "Block"
        case "record":
            kind = "RecordId"
        case "datetime":
            kind = "AwareTime"
        case "choice":
            used.add("Literal")
            kind = f"Literal[{', '.join(repr(c) for c in item.choices)}]"
        case "date" | "decimal":
            kind = "str"
            pattern = DATE_PATTERN if item.kind == "date" else DECIMAL_PATTERN
            constraints.append(f"pattern={_raw(pattern)}")
        case "json":
            used.add("Any")
            kind = "dict[str, Any]"
        case _:
            kind = item.kind
    used.add(kind)
    if item.kind in ("line", "text"):
        constraints.append("min_length=1")
        if item.max_length is not None:
            constraints.append(f"max_length={item.max_length}")
        if item.pattern:
            constraints.append(f"pattern={_raw(item.pattern)}")
    if not item.required:
        kind = f"{kind} | None"
        if constraints:
            constraints.insert(0, "default=None")
    if constraints:
        used.add("Field")
        return f"{item.name}: {kind} = Field({', '.join(constraints)})"
    return f"{item.name}: {kind}" if item.required else f"{item.name}: {kind} = None"


def _raw(pattern: str) -> str:
    """A raw string literal when one can say it, else the ordinary form."""
    if '"' not in pattern and not pattern.endswith("\\") and pattern.isprintable():
        return f'r"{pattern}"'
    return repr(pattern)


def _docstring(doc: str) -> str:
    text = doc.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    if text.endswith('"'):
        text = text[:-1] + '\\"'
    first, *rest = text.split("\n")
    body = "\n".join([first, *(f"    {line}" if line.strip() else "" for line in rest)])
    return f'    """{body}"""'


def _model(command: CommandIR, used: set[str]) -> str:
    used.add("KitCommand")
    lines: list[str] = []
    if command.target:
        used.update(("RecordId", "Field"))
        lines.append(f"{command.target}: RecordId")
        lines.append("expected_version: int | None = Field(default=None, ge=1)")
    lines += [_annotation(item, used) for item in command.inputs]
    body = "\n".join(f"    {line}" for line in lines)
    text = f"class {command.name}(KitCommand):\n{_docstring(command.doc)}\n"
    return text + (f"\n{body}\n" if lines else "")


def _source(kit: KitModule) -> str:
    used: set[str] = set()
    models = [_model(command, used) for command in kit.commands]
    ir_names: set[str] = set()
    value = _dataclass(kit, ir_names)

    source = f'"""Generated from schema/modules/{kit.name}/kit.yaml by `just gen`.'
    header = f'{source} Do not edit by hand."""'
    if len(header) > 100:  # ruff E501; a module name of 20 characters
        header = f'{source}\nDo not edit by hand."""'
    head = [
        header,
        "",
        "from __future__ import annotations",
        "",
    ]
    typing = [name for name in ("Any", "Literal") if name in used]
    if typing:
        head += [f"from typing import {', '.join(typing)}", ""]
    if "Field" in used:
        head.append("from pydantic import Field")
    kit_fields = [n for n in ("AwareTime", "Block", "KitCommand", "Line", "RecordId") if n in used]
    if kit_fields:
        head.append(f"from tl_core.kit.fields import {', '.join(kit_fields)}")
    head.append(f"from tl_schema.kit.ir import ({', '.join(sorted(ir_names))})")

    names = [command.name for command in kit.commands]
    listed = f"({names[0]},)" if len(names) == 1 else f"({', '.join(names)})"
    parts = ["\n".join(head), *models, f"KIT = {value}\n\nMODELS = {listed}\n"]
    if not models:  # no class follows the imports: the import sorter wants one blank line
        return "\n\n".join(parts)
    return "\n\n\n".join(parts)


def render(kit: KitModule) -> str:
    """The file text after ``ruff format``, with the repository's settings."""
    target = REPO / "packages" / "tl-modules" / kit.name / "src" / f"tl_mod_{kit.name}" / "_kit.py"
    done = subprocess.run(
        [sys.executable, "-m", "ruff", "format", "--stdin-filename", str(target), "-"],
        input=_source(kit).encode("utf-8"),
        capture_output=True,
        cwd=REPO,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(f"ruff format failed for {kit.name}: {done.stderr.decode()}")
    return done.stdout.decode("utf-8")
