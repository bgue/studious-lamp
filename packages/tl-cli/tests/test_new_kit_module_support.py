"""A generated kit module made real in a temporary tree (no test here): the files of
``tl new module --kit``, the printed lines added, ``_kit.py`` and the tables generated, and the
process pointed at the tree. Nothing is written into the repository."""

from __future__ import annotations

import importlib
import shutil
import sys
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

import pytest
from tl_cli.scaffold import kit_lines
from tl_core.auth import access_words
from tl_schema import ddl_loader
from tl_schema.generate import release_schema_views
from tl_schema.generators import ddl
from tl_schema.kit import generate as kit_generate
from tl_testkit.kit import review

REPO = Path(__file__).resolve().parents[3]

LAST_PATTERN = "  - id: forms.SubmissionCoded"


@dataclass
class Tree:
    root: Path
    name: str
    printed: list[str]  # the lines to add by hand, as printed

    @property
    def package(self) -> Path:
        return self.root / "packages" / "tl-modules" / self.name / "src" / f"tl_mod_{self.name}"


def make_tree(root: Path, name: str) -> Tree:
    """``tl new module <name> --kit`` into a copy of the schema."""
    # imported here: it builds the whole CLI and API, which a child process must not do early
    from scaffold_support import tl_new

    for part in ("core", "fixtures", "settings"):
        shutil.copytree(REPO / "schema" / part, root / "schema" / part, dirs_exist_ok=True)
    (root / "tests" / "tools").mkdir(parents=True)
    shutil.copy(REPO / kit_lines.EXCLUSIONS, root / kit_lines.EXCLUSIONS)
    result = tl_new(root, "module", name, "--kit")
    assert result.exit_code == 0, result.output
    files_named = (kit_lines.ACCESS_WORDS, kit_lines.EXCLUSIONS, kit_lines.NUMBERING)
    printed = [
        line.removeprefix("next: ")
        for line in result.stderr.splitlines()
        if line.removeprefix("next: ").startswith(tuple(f"{f}: " for f in files_named))
    ]
    return Tree(root, name, printed)


def add_printed_lines(tree: Tree) -> None:
    """Do what a person does with the printed lines."""
    for entry in tree.printed:
        target, line = entry.split(": ", 1)
        path = tree.root / target
        text = path.read_text(encoding="utf-8")
        if target == kit_lines.NUMBERING:
            assert LAST_PATTERN in text
            comment = text.rfind("\n  #", 0, text.index(LAST_PATTERN))
            text = f"{text[:comment]}\n{line}{text[comment:]}"
        else:
            text = f"{text.rstrip()}\n{line}\n"
        path.write_text(text, encoding="utf-8")


def generate(tree: Tree) -> None:
    """``just gen`` for the tree: ``_kit.py`` and the DDL."""
    kit_generate.write(tree.root, kit_generate.outputs(tree.root))
    try:
        for relative, text in ddl.generate(tree.root / "schema" / "core").items():
            path = tree.root / "generated" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    finally:
        release_schema_views()


class _Both:
    """The installed generated files, then the tree's."""

    def __init__(self, first: Traversable, second: Path) -> None:
        self.first, self.second = first, second

    def joinpath(self, *parts: str) -> Traversable:
        found = self.first.joinpath(*parts)
        return found if found.is_file() else self.second.joinpath(*parts)


def importable(tmp: Path, patch: pytest.MonkeyPatch) -> None:
    """Let the process import the package generated under ``tmp``, a temporary directory."""
    patch.syspath_prepend(str(tmp))
    importlib.invalidate_caches()


def install(tree: Tree, patch: pytest.MonkeyPatch) -> None:
    """Point the process at the tree: its package, fixtures, access words, DDL and lists."""
    importable(tree.package.parent, patch)
    patch.setenv("TL_SCHEMA_DIR", str(tree.root / "schema" / "fixtures"))
    words = access_words.load_access_words(tree.root / kit_lines.ACCESS_WORDS)
    patch.setattr(access_words, "_default", words)
    patch.setattr(review, "review_root", lambda: tree.root)
    generated = tree.root / "generated"
    patch.setattr(ddl_loader, "files", lambda package: _Both(files(package), generated))


def forget(tree: Tree) -> None:
    prefix = f"tl_mod_{tree.name}"
    for name in [n for n in sys.modules if n == prefix or n.startswith(prefix + ".")]:
        del sys.modules[name]
