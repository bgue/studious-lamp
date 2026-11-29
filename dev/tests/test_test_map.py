"""dev/tools/test_map.py on a fixture repo in tmp_path (P2-TOOLS-T4).

The fixture has packages with sources and tests, a module with an entry point, a package without
tests, a long import chain, helpers, conftests, a generated file and the confidentiality walk files.
Each case names the changed files and pins what the map selects and why.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MAP = REPO / "dev" / "tools" / "test_map.py"
CHAIN = 12

PASS = "def test_x() -> None:\n    pass\n"
LAZY_TEST = 'import importlib\n\nimportlib.import_module("tl_core.lazy")\n' + PASS
FILES: dict[str, str] = {
    "conftest.py": "",
    "pyproject.toml": "[project]\nname = 'x'\n",
    "uv.lock": "",
    "packages/tl-core/src/tl_core/__init__.py": "",
    "packages/tl-core/src/tl_core/a.py": "A = 1\n",
    "packages/tl-core/src/tl_core/b.py": "from tl_core import a\n\nB = a.A\n",
    "packages/tl-core/src/tl_core/confidentiality.py": "VALUE = 1\n",
    "packages/tl-core/src/tl_core/lazy.py": "LAZY = 1\n",
    "packages/tl-core/src/tl_core/registry.py": 'GROUP = "throughline.modules"\n',
    "packages/tl-core/src/tl_core/broken.py": "def (\n",
    "packages/tl-core/src/tl_core/generated/g.py": "G = 1\n",
    "packages/tl-core/tests/test_b.py": "from tl_core import b\n" + PASS,
    "packages/tl-core/tests/test_other.py": PASS,
    "packages/tl-core/tests/test_lazy.py": LAZY_TEST,
    "packages/tl-core/tests/test_registry.py": "from tl_core import registry\n" + PASS,
    "packages/tl-core/tests/helper.py": "from tl_core import a\n",
    "packages/tl-core/tests/test_help.py": "from helper import x\n" + PASS,
    "packages/tl-core/tests/sub/conftest.py": "from tl_core import a\n",
    "packages/tl-core/tests/sub/test_sub.py": PASS,
    "packages/tl-core/tests/test_hidden_sql_size.py": PASS,
    "packages/tl-lake/src/tl_lake/__init__.py": "",
    "packages/tl-lake/src/tl_lake/marts.py": "M = 1\n",
    "packages/tl-lake/tests/test_marts_confidential.py": PASS,
    "packages/tl-core/tests/sub/test_deep_walk.py": PASS,
    "packages/tl-lake/tests/test_api_punch.py": "READERS = ('a', 'b')\n" + PASS,
    "packages/tl-api/tests/test_api_x.py": PASS,
    "packages/tl-api/src/tl_api/__init__.py": "",
    "schema/fixtures/co.yaml": "a: 1\n",
    "packages/tl-lake/tests/test_uses_twin.py": "from twin_channels import LEAKS\n" + PASS,
    "packages/tl-lake/tests/test_marts.py": "from tl_lake import marts\n" + PASS,
    "packages/tl-modules/awp/pyproject.toml": (
        '[project.entry-points."throughline.modules"]\nawp = "tl_mod_awp.module:spec"\n'
    ),
    "packages/tl-modules/awp/src/tl_mod_awp/__init__.py": "",
    "packages/tl-modules/awp/src/tl_mod_awp/module.py": "spec = 1\n",
    "packages/tl-modules/awp/tests/test_awp_walk.py": PASS,
    "packages/tl-nomap/src/tl_nomap/__init__.py": "",
    "packages/tl-nomap/src/tl_nomap/x.py": "X = 1\n",
    "tests/confidentiality/twin_channels.py": "LEAKS = []\n",
    "tests/confidentiality/test_twin_walk.py": "from twin_channels import LEAKS\n" + PASS,
    "tests/confidentiality/test_paths_equal_old.py": PASS,
    "tests/confidentiality/test_hidden_sql_equal_old.py": PASS,
    "tests/schema/test_schema.py": PASS,
    "schema/core/x.yaml": "a: 1\n",
    "docs/README.md": "docs\n",
}
for i in range(CHAIN):
    nxt = f"from tl_chain import c{i + 1}\n" if i < CHAIN - 1 else ""
    FILES[f"packages/tl-chain/src/tl_chain/c{i}.py"] = nxt + f"V = {i}\n"
FILES["packages/tl-chain/src/tl_chain/__init__.py"] = ""
FILES["packages/tl-chain/tests/test_chain.py"] = "from tl_chain import c0\n" + PASS

ALWAYS = [
    "packages/tl-core/tests/sub/test_deep_walk.py",
    "packages/tl-core/tests/test_hidden_sql_size.py",
    "packages/tl-lake/tests/test_api_punch.py",
    "packages/tl-lake/tests/test_marts_confidential.py",
    "packages/tl-lake/tests/test_uses_twin.py",
    "packages/tl-modules/awp/tests/test_awp_walk.py",
    "tests/confidentiality/test_hidden_sql_equal_old.py",
    "tests/confidentiality/test_paths_equal_old.py",
    "tests/confidentiality/test_twin_walk.py",
]


def _repo(tmp_path: Path) -> Path:
    for rel, text in FILES.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def _run(repo: Path, *args: str) -> list[str]:
    result = subprocess.run(
        [sys.executable, "-I", str(MAP), "--root", str(repo), *args],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def _paths(repo: Path, *changed: str) -> list[str]:
    return _run(repo, "--paths", *changed)


def test_source_change_selects_transitive_importers(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    paths = _paths(repo, "packages/tl-core/src/tl_core/a.py")
    assert "packages/tl-core/tests/test_b.py" in paths  # a <- b <- test_b
    assert "packages/tl-core/tests/test_help.py" in paths  # a <- helper <- test_help
    assert "packages/tl-core/tests/sub/test_sub.py" in paths  # a <- sub/conftest <- test_sub
    assert "packages/tl-core/tests/test_other.py" not in paths
    assert "packages/tl-lake/tests/test_marts.py" not in paths


def test_closure_has_no_depth_cap(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    last = f"packages/tl-chain/src/tl_chain/c{CHAIN - 1}.py"
    assert "packages/tl-chain/tests/test_chain.py" in _paths(repo, last)


def test_string_import_counts(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    assert "packages/tl-core/tests/test_lazy.py" in _paths(
        repo, "packages/tl-core/src/tl_core/lazy.py"
    )


def test_entry_point_target_selects_the_registering_files_tests(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    paths = _paths(repo, "packages/tl-modules/awp/src/tl_mod_awp/module.py")
    assert "packages/tl-core/tests/test_registry.py" in paths


def test_changed_test_file_selects_itself(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    paths = _paths(repo, "packages/tl-core/tests/test_other.py")
    assert paths[len(ALWAYS)] == "packages/tl-core/tests/test_other.py"
    assert len(paths) == len(ALWAYS) + 1


def test_changed_helper_selects_its_importers(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    assert "packages/tl-core/tests/test_help.py" in _paths(repo, "packages/tl-core/tests/helper.py")


def test_root_files_select_the_whole_suite(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    for name in ("conftest.py", "pyproject.toml", "uv.lock"):
        assert _paths(repo, name) == ["*"], name


def test_other_conftest_selects_its_subtree(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    paths = _paths(repo, "packages/tl-core/tests/sub/conftest.py")
    assert "packages/tl-core/tests/sub" in paths
    assert "*" not in paths


def test_generated_schema_unparseable_and_unmapped_fall_back(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    assert "packages/tl-core/tests" in _paths(repo, "packages/tl-core/src/tl_core/generated/g.py")
    schema = _paths(repo, "schema/core/x.yaml")
    assert "packages/tl-schema/tests" not in schema  # absent here
    assert "tests/schema" in schema
    assert "packages/tl-core/tests" in _paths(repo, "packages/tl-core/src/tl_core/broken.py")


def test_package_without_mapped_test_selects_its_directory(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    # confidentiality.py has no test that reaches it: the whole package directory
    assert "packages/tl-core/tests" in _paths(
        repo, "packages/tl-core/src/tl_core/confidentiality.py"
    )
    # a package with no tests directory selects nothing of its own
    paths = _paths(repo, "packages/tl-nomap/src/tl_nomap/x.py")
    assert paths == ALWAYS


def test_walk_set_is_always_selected(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    plans = {
        "docs-only": ["docs/README.md"],
        "confidentiality.py": ["packages/tl-core/src/tl_core/confidentiality.py"],
        "nothing mapped": ["packages/tl-nomap/src/tl_nomap/x.py", "elsewhere/file.txt"],
        "no files": [],
        "whole suite": ["pyproject.toml"],
    }
    for label, changed in plans.items():
        printed = "\n".join(_run(repo, "--dry-run", *changed))
        for want in ALWAYS:
            assert (
                f"    {want}  [always" in printed or label == "whole suite" and want in printed
            ), (label, want)
        paths = _paths(repo, *changed)
        if label != "whole suite":
            assert paths[: len(ALWAYS)] == ALWAYS, label
    assert "packages/tl-lake/tests/test_marts_confidential.py  [always]" in "\n".join(
        _run(repo, "--dry-run", "docs/README.md")
    )


def test_always_set_is_found_by_glob_not_list(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    new = repo / "packages/tl-new/tests/test_zz_walk.py"
    new.parent.mkdir(parents=True)
    new.write_text(PASS, encoding="utf-8")
    _paths(repo, "docs/README.md")  # warm any cache
    assert "packages/tl-new/tests/test_zz_walk.py" in _paths(repo, "docs/README.md")


def test_no_option_or_env_removes_the_always_set(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(MAP),
            "--root",
            str(repo),
            "--no-always",
            "--paths",
            "docs/README.md",
        ],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
        env={"TL_GATE_NO_ALWAYS": "1", "TL_TEST_MAP_ALWAYS": "0"},
    )
    assert result.returncode == 2
    result = subprocess.run(
        [sys.executable, "-I", str(MAP), "--root", str(repo), "--paths", "docs/README.md"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        env={"TL_GATE_NO_ALWAYS": "1", "TL_TEST_MAP_ALWAYS": "0"},
    )
    assert result.stdout.splitlines() == ALWAYS


def test_cache_is_written_and_stale_entries_reparse(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _paths(repo, "packages/tl-core/src/tl_core/a.py")
    assert (repo / ".gate" / "testmap.json").is_file()
    (repo / "packages/tl-core/src/tl_core/b.py").write_text("B = 1\n", encoding="utf-8")
    assert "packages/tl-core/tests/test_b.py" not in _paths(
        repo, "packages/tl-core/src/tl_core/a.py"
    )


def test_dry_run_writes_no_cache(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _run(repo, "--dry-run", "docs/README.md")
    assert not (repo / ".gate").exists()


def test_dry_run_groups_by_directory_with_reasons(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    lines = _run(repo, "--dry-run", "packages/tl-core/src/tl_core/b.py")
    assert "  packages/tl-core/tests/" in lines
    reason = "imports tl_core.b (packages/tl-core/src/tl_core/b.py)"
    assert f"    packages/tl-core/tests/test_b.py  [{reason}]" in lines


def test_nested_walk_and_content_detected_walk_are_always_selected(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    paths = _paths(repo, "docs/README.md")
    assert "packages/tl-core/tests/sub/test_deep_walk.py" in paths  # nested, by name
    assert "packages/tl-lake/tests/test_api_punch.py" in paths  # by its READERS table
    new = repo / "packages/tl-lake/tests/test_new_feature.py"
    new.write_text('"""The five kinds of reader."""\n' + PASS, encoding="utf-8")
    assert "packages/tl-lake/tests/test_new_feature.py" in _paths(repo, "docs/README.md")


def test_entry_point_target_selects_the_five_surfaces(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    paths = _paths(repo, "packages/tl-modules/awp/src/tl_mod_awp/module.py")
    assert "packages/tl-api/tests" in paths


def test_data_metadata_and_deleted_sources_select_the_whole_suite(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    for rel in (
        "schema/fixtures/co.yaml",
        "packages/tl-core/pyproject.toml",
        "packages/tl-core/src/tl_core/schema.sql",
        "packages/tl-core/src/tl_core/gone.py",
    ):
        assert _paths(repo, rel) == ["*"], rel


def test_double_dash_and_root_without_packages(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    assert "docs/--root" not in _paths(repo, "--", "--root")
    result = subprocess.run(
        [sys.executable, "-I", str(MAP), "--root", str(tmp_path / "none"), "--paths"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
