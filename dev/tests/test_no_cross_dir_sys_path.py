"""No test or conftest puts another directory on ``sys.path`` (P2-UX2-TH1, L-P2-I3-1).

A helper module that a test in another directory imports lives in ``packages/tl-testkit`` and is
imported as ``tl_testkit.<group>.<module>``. The gate keys and the tool runs follow imports; a path
inserted at run time hides them. A ``sys.path.insert`` or ``append`` in a ``test_*.py`` or
``conftest.py`` may name only the file's own directory (or one below it). The argument is read as a
path expression built from ``__file__``, ``Path(...)``, ``.parent``, ``.parents[n]``, ``/ "part"``,
``os.path.dirname`` and names assigned once in the same file; anything else cannot be checked and
fails too.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

_TEST_DIRS = (
    "packages/*/tests",
    "packages/tl-modules/*/tests",
    "tests",
    "dev/tests",
)

_UNKNOWN = "unknown"
# A symbolic path: ("file",) is __file__; ("dir", ups, parts) is the file's directory, `ups`
# levels up, then `parts` below that.
_Sym = tuple[object, ...]


def files_under_test_dirs(root: Path = REPO) -> list[Path]:
    """Every ``test_*.py`` and ``conftest.py`` under the test directories."""
    found: set[Path] = set()
    for pattern in _TEST_DIRS:
        for base in root.glob(pattern):
            for path in base.rglob("*.py"):
                if ".venv" in path.parts or "__pycache__" in path.parts:
                    continue
                if path.name.startswith("test_") or path.name == "conftest.py":
                    found.add(path)
    return sorted(found)


def _assignments(tree: ast.Module) -> dict[str, ast.expr | None]:
    """Name -> its value when the file assigns it once (None when it is assigned more than once or
    bound by a loop, a with, an import or a parameter)."""
    values: dict[str, ast.expr | None] = {}

    def bind(name: str, value: ast.expr | None) -> None:
        values[name] = None if name in values else value

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bind(target.id, node.value)
                else:
                    for sub in ast.walk(target):
                        if isinstance(sub, ast.Name):
                            bind(sub.id, None)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            bind(node.target.id, node.value)
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            for sub in ast.walk(node.target):
                if isinstance(sub, ast.Name):
                    bind(sub.id, None)
        elif isinstance(node, ast.arg):
            bind(node.arg, None)
    return values


def _eval(node: ast.expr, names: dict[str, ast.expr | None], seen: tuple[str, ...] = ()) -> _Sym:
    if isinstance(node, ast.Name):
        if node.id == "__file__":
            return ("file",)
        value = names.get(node.id)
        if value is None or node.id in seen:
            return (_UNKNOWN,)
        return _eval(value, names, (*seen, node.id))
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return ("str", node.value)
    if isinstance(node, ast.Call):
        func = node.func
        fname = ast.unparse(func)
        if fname in {"str", "Path", "pathlib.Path", "os.path.abspath", "os.path.realpath"}:
            if len(node.args) == 1 and not node.keywords:
                return _eval(node.args[0], names, seen)
        if fname == "os.path.dirname" and len(node.args) == 1:
            inner = _eval(node.args[0], names, seen)
            if inner == ("file",):
                return ("dir", 0, ())
            if inner[0] == "dir":
                return ("dir", int(inner[1]) + 1, ())  # type: ignore[call-overload]
        if isinstance(func, ast.Attribute) and not node.args and not node.keywords:
            if func.attr in {"resolve", "absolute"}:
                return _eval(func.value, names, seen)
        return (_UNKNOWN,)
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        inner = _eval(node.value, names, seen)
        if inner == ("file",):
            return ("dir", 0, ())
        if inner[0] == "dir":
            ups, parts = int(inner[1]), tuple(inner[2])  # type: ignore[call-overload,arg-type]
            return ("dir", ups + 1, ()) if not parts else ("dir", ups, parts[:-1])
        return (_UNKNOWN,)
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "parents"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, int)
    ):
        inner = _eval(node.value.value, names, seen)
        n = node.slice.value
        if inner == ("file",):
            return ("dir", n, ())
        if inner[0] == "dir" and not inner[2]:
            return ("dir", int(inner[1]) + 1 + n, ())  # type: ignore[call-overload]
        return (_UNKNOWN,)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = _eval(node.left, names, seen), _eval(node.right, names, seen)
        if left[0] == "dir" and right[0] == "str":
            parts = tuple(p for p in str(right[1]).split("/") if p)
            return ("dir", left[1], (*tuple(left[2]), *parts))  # type: ignore[arg-type]
        return (_UNKNOWN,)
    return (_UNKNOWN,)


def _other_widenings(tree: ast.Module) -> list[ast.AST]:
    """``sys.path[:0] = [...]``, ``sys.path += [...]`` and ``sys.path.extend(...)``: not readable as
    one path, so a test or conftest may not use them."""
    found: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                base = target.value if isinstance(target, ast.Subscript) else target
                if ast.unparse(base) == "sys.path":
                    found.append(node)
        elif isinstance(node, ast.AugAssign) and ast.unparse(node.target) == "sys.path":
            found.append(node)
        elif isinstance(node, ast.Call) and ast.unparse(node.func) in {
            "sys.path.extend",
            "sys.path.__iadd__",
        }:
            found.append(node)
    return found


def _path_calls(tree: ast.Module) -> list[ast.Call]:
    calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if ast.unparse(node.func) in {"sys.path.insert", "sys.path.append"}:
            calls.append(node)
    return calls


def problems_in(source: str) -> list[str]:
    """One line per ``sys.path`` insert or append in ``source`` that names a directory outside the
    file's own directory (or cannot be read as a path)."""
    tree = ast.parse(source)
    names = _assignments(tree)
    out = []
    for call in _path_calls(tree):
        arg = call.args[1] if call.func.attr == "insert" and len(call.args) == 2 else None  # type: ignore[attr-defined]
        if arg is None and call.func.attr == "append" and len(call.args) == 1:  # type: ignore[attr-defined]
            arg = call.args[0]
        if arg is None:
            out.append(f"line {call.lineno}: {ast.unparse(call)} (cannot be read)")
            continue
        sym = _eval(arg, names)
        if sym[0] != "dir":
            out.append(f"line {call.lineno}: {ast.unparse(call)} (cannot be read as a path)")
        elif sym[1] != 0:
            out.append(f"line {call.lineno}: {ast.unparse(call)} (outside the file's directory)")
    for node in _other_widenings(tree):
        out.append(
            f"line {node.lineno}: {ast.unparse(node)} (changes sys.path in a way not checked)"
        )  # type: ignore[attr-defined]
    return out


def test_no_test_or_conftest_puts_another_directory_on_sys_path() -> None:
    bad = []
    for path in files_under_test_dirs():
        for problem in problems_in(path.read_text()):
            bad.append(f"{path.relative_to(REPO)}: {problem}")
    assert not bad, (
        "a test or conftest puts another directory on sys.path; move the helper it imports into "
        "packages/tl-testkit (tl_testkit.<group>.<module>) and import it:\n" + "\n".join(bad)
    )


# --- the checker itself: what it lets through and what it refuses ---------------------------

_HEAD = "import os\nimport sys\nfrom pathlib import Path\n"


def test_the_checker_allows_the_files_own_directory() -> None:
    allowed = [
        "sys.path.insert(0, str(Path(__file__).parent))",
        "sys.path.insert(0, str(Path(__file__).resolve().parent))",
        "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))",
        "_HERE = Path(__file__).parent\nif str(_HERE) not in sys.path:\n"
        "    sys.path.insert(0, str(_HERE))",
        "sys.path.insert(0, str(Path(__file__).parent / 'fixtures'))",
        "HERE = Path(__file__).resolve().parent\nsys.path.append(str(HERE / 'golden'))",
    ]
    for body in allowed:
        assert problems_in(_HEAD + body + "\n") == [], body


def test_the_checker_refuses_another_directory() -> None:
    refused = [
        "sys.path.insert(0, str(Path(__file__).parents[1] / 'webhooks'))",
        "ROOT = Path(__file__).resolve().parents[2]\nsys.path.insert(0, str(ROOT / 'tests'))",
        "sys.path.insert(1, str(Path(__file__).resolve().parent.parent))",
        "_HERE = Path(__file__).parent\nfor p in (_HERE, _HERE.parents[1] / 'x'):\n"
        "    sys.path.insert(0, str(p))",
        "sys.path.append(os.path.dirname(os.path.dirname(__file__)))",
        "sys.path.insert(0, '/somewhere/else')",
        "sys.path[:0] = [str(Path(__file__).parent)]",
        "sys.path += [str(Path(__file__).parent)]",
        "sys.path.extend([str(Path(__file__).parent)])",
        "sys.path.insert(0, str(Path(__file__).parent))\n"
        "sys.path.insert(0, str(Path(__file__).parents[3] / 'dev'))",
    ]
    for body in refused:
        assert problems_in(_HEAD + body + "\n") != [], body


def test_the_checker_reads_the_real_repo_files() -> None:
    files = files_under_test_dirs()
    assert len(files) > 500
    assert any(p.name == "conftest.py" for p in files)
    # every kind of test directory is read: a package, a module package, tests/ and dev/tests
    rel = [p.relative_to(REPO).as_posix() for p in files]
    for prefix in (
        "packages/tl-api/tests/",
        "packages/tl-modules/awp/tests/",
        "tests/",
        "dev/tests/",
    ):
        assert any(r.startswith(prefix) for r in rel), prefix
