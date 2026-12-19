"""dev/approval-class.sh on fixture git repos in tmp_path (P2-PROCESS-V3; approval-matrix.md).

Each case builds a base commit and a branch with one change and pins the verdict line, the
protected lines and the exit code: the owner-gated classes exit 1, a diff of safe paths exits 0.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "dev" / "approval-class.sh"
ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo,
        env=ENV,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def _write(repo: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")


def _run(
    tmp_path: Path, base_files: dict[str, str], files: dict[str, str], base: str = "trunk"
) -> subprocess.CompletedProcess[str]:
    """A repo: `trunk` holds base_files, branch `work` adds files, `main` is the root commit."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "trunk")
    _write(repo, {"README.md": "base\n"})
    _git(repo, "branch", "main")
    _write(
        repo, {"docs/base.md": "trunk moved on\n", **base_files}
    )  # trunk is never at main's commit
    _git(repo, "checkout", "-q", "-b", "work")
    if files:
        _write(repo, files)
    script = repo / "dev" / "approval-class.sh"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    return subprocess.run(
        ["bash", str(script), base, "work"],
        cwd=repo,
        env=ENV,
        check=False,
        capture_output=True,
        text=True,
    )


WALK = "packages/tl-web/tests/walk.py"

CASES = [
    pytest.param(
        {},
        {
            "docs/tickets/X/T1.md": "t\n",
            "packages/tl-modules/route/src/tl_mod_route/pages.py": "x = 1\n",
            "packages/tl-web/tests/test_pages.py": "def test_a():\n    pass\n",
            "dev/demos/X.sh": "echo\n",
        },
        0,
        "approval-class: AUTO classes=dev,docs,src,tests files=4\n",
        id="safe-paths-auto",
    ),
    pytest.param(
        {},
        {"schema/modules/route/traveler.yaml": "id: x\n"},
        1,
        "OWNER schema schema/modules/route/traveler.yaml\n"
        "approval-class: OWNER classes=schema files=1\n",
        id="schema",
    ),
    pytest.param(
        {},
        {"packages/tl-core/src/tl_core/confidentiality.py": "x = 1\n"},
        1,
        "OWNER security packages/tl-core/src/tl_core/confidentiality.py\n"
        "approval-class: OWNER classes=security files=1\n",
        id="confidentiality-code",
    ),
    pytest.param(
        {},
        {"packages/tl-modules/route/pyproject.toml": "[project]\n"},
        1,
        "OWNER dependency packages/tl-modules/route/pyproject.toml\n"
        "approval-class: OWNER classes=dependency files=1\n",
        id="dependency",
    ),
    pytest.param(
        {},
        {"docs/reference/access-words.md": "words\n", "AGENTS.md": "rules\n"},
        1,
        "OWNER gates-and-rules AGENTS.md\nOWNER words docs/reference/access-words.md\n"
        "approval-class: OWNER classes=gates-and-rules,words files=2\n",
        id="words-and-rules",
    ),
    pytest.param(
        {},
        {"docs/reference/openapi.baseline.json": "{}\n", "packages/tl-adapters/x.py": "x = 1\n"},
        1,
        "OWNER baseline docs/reference/openapi.baseline.json\n"
        "OWNER core-interface packages/tl-adapters/x.py\n"
        "approval-class: OWNER classes=baseline,core-interface files=2\n",
        id="baseline-and-core",
    ),
    pytest.param(
        {},
        {"packages/tl-modules/cost/src/tl_mod_cost/x.py": "x = 1\n"},
        1,
        "OWNER money packages/tl-modules/cost/src/tl_mod_cost/x.py\n"
        "approval-class: OWNER classes=money files=1\n",
        id="money",
    ),
    pytest.param(
        {},
        {"packages/tl-modules/route/src/tl_mod_route/names.py": 'VIEW = "route.view"\n'},
        1,
        "OWNER access packages/tl-modules/route/src/tl_mod_route/names.py\n"
        "approval-class: OWNER classes=access files=1\n",
        id="access-words-of-a-module",
    ),
    pytest.param(
        {},
        {"notes.txt": "x\n"},
        1,
        "OWNER unlisted notes.txt\napproval-class: OWNER classes=unlisted files=1\n",
        id="fails-closed-on-an-unlisted-path",
    ),
    pytest.param(
        {},
        {"packages/tl-api/tests/test_a.py": "@pytest.mark.xfail\ndef test_a():\n    pass\n"},
        1,
        "OWNER test-weakening packages/tl-api/tests/test_a.py\n"
        "approval-class: OWNER classes=test-weakening,tests files=1\n",
        id="a-new-xfail",
    ),
    pytest.param(
        {},
        {"packages/tl-api/src/tl_api/x.py": "MCP_ACTIONS = ()\n"},
        1,
        "OWNER allow-list packages/tl-api/src/tl_api/x.py\n"
        "approval-class: OWNER classes=allow-list,src files=1\n",
        id="allow-list-entry",
    ),
    pytest.param(
        {WALK: "ROWS = [1]\n"},
        {WALK: "ROWS = [1]\nMORE = [2]\n"},
        0,
        "approval-class: AUTO classes=tests files=1\n",
        id="a-walk-file-that-only-grows-is-auto",
    ),
    pytest.param(
        {WALK: "ROWS = [1, 2]\n"},
        {WALK: "ROWS = [1]\n"},
        1,
        f"OWNER security {WALK}\napproval-class: OWNER classes=security files=1\n",
        id="a-walk-file-that-loses-a-line-is-owner",
    ),
]


@pytest.mark.parametrize(("base_files", "files", "code", "out"), CASES)
def test_the_verdict_and_the_protected_lines(
    tmp_path: Path, base_files: dict[str, str], files: dict[str, str], code: int, out: str
) -> None:
    done = _run(tmp_path, base_files, files)
    assert (done.returncode, done.stdout) == (code, out), done.stderr


def test_a_merge_into_main_is_the_owners(tmp_path: Path) -> None:
    done = _run(tmp_path, {}, {"docs/a.md": "a\n"}, base="main")
    assert done.returncode == 1
    assert done.stdout == (
        "OWNER main-merge main\napproval-class: OWNER classes=docs,main-merge files=2\n"
    )


def test_usage_and_unknown_refs_exit_2(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "dev").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "trunk")
    _write(repo, {"README.md": "base\n"})
    script = repo / "dev" / "approval-class.sh"
    script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    for args in ([], ["trunk"], ["trunk", "nope"]):
        done = subprocess.run(
            ["bash", str(script), *args],
            cwd=repo,
            env=ENV,
            check=False,
            capture_output=True,
            text=True,
        )
        assert done.returncode == 2, args
