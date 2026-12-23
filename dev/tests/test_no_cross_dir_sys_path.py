"""No test or conftest puts another directory on ``sys.path`` (P2-UX2-TH1, L-P2-I3-1).

P2-UX2-FX2: the same holds for a module loaded by path from another directory
(``importlib.util.spec_from_file_location``, ``SourceFileLoader``, ``runpy.run_path``) and for
``monkeypatch.syspath_prepend``: the path may name only the file's own directory (or one below).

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
    "packages/tl-testkit/src",
)

_UNKNOWN = "unknown"
# A symbolic path: ("file",) is __file__; ("dir", ups, parts) is the file's directory, `ups`
# levels up, then `parts` below that.
_Sym = tuple[object, ...]


def files_under_test_dirs(root: Path = REPO) -> list[Path]:
    """Every ``*.py`` under the test directories and the tl-testkit source: helpers included."""
    found: set[Path] = set()
    for pattern in _TEST_DIRS:
        for base in root.glob(pattern):
            for path in base.rglob("*.py"):
                if ".venv" in path.parts or "__pycache__" in path.parts:
                    continue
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
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "with_name"
        and len(node.args) == 1
    ):
        # ``Path(__file__).with_name("x.py")`` is a file in the file's own directory
        return ("dir", 0, ()) if _eval(node.func.value, names, seen) == ("file",) else (_UNKNOWN,)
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


#: Where a test may load a script or module by path from outside its own directory: the tools
#: and scripts under test, by exact directory (a repo-relative path; a file entry names one file).
_LOAD_ALLOWED = {
    "dev/tools": "tools under test: scripts, not helpers",
    "dev/tour": "the tour scripts under test",
    "dev/release": "the release scripts under test",
    "dev/demos": "the demo drivers under test: scripts run by path, not helpers",
    "tests/bench": "benchmark scripts run by path",
    "conftest.py": "the repo-root conftest, loaded to test its hooks",
}


#: Directories a test may put on ``sys.path`` with ``monkeypatch.syspath_prepend`` (undone at the
#: end of the test), by exact repo-relative directory.
_PREPEND_ALLOWED = {
    "dev/demos": "the demo driver modules import one another by bare name, as when the script "
    "runs; the demo directory is not a package",
}


#: Files that put another directory on ``sys.path`` by design, by exact path.
_SYSPATH_ALLOWED = {
    "packages/tl-extract/tests/golden/make_golden.py": "a hand-run script, not a test: reads the "
    "extractsupport module one directory up",
    "packages/tl-testkit/src/tl_testkit/ext_demo.py": "loads the ext_demo fixture module that "
    "lives under tests/ext_demo/src and is never installed",
}

#: The loader arguments built from a temporary directory that the real repo has (file, argument).
#: ``problems_in`` lets them through unread; a new one fails the test until it is added here.
_SKIPPED_PINNED = {
    (
        f"packages/tl-cli/tests/{name}.py",
        "str(tmp_path / 'packages/tl-modules/inspection/src')",
    )
    for name in (
        "test_module_cli_collisions",
        "test_new_module_spec",
        "test_new_module_surfaces",
    )
} | {
    # the kit module the test generates: `importable` gets the temporary tree's package directory
    ("packages/tl-cli/tests/test_new_kit_module_support.py", "str(tmp)"),
}

_RUNTIME_NAMES = {"tmp_path", "tmp_path_factory", "tmpdir", "tmp", "tmpdir_factory"}

_DEFAULT_REL = "tests/sub/test_x.py"


def _resolve(sym: _Sym, rel: str) -> str | None:
    """The repo-relative path a ("dir", ups, parts) symbol names for the file at ``rel``."""
    base = list(Path(rel).parent.parts)
    ups = int(sym[1])  # type: ignore[call-overload]
    if ups > len(base):
        return None
    kept = base[: len(base) - ups]
    return "/".join([*kept, *(str(p) for p in sym[2])])  # type: ignore[attr-defined]


def _load_allowed(target: str, rel: str) -> bool:
    own = Path(rel).parent.as_posix()
    if own != "." and (target == own or target.startswith(own + "/")):
        return True
    return any(target == d or target.startswith(d + "/") for d in _LOAD_ALLOWED)


def _runtime_arg(arg: ast.expr) -> bool:
    return any(isinstance(n, ast.Name) and n.id in _RUNTIME_NAMES for n in ast.walk(arg))


#: Calls that read a module or a script from a path, and the position of that path.
_LOADERS = {
    "importlib.util.spec_from_file_location": 1,
    "util.spec_from_file_location": 1,
    "spec_from_file_location": 1,
    "importlib.machinery.SourceFileLoader": 1,
    "machinery.SourceFileLoader": 1,
    "SourceFileLoader": 1,
    "runpy.run_path": 0,
    "run_path": 0,
    "monkeypatch.syspath_prepend": 0,
    "mp.syspath_prepend": 0,
}


def _loader_calls(tree: ast.Module) -> list[tuple[ast.Call, int]]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if name in _LOADERS or name.endswith(".syspath_prepend"):
                found.append((node, _LOADERS.get(name, 0)))
    return found


def skipped_loader_args(source: str) -> list[str]:
    """The loader arguments ``problems_in`` lets through unread (built from a temp directory)."""
    tree = ast.parse(source)
    names = _assignments(tree)
    out = []
    for call, pos in _loader_calls(tree):
        kw = {k.arg: k.value for k in call.keywords}
        arg = call.args[pos] if len(call.args) > pos else kw.get("location") or kw.get("path")
        if arg is not None and _eval(arg, names)[0] not in {"dir", "file", "str"}:
            if _runtime_arg(arg):
                out.append(ast.unparse(arg))
    return out


def problems_in(source: str, rel: str = _DEFAULT_REL) -> list[str]:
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
        elif sym[1] != 0 and rel not in _SYSPATH_ALLOWED:
            out.append(f"line {call.lineno}: {ast.unparse(call)} (outside the file's directory)")
    for call, pos in _loader_calls(tree):
        kw = {k.arg: k.value for k in call.keywords}
        arg = call.args[pos] if len(call.args) > pos else kw.get("location") or kw.get("path")
        if arg is None:
            out.append(f"line {call.lineno}: {ast.unparse(call)} (cannot be read)")
            continue
        sym = _eval(arg, names)
        if sym == ("file",):
            continue  # the file itself
        if sym[0] == "str":
            out.append(f"line {call.lineno}: {ast.unparse(call)} (a fixed path)")
            continue
        if sym[0] != "dir":
            if _runtime_arg(arg):
                continue  # a temporary directory: nothing to compare
            out.append(f"line {call.lineno}: {ast.unparse(call)} (cannot be read as a path)")
            continue
        target = _resolve(sym, rel)
        if ast.unparse(call.func).endswith("syspath_prepend"):
            if sym[1] != 0 and target not in _PREPEND_ALLOWED:
                out.append(
                    f"line {call.lineno}: {ast.unparse(call)} (outside the file's directory)"
                )
        elif target is None or not _load_allowed(target, rel):
            out.append(f"line {call.lineno}: {ast.unparse(call)} (a path outside the allowed ones)")
    for node in _other_widenings(tree):
        out.append(
            f"line {node.lineno}: {ast.unparse(node)} (changes sys.path in a way not checked)"
        )  # type: ignore[attr-defined]
    return out


def test_no_test_or_conftest_puts_another_directory_on_sys_path() -> None:
    bad = []
    for path in files_under_test_dirs():
        for problem in problems_in(path.read_text(), path.relative_to(REPO).as_posix()):
            bad.append(f"{path.relative_to(REPO)}: {problem}")
    assert not bad, (
        "a test or conftest puts another directory on sys.path; move the helper it imports into "
        "packages/tl-testkit (tl_testkit.<group>.<module>) and import it:\n" + "\n".join(bad)
    )


def test_the_loaders_left_unread_are_the_pinned_ones() -> None:
    skipped = {
        (path.relative_to(REPO).as_posix(), arg)
        for path in files_under_test_dirs()
        for arg in skipped_loader_args(path.read_text())
    }
    assert skipped == _SKIPPED_PINNED


def test_the_allowlisted_files_exist() -> None:
    for rel in [
        *_SYSPATH_ALLOWED,
        *_PREPEND_ALLOWED,
        *(d for d in _LOAD_ALLOWED if d != "tests/bench"),
    ]:
        assert (REPO / rel).exists(), rel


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
        "importlib.util.spec_from_file_location('x', Path(__file__).with_name('t.py'))",
        "importlib.util.spec_from_file_location('x', Path(__file__).parent / 't.py')",
        "monkeypatch.syspath_prepend(str(Path(__file__).parent))",
        "runpy.run_path(str(Path(__file__).parent / 'script.py'))",
        "ROOT = Path(__file__).resolve().parents[2]\n"
        "importlib.util.spec_from_file_location('x', ROOT / 'dev' / 'tools' / 'x.py')",
        "importlib.util.spec_from_file_location('x', tmp_path / 'x.py')",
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
        "ROOT = Path(__file__).resolve().parents[2]\n"
        "importlib.util.spec_from_file_location('x', ROOT / 'packages' / 'tests' / 't.py')",
        "importlib.util.spec_from_file_location('x', Path(__file__).parents[1] / 'other' / 't.py')",
        "importlib.machinery.SourceFileLoader('x', '/elsewhere/t.py')",
        "runpy.run_path(str(Path(__file__).parents[1] / 'other' / 't.py'))",
        "monkeypatch.syspath_prepend(str(Path(__file__).parents[1]))",
    ]
    for body in refused:
        assert problems_in(_HEAD + body + "\n") != [], body


def test_the_checker_allows_only_the_listed_directory_for_a_prepend() -> None:
    head = _HEAD + "ROOT = Path(__file__).resolve().parents[2]\n"
    ok = head + "monkeypatch.syspath_prepend(str(ROOT / 'dev' / 'demos'))\n"
    assert problems_in(ok, "tests/tools/test_x.py") == []
    other = head + "monkeypatch.syspath_prepend(str(ROOT / 'dev' / 'seed'))\n"
    assert problems_in(other, "tests/tools/test_x.py") != []
    # a sys.path insert of the same directory stays refused: only the prepend is listed
    insert = head + "sys.path.insert(0, str(ROOT / 'dev' / 'demos'))\n"
    assert problems_in(insert, "tests/tools/test_x.py") != []
    # a driver loaded by path from dev/demos is allowed; a neighbour directory is not
    load = head + "spec_from_file_location('d', ROOT / 'dev' / 'demos' / 'd.py')\n"
    assert problems_in(load, "tests/tools/test_x.py") == []
    assert problems_in(load.replace("demos", "seed"), "tests/tools/test_x.py") != []


def test_the_checker_refuses_a_helper_module_loading_a_test_file() -> None:
    old_twin_world = (
        "import importlib.util\nfrom pathlib import Path\n"
        "ROOT = Path(__file__).resolve().parents[2]\n"
        "spec = importlib.util.spec_from_file_location(\n"
        '    "w", ROOT / "packages" / "tl-api" / "tests" / "test_confidentiality_walk.py"\n)\n'
    )
    assert problems_in(old_twin_world, "dev/tests/twin_world.py") != []
    # a path outside the allowed directories is refused whatever it is named
    other = (
        "ROOT = Path(__file__).resolve().parents[2]\n"
        "spec_from_file_location('x', ROOT / 'dev' / 'lib' / 'x.py')"
    )
    assert problems_in(_HEAD + other + "\n", "dev/tests/helper.py") != []
    # an unreadable path that is not a temporary directory is refused
    assert problems_in(_HEAD + "spec_from_file_location('x', find_it())\n") != []
    # beyond the repo root
    assert problems_in(_HEAD + "runpy.run_path(str(Path(__file__).parents[9] / 'x.py'))\n") != []


def test_the_checker_reads_the_real_repo_files() -> None:
    files = files_under_test_dirs()
    assert len(files) > 500
    assert any(p.name == "ip_rules.py" for p in files)  # helper modules are read, not only tests
    assert any("tl-testkit" in p.parts for p in files)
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
