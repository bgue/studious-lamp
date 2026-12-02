"""File-level test selection for `dev/gate-changed.sh` (P2-TOOLS-T4).

Stdlib only; run as `python3 -I dev/tools/test_map.py [options] CHANGED_FILE...`.

The map is an import graph of `packages/*/src`, `packages/tl-modules/*/src` and every .py under
the test directories (`packages/*/tests`, `packages/tl-modules/*/tests`, `tests/`). Edges are
static imports (ast), `tl_*` dotted names found in the text (string imports), implicit
conftest.py edges, and entry points: a file that names an entry-point group
(`throughline.<group>`) counts as importing every target of that group in the packages'
pyproject files. A changed source file selects every test file that reaches it through the
reverse graph (full transitive closure, no depth cap); a changed test file selects itself.

Fallbacks (the whole package tests directory, a subtree, or the whole suite) are listed in
`plan()`.

The always-set (the confidentiality walks, found by glob each run and never cached) is added to
every plan, first. Nothing here takes an argument, flag or environment variable that removes it:
the options only change the output form, the root and the cache.

Options: --root DIR (default: the repo above this file), --dry-run (print the plan grouped by
directory with a reason per file; no cache write), --paths (one selected path per line, always-
set first; the single line `*` means the whole suite), --no-cache-write.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

CACHE_NAME = ".gate/testmap.json"
CACHE_VERSION = 2
WHOLE = "*"

ALWAYS_NAMES = ("walk", "confidential", "five_reader", "hidden", "redact", "leak")
ALWAYS_GLOBS = (
    *(f"packages/**/tests/**/*{n}*" for n in ALWAYS_NAMES),
    *(f"tests/**/*{n}*" for n in ALWAYS_NAMES),
    "tests/confidentiality/test_*.py",
    "packages/tl-core/tests/test_hidden_sql_size.py",
)
# A test file whose text uses a five-reader harness joins the set, whatever its name: the harness
# names are the reader tables (READERS, VIEWERS), the twin channels, and "five readers".
WALK_TEXT = re.compile(
    r"twin_channels|\bREADERS\b|\bVIEWERS\b|five[ _-]?(?:kinds[ _]of[ _])?readers?",
    re.IGNORECASE,
)
FIVE_SURFACES = ("tl-api", "tl-mcp", "tl-web", "tl-cli", "tl-tui")
ROOT_WHOLE = ("conftest.py", "pyproject.toml", "uv.lock")

_TL_STRING = re.compile(
    r"(tl_[A-Za-z0-9_]+(?:\.[A-Za-z_][A-Za-z0-9_]*)*)(?::[A-Za-z_][A-Za-z0-9_.]*)?"
)
_GROUP = re.compile(r"throughline\.[a-z_]+")
_EP_SECTION = re.compile(r'^\s*\[project\.entry-points\.(?:"([^"]+)"|([A-Za-z0-9_.\-]+))\]\s*$')
_EP_LINE = re.compile(r'^\s*[A-Za-z0-9_.\-"]+\s*=\s*"([A-Za-z0-9_.]+)(?::[A-Za-z0-9_.]+)?"')


def _pkg_dirs(root: Path) -> list[Path]:
    """The package directories (relative): packages/<p> and packages/tl-modules/<m>."""
    found: list[Path] = []
    base = root / "packages"
    if not base.is_dir():
        return found
    for p in sorted(base.iterdir()):
        if not p.is_dir():
            continue
        if p.name == "tl-modules":
            found.extend(
                Path("packages/tl-modules") / m.name for m in sorted(p.iterdir()) if m.is_dir()
            )
        else:
            found.append(Path("packages") / p.name)
    return found


def package_of(rel: str) -> str | None:
    """The package directory a repo-relative path lives in, or None."""
    parts = rel.split("/")
    if len(parts) >= 3 and parts[0] == "packages" and parts[1] == "tl-modules":
        return "/".join(parts[:3])
    if len(parts) >= 2 and parts[0] == "packages" and parts[1] != "tl-modules":
        return "/".join(parts[:2])
    return None


def _is_test_name(name: str) -> bool:
    return name.startswith("test_") or name.endswith("_test.py")


class Graph:
    """Import graph over source and test files."""

    def __init__(self, root: Path, cache_write: bool = True) -> None:
        self.root = root
        self.cache_write = cache_write
        self.sources: dict[str, str] = {}  # rel path -> dotted module name
        self.tests: set[str] = set()  # every .py under a test directory
        self.names: dict[str, set[str]] = {}  # dotted name -> files
        self.imports: dict[str, set[str]] = {}  # file -> names it imports
        self.groups: dict[str, set[str]] = {}  # file -> entry-point groups it names
        self.bad: set[str] = set()  # unparseable files
        self.eps: dict[str, set[str]] = {}  # group -> target module names
        self.rev: dict[str, dict[str, str]] = {}  # file -> {importer: imported name}
        self.weak: dict[str, dict[str, str]] = {}  # entry-point target -> {registry file: reason}
        self._scan()
        self._build()

    # --- scan ---
    def _scan(self) -> None:
        for pkg in _pkg_dirs(self.root):
            src = self.root / pkg / "src"
            if src.is_dir():
                for f in sorted(src.rglob("*.py")):
                    rel_src = f.relative_to(src).with_suffix("")
                    parts = list(rel_src.parts)
                    if parts[-1] == "__init__":
                        parts = parts[:-1]
                    if not parts:
                        continue
                    self.sources[f.relative_to(self.root).as_posix()] = ".".join(parts)
            tdir = self.root / pkg / "tests"
            if tdir.is_dir():
                self.tests.update(
                    f.relative_to(self.root).as_posix() for f in sorted(tdir.rglob("*.py"))
                )
        troot = self.root / "tests"
        if troot.is_dir():
            self.tests.update(
                f.relative_to(self.root).as_posix() for f in sorted(troot.rglob("*.py"))
            )
        for rel, name in self.sources.items():
            self.names.setdefault(name, set()).add(rel)
        for rel in self.tests:
            parts = list(Path(rel).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            for i in range(len(parts)):
                self.names.setdefault(".".join(parts[i:]), set()).add(rel)

    def _module_of(self, rel: str) -> list[str]:
        if rel in self.sources:
            parts = self.sources[rel].split(".")
            return parts if rel.endswith("__init__.py") else parts[:-1]
        parts = list(Path(rel).with_suffix("").parts)
        return parts[:-1] if parts[-1] != "__init__" else parts[:-1]

    def _parse(self, rel: str, text: str) -> tuple[list[str], list[str], bool]:
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            return [], [], False
        names: list[str] = []
        groups: set[str] = set()
        pkg = self._module_of(rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    base = pkg[: len(pkg) - (node.level - 1)] if node.level > 1 else pkg
                    mod = ".".join([*base, *([node.module] if node.module else [])])
                else:
                    mod = node.module or ""
                if mod:
                    names.append(mod)
                    names.extend(f"{mod}.{a.name}" for a in node.names if a.name != "*")
                elif node.level:
                    names.extend(".".join([*pkg, a.name]) for a in node.names)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                # a string import: the whole string is a dotted tl_* name (import_module,
                # setattr targets, entry-point values); prose, comments and docstrings never match
                m = _TL_STRING.fullmatch(node.value)
                if m:
                    names.append(m.group(1))
                if _GROUP.fullmatch(node.value):
                    groups.add(node.value)
        return sorted(set(names)), sorted(groups), True

    def _build(self) -> None:
        cache_path = self.root / CACHE_NAME
        old: dict[str, dict] = {}
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if data.get("version") == CACHE_VERSION:
                old = data.get("files", {})
        except (OSError, ValueError):
            old = {}
        fresh: dict[str, dict] = {}
        for rel in sorted([*self.sources, *self.tests]):
            raw = (self.root / rel).read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            # relative imports resolve from the file's own place, so the cache is per file and path
            hit = old.get(rel)
            if hit is None or hit.get("sha") != sha:
                names, groups, ok = self._parse(rel, raw.decode("utf-8", errors="replace"))
                hit = {"sha": sha, "imports": names, "groups": groups, "ok": ok}
            fresh[rel] = hit
            self.imports[rel] = set(hit["imports"])
            self.groups[rel] = set(hit["groups"])
            if not hit["ok"]:
                self.bad.add(rel)
        key = hashlib.sha256(
            json.dumps({k: v["sha"] for k, v in fresh.items()}, sort_keys=True).encode()
        ).hexdigest()
        if self.cache_write and fresh != old:
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = cache_path.with_name(cache_path.name + ".tmp")
                tmp.write_text(
                    json.dumps({"version": CACHE_VERSION, "key": key, "files": fresh}),
                    encoding="utf-8",
                )
                tmp.replace(cache_path)
            except OSError:
                pass
        self._entry_points()
        self._reverse()

    def _entry_points(self) -> None:
        for pkg in _pkg_dirs(self.root):
            pp = self.root / pkg / "pyproject.toml"
            if not pp.is_file():
                continue
            group = None
            for line in pp.read_text(encoding="utf-8", errors="replace").splitlines():
                sec = _EP_SECTION.match(line)
                if sec:
                    group = sec.group(1) or sec.group(2)
                    continue
                if line.lstrip().startswith("["):
                    group = None
                    continue
                if group:
                    ep = _EP_LINE.match(line)
                    if ep:
                        self.eps.setdefault(group, set()).add(ep.group(1))

    def _resolve(self, name: str) -> dict[str, str]:
        """Files an imported dotted name executes (itself and each prefix): file -> name."""
        out: dict[str, str] = {}
        parts = name.split(".")
        for i in range(len(parts), 0, -1):
            prefix = ".".join(parts[:i])
            for f in self.names.get(prefix, ()):
                out.setdefault(f, prefix)
        return out

    def _reverse(self) -> None:
        for rel, names in self.imports.items():
            for name in names:
                for target, via in self._resolve(name).items():
                    if target != rel:
                        self.rev.setdefault(target, {}).setdefault(rel, via)
            for g in self.groups[rel]:
                for mod in self.eps.get(g, ()):
                    for target, via in self._resolve(mod).items():
                        if target != rel:
                            self.weak.setdefault(target, {}).setdefault(
                                rel, f"entry point {g}: {via}"
                            )
        # a test file depends on the conftest.py files above it
        conftests = {t for t in self.tests if Path(t).name == "conftest.py"}
        for c in conftests:
            cdir = Path(c).parent.as_posix() + "/"
            for t in self.tests:
                if t != c and t.startswith(cdir):
                    self.rev.setdefault(c, {}).setdefault(t, "conftest.py")

    def closure(self, start: str) -> dict[str, str]:
        """Every file reaching `start` (full transitive closure): file -> imported name.

        An entry-point edge (a registry file naming a group, to the group's targets) is
        followed one step only: the registry file and its direct importers that are test
        files are selected, but the closure does not continue through the registry (every
        app loads every module, so that would select the whole suite for any change).
        """
        seen: dict[str, str] = {}
        todo = [start]
        done: set[str] = set()
        while todo:
            cur = todo.pop()
            if cur in done:
                continue
            done.add(cur)
            for importer, via in self.rev.get(cur, {}).items():
                if importer not in seen:
                    seen[importer] = via
                    todo.append(importer)
            for registry, why in self.weak.get(cur, {}).items():
                seen.setdefault(registry, why)
                for importer in self.rev.get(registry, {}):
                    if importer in self.tests:
                        seen.setdefault(importer, why)
        return seen

    def is_test_file(self, rel: str) -> bool:
        return rel in self.tests and _is_test_name(Path(rel).name)


def always_set(root: Path) -> list[str]:
    """The confidentiality walk set, globbed on every call (never cached, never shrunk)."""
    found: set[str] = set()
    for pattern in ALWAYS_GLOBS:
        found.update(
            p.relative_to(root).as_posix()
            for p in root.glob(pattern)
            if p.is_file() and p.suffix == ".py" and ".venv" not in p.parts
        )
    for sub in ("tests", "packages"):
        base = root / sub
        if not base.is_dir():
            continue
        for p in base.rglob("test_*.py"):
            try:
                if WALK_TEXT.search(p.read_text(encoding="utf-8", errors="replace")):
                    found.add(p.relative_to(root).as_posix())
            except OSError:
                continue
    return sorted(found)


class Plan:
    def __init__(self) -> None:
        self.whole = False
        self.whole_why = ""
        self.entries: dict[str, list[str]] = {}  # path -> reasons (always first)
        self.always: list[str] = []
        self.perf: bool = False

    def add(self, path: str, reason: str) -> None:
        reasons = self.entries.setdefault(path, [])
        if reason not in reasons:
            reasons.append(reason)

    def paths(self) -> list[str]:
        if self.whole:
            return [WHOLE]
        first = [p for p in self.always if p in self.entries]
        rest = sorted(p for p in self.entries if p not in set(first))
        return first + rest


def plan(root: Path, changed: list[str], cache_write: bool = True) -> Plan:
    out = Plan()
    graph = Graph(root, cache_write=cache_write)
    out.always = always_set(root)
    for p in out.always:
        out.add(p, "always")
    if (root / "tests" / "perf").is_dir():
        out.always.append("tests/perf")
        out.add("tests/perf", "always")
        out.perf = True

    def pkg_dir(rel: str, why: str) -> None:
        pkg = package_of(rel)
        if pkg and (root / pkg / "tests").is_dir():
            out.add(f"{pkg}/tests", f"fallback: {why}")

    for rel in changed:
        name = Path(rel).name
        exists = (root / rel).exists()
        if rel in ROOT_WHOLE:
            out.whole = True
            out.whole_why = f"fallback: root {rel} changed, whole suite"
            continue
        if rel.startswith("schema/fixtures/"):
            out.whole = True
            out.whole_why = f"fallback: {rel} (read at runtime), whole suite"
            continue
        if rel.startswith("schema/"):
            for d in ("packages/tl-schema/tests", "tests/schema"):
                if (root / d).is_dir():
                    out.add(d, f"fallback: {rel} (schema)")
            continue
        if rel.startswith("dev/seed/") or rel.startswith("dev/tour/"):
            d = "tests/tools" if rel.startswith("dev/seed/") else "packages/tl-tui/tests"
            if (root / d).is_dir():
                out.add(d, f"fallback: {rel} (run by those tests)")
            continue
        pkg0 = package_of(rel)
        if pkg0 and (
            rel == f"{pkg0}/pyproject.toml"
            or (rel.startswith(f"{pkg0}/src/") and not rel.endswith((".py", ".md")))
        ):
            out.whole = True
            out.whole_why = f"fallback: {rel} (data or package metadata), whole suite"
            continue
        in_graph = rel in graph.sources or rel in graph.tests
        if rel.endswith(".py") and not exists and not in_graph:
            if package_of(rel) and "/src/" in rel:
                out.whole = True
                out.whole_why = f"fallback: {rel} deleted or not in the map, whole suite"
            elif package_of(rel):
                pkg_dir(rel, f"{rel} deleted or not in the map")
            elif rel.startswith("tests/"):
                parts = rel.split("/")
                out.add(
                    f"tests/{parts[1]}" if len(parts) > 2 else "tests", f"fallback: {rel} deleted"
                )
            continue
        if in_graph and rel in graph.bad:
            if rel in graph.tests:
                parts = rel.split("/")
                out.add(
                    "/".join(parts[:-1]) if package_of(rel) else "tests",
                    f"fallback: {rel} unparseable",
                )
            else:
                pkg_dir(rel, f"{rel} unparseable")
            continue
        if name == "conftest.py" and in_graph:
            out.add(str(Path(rel).parent), f"fallback: {rel} changed, its subtree")
            continue
        if rel in graph.tests:
            if graph.is_test_file(rel):
                out.add(rel, "changed")
            for t, via in graph.closure(rel).items():
                if graph.is_test_file(t):
                    out.add(t, f"imports {via} ({rel})")
            continue
        if rel in graph.sources:
            reached = {t: v for t, v in graph.closure(rel).items() if graph.is_test_file(t)}
            for t, via in sorted(reached.items()):
                out.add(t, f"imports {via} ({rel})")
            if rel in graph.weak:
                for sp in FIVE_SURFACES:
                    if (root / "packages" / sp / "tests").is_dir():
                        out.add(f"packages/{sp}/tests", f"fallback: {rel} is an entry-point target")
            if "/generated/" in rel:
                pkg_dir(rel, f"{rel} is generated")
            elif not reached:
                pkg_dir(rel, f"no mapped test for {rel}")
            continue
        # a file the map cannot resolve
        pkg = package_of(rel)
        if pkg:
            if rel.endswith(".md"):
                continue
            pkg_dir(rel, f"{rel} not in the map")
        elif rel.startswith("tests/") and not rel.endswith(".md"):
            parts = rel.split("/")
            out.add(
                f"tests/{parts[1]}" if len(parts) > 2 else "tests",
                f"fallback: {rel} not in the map",
            )
    return out


def render(p: Plan) -> list[str]:
    """The plan grouped by directory, a reason per file."""
    lines = [
        f"select: whole suite ({p.whole_why})" if p.whole else f"select: {len(p.entries)} paths"
    ]
    groups: dict[str, list[str]] = {}
    for path in (
        [*p.always, *sorted(x for x in p.entries if x not in p.always)] if p.whole else p.paths()
    ):
        groups.setdefault(
            str(Path(path).parent) if path not in p.always else "(always)", []
        ).append(path)
    order = ["(always)", *sorted(k for k in groups if k != "(always)")]
    for d in order:
        if d not in groups:
            continue
        lines.append(f"  {d}/")
        for path in groups[d]:
            lines.append(f"    {path}  [{'; '.join(p.entries[path])}]")
    return lines


def main(argv: list[str]) -> int:
    root = Path(__file__).resolve().parents[2]
    paths_only = False
    cache_write = True
    files: list[str] = []
    it = iter(argv)
    for a in it:
        if a == "--":
            files.extend(it)
            break
        if a == "--root":
            root = Path(next(it)).resolve()
        elif a == "--dry-run":
            cache_write = False
        elif a == "--paths":
            paths_only = True
        elif a == "--no-cache-write":
            cache_write = False
        elif a.startswith("-"):
            print(f"test_map: unknown option: {a}", file=sys.stderr)
            return 2
        else:
            files.append(a)
    if not (root / "packages").is_dir():
        print(f"test_map: no packages/ under {root}", file=sys.stderr)
        return 2
    p = plan(root, sorted(set(files)), cache_write=cache_write)
    if paths_only:
        print("\n".join(p.paths()))
    else:
        print("\n".join(render(p)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
