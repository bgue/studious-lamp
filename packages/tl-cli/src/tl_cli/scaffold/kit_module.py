"""``tl new module <name> --kit``: a working module of one record and three commands (create,
start, close) on the module kit, and what its author still adds by hand elsewhere."""

from __future__ import annotations

import keyword
import re
from pathlib import Path

import yaml

from tl_cli.scaffold import kit_lines
from tl_cli.scaffold.engine import Plan, ScaffoldError, render
from tl_cli.scaffold.names import ModuleName, camel, snake

#: Names the files of the schema directory already take.
_FILE_NAMES = frozenset({"kit", "module", "events"})
#: A field or an input of a command model, which the record's input would shadow.
_FIELD_NAMES = frozenset(
    "actor source scope correlation_id causation_id idempotency_key intent expected_version".split()
)


def kit_command_names(module: ModuleName) -> frozenset[str]:
    return frozenset(f"{verb}{camel(module.name)}" for verb in ("Create", "Start", "Close"))


def _taken_classes(root: Path, module: str) -> set[str]:
    """Every class of the repository's schema files, outside the module being made."""
    found: set[str] = set()
    for path in (root / "schema").glob("**/*.yaml"):
        if path.parent.name == module or "fixtures" in path.parts:
            continue
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(document, dict):
            found.update(document.get("classes") or {})
    return found


def _type_codes(root: Path) -> set[str]:
    path = root / kit_lines.NUMBERING
    if not path.is_file():
        return set()
    return set(re.findall(r"type_code:\s*([A-Z]+)", path.read_text(encoding="utf-8")))


def plan_kit_module(module: ModuleName, root: Path) -> Plan:
    """The files of a new kit module, and the next steps with every line to add by hand."""
    name = module.name
    cls = camel(name)
    record = snake(cls)
    if name in _FILE_NAMES or name.startswith("model_") or record in _FIELD_NAMES:
        raise ScaffoldError(f"module name {name!r} is taken by the kit; choose another name")
    if keyword.iskeyword(name) or keyword.iskeyword(record):
        raise ScaffoldError(f"module name {name!r} is a Python keyword; choose another name")
    if {cls, f"{cls}CreatedPayload"} & _taken_classes(root, name):
        raise ScaffoldError(f"the schema already has a class {cls}; choose another name")
    noun = name.replace("_", " ")
    plural = f"{noun}s"
    values = {
        "name": name,
        "cls": cls,
        "snake": record,
        "noun": noun,
        "plural": plural,
        "title_plural": plural.capitalize(),
        "slug": f"{name.replace('_', '-')}s",
        "package": module.package,
        "distribution": module.distribution,
    }
    base = module.directory
    src = f"{base}/src/{module.package}"
    schema = f"schema/modules/{name}"
    workflow = f"schema/fixtures/workflows/{name}-{record.replace('_', '-')}.yaml"
    plan = Plan()
    for target, template in (
        (f"{base}/pyproject.toml", "pyproject.toml"),
        (f"{base}/README.md", "readme.md"),
        (f"{base}/AGENTS.md", "agents.md"),
        (f"{src}/__init__.py", "init.py"),
        (f"{src}/module.py", "module.py"),
        (f"{src}/testing.py", "testing.py"),
        (f"{base}/tests/test_conformance.py", "test_conformance.py"),
        (f"{schema}/module.yaml", "module.yaml"),
        (f"{schema}/{name}.yaml", "records.yaml"),
        (f"{schema}/events.yaml", "events.yaml"),
        (f"{schema}/kit.yaml", "kit.yaml"),
        (workflow, "workflow.yaml"),
        (f"docs/modules/{name}/README.md", "docs_readme.md"),
    ):
        plan.add(target, render(f"kit/{template}.tmpl", **values))
    plan.add(f"{src}/py.typed", "")

    record_type = f"{name}.{cls}"
    code = kit_lines.type_code(name, _type_codes(root))
    lines = [kit_lines.word_line(f"{name}.{verb}") for verb in ("view", "create", "start", "close")]
    lines += [kit_lines.exclusion_line(f"{verb}{cls}") for verb in ("Create", "Start", "Close")]
    lines.append(kit_lines.numbering_line(record_type, code))
    plan.next_steps = [
        f"the workflow is {workflow}: change its states there",
        f'add "{module.distribution}" to the dependencies of packages/tl-cli/pyproject.toml '
        f"and `{module.distribution} = {{ workspace = true }}` to [tool.uv.sources] of "
        "pyproject.toml",
        "uv lock && uv sync --all-packages   # the new package joins the workspace; commit uv.lock",
        "add each of these lines to the file named (the numbering row above the file's last row):",
        *lines,
        "just gen   # writes _kit.py, the tables and the event models; commit them",
        "uv run python -m tl_api.openapi   # adds the module's routes to "
        "docs/reference/openapi.json; a person reviews and commits that file",
        "just check",
        f"uv run pytest {base}/tests",
    ]
    return plan
