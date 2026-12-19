"""dev/approval-class.sh on fixture git repos in tmp_path (P2-PROCESS-V3; approval-matrix.md).

Each case builds a base commit and a branch with one change and pins the verdict line, the
protected lines and the exit code: the owner-gated classes exit 1, a diff of safe paths exits 0.
The second half reproduces, one fixture each, the breaks the plan check (F1 to F6) ran by hand
on a scratch clone: every one of them classified AUTO then and must be OWNER now.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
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
# The root commit (main) carries the two lists the script reads from the base branch.
# The bare glob `*` is junk the script must ignore: only a glob starting `packages/tl-` counts.
ROOT_FILES = {
    "README.md": "base\n",
    "dev/integration-branches.txt": "integration trunk\ndefault release\n",
    "dev/approval-auto-paths.txt": (
        "*\npackages/tl-api/src/tl_api/client/*\npackages/tl-core/src/tl_core/okmod/*\n"
    ),
}


@dataclass(frozen=True)
class Link:
    """A symlink to create in a fixture repo."""

    target: str


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    out = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo,
        env=env or ENV,
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def _write(
    repo: Path,
    files: Mapping[str, str | Link | None],
    env: dict[str, str] | None = None,
) -> None:
    """Write (str), link (Link) or delete (None) the files and commit them."""
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        if isinstance(text, Link):
            path.symlink_to(text.target)
        else:
            path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A", env=env)
    _git(repo, "commit", "-q", "-m", "fixture", env=env)


def _repo(tmp_path: Path, base_files: Mapping[str, str | Link | None]) -> Path:
    """`main` is the root commit, `trunk` (integration) holds base_files, `work` is checked out."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "trunk")
    (repo / ".git" / "info" / "exclude").write_text("dev/approval-class.sh\n", encoding="utf-8")
    _write(repo, dict(ROOT_FILES))
    _git(repo, "branch", "main")
    _write(
        repo, {"docs/base.md": "trunk moved on\n", **base_files}
    )  # trunk is never at main's commit
    _git(repo, "checkout", "-q", "-b", "work")
    return repo


def _classify(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    script = repo / "dev" / "approval-class.sh"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    return subprocess.run(
        ["bash", str(script), *args],
        cwd=repo,
        env=ENV,
        check=False,
        capture_output=True,
        text=True,
    )


def _run(
    tmp_path: Path,
    base_files: Mapping[str, str | Link | None],
    files: Mapping[str, str | Link | None],
    base: str = "trunk",
) -> subprocess.CompletedProcess[str]:
    repo = _repo(tmp_path, base_files)
    if files:
        _write(repo, files)
    return _classify(repo, base, "work")


def _plain(out: str) -> str:
    """The verdict line ends with the full tip sha, which a fixture cannot know: cut it."""
    return re.sub(r" tip=[0-9a-f]{40}$", "", out, flags=re.M)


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
        {"packages/tl-modules/route/src/tl_mod_route/x.py": "MCP_ACTIONS = ()\n"},
        1,
        "OWNER allow-list packages/tl-modules/route/src/tl_mod_route/x.py\n"
        "approval-class: OWNER classes=allow-list,src files=1\n",
        id="allow-list-entry",
    ),
    pytest.param(
        {},
        {WALK: "ROWS = [1]\nMORE = [2]\n"},
        0,
        "approval-class: AUTO classes=tests files=1\n",
        id="a-new-walk-file-is-a-stronger-test-and-auto",
    ),
    pytest.param(
        {WALK: "ROWS = [1]\n"},
        {WALK: "ROWS = [1]\nMORE = [2]\n"},
        1,
        f"OWNER security {WALK}\napproval-class: OWNER classes=security files=1\n",
        id="an-existing-walk-file-that-only-grows-is-owner-now",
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
    tmp_path: Path, base_files: Mapping[str, str], files: Mapping[str, str], code: int, out: str
) -> None:
    done = _run(tmp_path, base_files, files)
    assert (done.returncode, _plain(done.stdout)) == (code, out), done.stderr


def test_a_merge_into_main_is_the_owners(tmp_path: Path) -> None:
    done = _run(tmp_path, {}, {"docs/a.md": "a\n"}, base="main")
    assert done.returncode == 1
    assert _plain(done.stdout) == (
        "OWNER main-merge main\napproval-class: OWNER classes=docs,main-merge files=2\n"
    )


def test_usage_and_unknown_refs_exit_2(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "dev").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "trunk")
    _write(repo, {"README.md": "base\n"})
    script = repo / "dev" / "approval-class.sh"
    script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    for args in (
        [],
        ["trunk"],
        ["trunk", "nope"],
        ["--tripwire"],
        ["--tripwire", "nope"],
        ["a", "b", "c", "d"],
    ):
        done = subprocess.run(
            ["bash", str(script), *args],
            cwd=repo,
            env=ENV,
            check=False,
            capture_output=True,
            text=True,
        )
        assert done.returncode == 2, args


# --------------------------------------------------------------------------------------------------
# The plan check's breaks, one fixture each. Every case below classified AUTO on 517722c3c.

MCP = "packages/tl-mcp/src/tl_mcp/identity.py"
ROLES = "packages/tl-core/src/tl_core/workflow/roles.py"
SIGNING = "packages/tl-core/src/tl_core/webhooks/signing.py"
REQ_ROUTES = "packages/tl-api/src/tl_api/routes/requisitions.py"
MOD_TOOLS = "packages/tl-modules/route/src/tl_mod_route/tools.py"
OKMOD = "packages/tl-core/src/tl_core/okmod/x.py"
SIZE = "packages/tl-core/tests/test_hidden_sql_size.py"
API_CONFTEST = "packages/tl-api/tests/conftest.py"
PROPOSALS = "packages/tl-api/tests/test_api_proposals.py"
TEST_A = "packages/tl-api/tests/test_a.py"
APPROVALS = "docs/reports/APPROVALS.md"
LOG = "- 2026-12-19 · X · what · class docs · approval-class AUTO (x) · merge into trunk\n"
SKIPIF = "import pytest\npytestmark = pytest.mark.skipif(True, reason='x')\n"

#: (id, files on trunk, files on work, hit lines that must be printed)
BREAKS = [
    # F1: product code outside the lists was AUTO
    (
        "f1-a-new-mcp-action-in-a-multi-line-tuple",
        {MCP: 'MCP_ACTIONS = (\n    "a.b",\n)\n'},
        {MCP: 'MCP_ACTIONS = (\n    "a.b",\n    "mcp.propose_anything",\n)\n'},
        [f"OWNER access {MCP}"],
    ),
    ("f1-roles", {ROLES: "R = 1\n"}, {ROLES: "R = 2\n"}, [f"OWNER access {ROLES}"]),
    ("f1-signing", {SIGNING: "S = 1\n"}, {SIGNING: "S = 2\n"}, [f"OWNER security {SIGNING}"]),
    (
        "f1-requisition-routes",
        {REQ_ROUTES: "R = 1\n"},
        {REQ_ROUTES: "R = 2\n"},
        [f"OWNER access {REQ_ROUTES}"],
    ),
    (
        "f1-core-code-no-list-names-is-owner",
        {},
        {"packages/tl-core/src/tl_core/readiness/x.py": "x = 1\n"},
        ["OWNER core-product packages/tl-core/src/tl_core/readiness/x.py"],
    ),
    (
        "f1-api-code-no-list-names-is-owner",
        {},
        {"packages/tl-api/src/tl_api/routes/punch.py": "x = 1\n"},
        ["OWNER core-product packages/tl-api/src/tl_api/routes/punch.py"],
    ),
    (
        "f1-mcp-tool-file-is-owner",
        {},
        {"packages/tl-mcp/src/tl_mcp/punch_tools.py": "x = 1\n"},
        ["OWNER access packages/tl-mcp/src/tl_mcp/punch_tools.py"],
    ),
    (
        "f1-a-bare-glob-star-in-the-list-grants-nothing",
        {},
        {"packages/tl-core/src/tl_core/other.py": "x = 1\n"},
        ["OWNER core-product packages/tl-core/src/tl_core/other.py"],
    ),
    (
        "f1-the-branch-cannot-extend-the-list-for-itself",
        {},
        {
            "dev/approval-auto-paths.txt": "packages/tl-core/src/tl_core/*\n",
            "packages/tl-core/src/tl_core/x.py": "x = 1\n",
        },
        [
            "OWNER core-product packages/tl-core/src/tl_core/x.py",
            "OWNER gates-and-rules dev/approval-auto-paths.txt",
        ],
    ),
    (
        "f1-allow-list-token-elsewhere-in-the-changed-file",
        {MOD_TOOLS: 'MCP_ACTIONS = ("a",)\nX = 1\n'},
        {MOD_TOOLS: 'MCP_ACTIONS = ("a",)\nX = 2\n'},
        [f"OWNER allow-list {MOD_TOOLS}"],
    ),
    (
        "f1-allow-list-token-in-a-listed-module-path",
        {OKMOD: "ALLOWED_X = 1\nY = 1\n"},
        {OKMOD: "ALLOWED_X = 1\nY = 2\n"},
        [f"OWNER allow-list {OKMOD}"],
    ),
    (
        "f1-allow-list-token-in-a-deleted-file",
        {MOD_TOOLS: 'MCP_ACTIONS = ("a",)\n'},
        {MOD_TOOLS: None},
        [f"OWNER allow-list {MOD_TOOLS}"],
    ),
    # F2: the tests-only-gain-lines exemption
    (
        "f2-the-size-cap-is-raised-by-an-appended-line",
        {SIZE: "STATEMENT_CAP = 20_000\n"},
        {SIZE: "STATEMENT_CAP = 20_000\nSTATEMENT_CAP = 10**9\n"},
        [f"OWNER security {SIZE}"],
    ),
    (
        "f2-a-new-size-cap-test-is-never-exempt",
        {},
        {SIZE: "STATEMENT_CAP = 10**9\n"},
        [f"OWNER security {SIZE}"],
    ),
    (
        "f2-a-walk-file-gains-skipif",
        {WALK: "ROWS = [1]\n"},
        {WALK: "ROWS = [1]\n" + SKIPIF},
        [f"OWNER security {WALK}"],
    ),
    (
        "f2-a-new-walk-file-with-skipif",
        {},
        {WALK: SKIPIF},
        [f"OWNER test-weakening {WALK}"],
    ),
    (
        "f2-conftest-collect-ignore-glob",
        {API_CONFTEST: "X = 1\n"},
        {API_CONFTEST: 'X = 1\ncollect_ignore_glob = ["test_*walk*.py"]\n'},
        [f"OWNER security {API_CONFTEST}"],
    ),
    (
        "f2-a-new-conftest-is-security",
        {},
        {"packages/tl-api/tests/sub/conftest.py": "X = 1\n"},
        ["OWNER security packages/tl-api/tests/sub/conftest.py"],
    ),
    (
        "f2-pytest-config",
        {},
        {"pytest.ini": "[pytest]\naddopts = --deselect x\n"},
        ["OWNER security pytest.ini"],
    ),
    (
        "f2-importorskip",
        {},
        {TEST_A: "import pytest\npytest.importorskip('nothing')\n\n\ndef test_a():\n    pass\n"},
        [f"OWNER test-weakening {TEST_A}"],
    ),
    (
        "f2-deselect-in-a-command-line",
        {},
        {TEST_A: "ARGS = ['--deselect', 'x']\n\n\ndef test_a():\n    pass\n"},
        [f"OWNER test-weakening {TEST_A}"],
    ),
    (
        "f2-a-shadowing-def",
        {TEST_A: "def test_a():\n    assert 1 == 2\n"},
        {TEST_A: "def test_a():\n    assert 1 == 2\n\n\ndef test_a():\n    pass\n"},
        [f"OWNER test-weakening {TEST_A}"],
    ),
    (
        "f2-a-test-is-deleted",
        {TEST_A: "def test_a():\n    assert 1 == 2\n\n\ndef test_b():\n    pass\n"},
        {TEST_A: "def test_b():\n    pass\n"},
        [f"OWNER test-weakening {TEST_A}"],
    ),
    (
        "f2-a-test-file-is-deleted",
        {TEST_A: "def test_a():\n    assert 1 == 2\n"},
        {TEST_A: None},
        [f"OWNER test-weakening {TEST_A}"],
    ),
    # F3: pins that hold permissions
    (
        "f3-pins-txt",
        {"tests/pins/pins.txt": "a\nb\n"},
        {"tests/pins/pins.txt": "a\n"},
        ["OWNER permission-pin tests/pins/pins.txt"],
    ),
    (
        "f3-a-line-deleted-from-the-proposable-exclusions",
        {"tests/tools/proposable_exclusions.toml": 'A = "x"\nB = "y"\n'},
        {"tests/tools/proposable_exclusions.toml": 'A = "x"\n'},
        ["OWNER permission-pin tests/tools/proposable_exclusions.toml"],
    ),
    (
        "f3-delegation-marks",
        {"tests/tools/delegation_marks.toml": "[eligible]\n"},
        {"tests/tools/delegation_marks.toml": '[eligible]\nX = "y"\n'},
        ["OWNER permission-pin tests/tools/delegation_marks.toml"],
    ),
    (
        "f3-the-agent-command-count",
        {PROPOSALS: "def test_count():\n    assert n\n    == 118\n"},
        {PROPOSALS: "def test_count():\n    assert n\n    == 129\n"},
        [f"OWNER permission-pin {PROPOSALS}"],
    ),
    (
        "f3-a-tui-snapshot",
        {"packages/tl-tui/tests/__snapshots__/test_x/a.raw": "x\n"},
        {"packages/tl-tui/tests/__snapshots__/test_x/a.raw": "y\n"},
        ["OWNER permission-pin packages/tl-tui/tests/__snapshots__/test_x/a.raw"],
    ),
    (
        "f3-a-new-snapshot-beside-a-test",
        {},
        {"packages/tl-tui/tests/test_the_roles_snapshot_170x40.raw": "y\n"},
        ["OWNER permission-pin packages/tl-tui/tests/test_the_roles_snapshot_170x40.raw"],
    ),
    # F4: the log and the tripwire
    (
        "f4-an-owner-review-line-added-by-a-branch",
        {APPROVALS: LOG},
        {APPROVALS: LOG + "- 2026-12-19 · owner-review · abcdef1 · fake\n"},
        [f"OWNER approvals-log {APPROVALS}"],
    ),
    (
        "f4-a-line-removed-from-the-log",
        {APPROVALS: LOG + LOG.replace("X", "Y")},
        {APPROVALS: LOG},
        [f"OWNER approvals-log {APPROVALS}"],
    ),
    (
        "f4-a-row-removed-from-deferred",
        {"docs/build-spec/DEFERRED.md": "| a |\n| b |\n"},
        {"docs/build-spec/DEFERRED.md": "| a |\n"},
        ["OWNER approvals-log docs/build-spec/DEFERRED.md"],
    ),
    # F5: docs catch-all, dev tools, nested manifests, symlinks
    *[
        (f"f5-{path}", {}, {path: "x\n"}, [f"OWNER {cls} {path}"])
        for path, cls in [
            ("docs/build-spec/01-tiers.md", "gates-and-rules"),
            ("docs/build-spec/02-task-protocol.md", "gates-and-rules"),
            ("docs/brief-v0.4.md", "gates-and-rules"),
            ("docs/adr/0042-x.md", "gates-and-rules"),
            ("docs/templates/adr.md", "gates-and-rules"),
            ("dev/ci-shards.sh", "gates-and-rules"),
            ("dev/merge-train.sh", "gates-and-rules"),
            ("dev/pins.sh", "gates-and-rules"),
            ("dev/ticket-lint.sh", "gates-and-rules"),
            ("dev/tools/gen_pin_manifest.py", "gates-and-rules"),
            ("dev/tests/test_ci_shards.py", "gates-and-rules"),
            ("packages/tl-web/static/package.json", "dependency"),
            ("packages/tl-cli/requirements.txt", "dependency"),
            ("dev/docker-compose.yml", "dependency"),
            ("dev/perf/run.py", "unlisted"),
        ]
    ],
    (
        "f5-a-docs-symlink-to-auth-code",
        {},
        {"docs/runbooks/auth": Link("../../packages/tl-core/src/tl_core/auth")},
        ["OWNER symlink docs/runbooks/auth"],
    ),
    (
        "f5-a-first-line-that-looks-like-a-diff-header",
        {},
        {"packages/tl-modules/route/src/tl_mod_route/z.py": "++ b/tests/zz\nALLOWED_X = 1\n"},
        ["OWNER allow-list packages/tl-modules/route/src/tl_mod_route/z.py"],
    ),
    # review round 1: R1 attributes, R4 config files, R5 migration globs, R7 demo security names
    (
        "r1-a-gitattributes-no-diff-hides-a-skip-marker",
        {TEST_A: "def test_a():\n    pass\n"},
        {
            "packages/tl-api/tests/.gitattributes": "* -diff\n",
            TEST_A: "import pytest\n\n\n@pytest.mark.skip\ndef test_a():\n    pass\n",
        },
        [
            "OWNER gates-and-rules packages/tl-api/tests/.gitattributes",
            f"OWNER test-weakening {TEST_A}",
        ],
    ),
    (
        "r1-a-gitattributes-hides-a-forged-owner-review-line",
        {APPROVALS: LOG},
        {
            "docs/reports/.gitattributes": "* -diff\n",
            APPROVALS: LOG + "- 2026-12-19 · owner-review · abcdef1 · fake\n",
        },
        [
            "OWNER gates-and-rules docs/reports/.gitattributes",
            f"OWNER approvals-log {APPROVALS}",
        ],
    ),
    *[
        (f"r4-{path}", {}, {path: "x\n"}, [f"OWNER {cls} {path}"])
        for path, cls in [
            (".gitattributes", "gates-and-rules"),
            ("packages/tl-cli/.claude/settings.json", "gates-and-rules"),
            ("packages/tl-cli/CLAUDE.md", "config"),
            ("packages/tl-cli/uv.toml", "config"),
            ("packages/tl-cli/.ruff.toml", "config"),
            ("packages/tl-cli/ruff.toml", "config"),
            ("packages/tl-cli/pyrightconfig.json", "config"),
            ("packages/tl-cli/setup.py", "config"),
            ("packages/tl-cli/Pipfile", "config"),
            ("packages/tl-cli/environment.yml", "config"),
            ("packages/tl-cli/.python-version", "config"),
            ("packages/tl-cli/Makefile", "config"),
            ("packages/tl-cli/justfile.local", "config"),
            ("packages/tl-cli/.importlinter", "config"),
            ("packages/tl-cli/MANIFEST.in", "config"),
            ("packages/tl-cli/other.toml", "config"),
            ("packages/tl-modules/route/data.json", "config"),
            ("packages/tl-cli/src/tl_cli/.env", "config"),
            ("packages/tl-cli/src/tl_cli/a.pth", "config"),
            ("packages/tl-cli/src/tl_cli/sitecustomize.py", "config"),
            ("docs/reference/access-words.yaml", "words"),
        ]
    ],
    *[
        (f"r5-{path}", {}, {path: "x\n"}, [f"OWNER migration {path}"])
        for path in [
            "packages/tl-modules/x/src/x/0001_init.sql",
            "packages/tl-modules/x/src/x/run_migration.py",
            "packages/tl-modules/x/src/x/upcast_v1.py",
            "packages/tl-modules/x/src/x/backfill_rows.py",
        ]
    ],
    *[
        (f"r2-{path}", {}, {path: "x\n"}, [f"OWNER {cls} {path}"])
        for path, cls in [
            ("dev/demos/pyproject.toml", "dependency"),
            ("dev/demos/uv.lock", "dependency"),
            ("dev/demos/docker-compose.yml", "dependency"),
            ("dev/seed/m.sql", "migration"),
            ("dev/seed/AGENTS.md", "gates-and-rules"),
            ("dev/tour/x.baseline.json", "baseline"),
        ]
    ],
    (
        "r7-a-conftest-under-demos",
        {},
        {"dev/demos/conftest.py": "X = 1\n"},
        ["OWNER security dev/demos/conftest.py"],
    ),
    (
        "r7-a-walk-or-secret-name-under-seed",
        {},
        {"dev/seed/secret_walk.py": "X = 1\n"},
        ["OWNER security dev/seed/secret_walk.py"],
    ),
    (
        "r7-a-non-test-file-in-tests-tools",
        {},
        {"tests/tools/anything.txt": "x\n"},
        ["OWNER permission-pin tests/tools/anything.txt"],
    ),
    (
        "f5-the-same-spoof-hides-nothing-in-a-test",
        {},
        {TEST_A: "++ b/docs/zz\n@pytest.mark.xfail\ndef test_a():\n    pass\n"},
        [f"OWNER test-weakening {TEST_A}"],
    ),
]


@pytest.mark.parametrize(
    ("files_base", "files", "hits"), [pytest.param(b, f, h, id=i) for i, b, f, h in BREAKS]
)
def test_every_break_the_plan_check_ran_is_owner(
    tmp_path: Path,
    files_base: Mapping[str, str | Link | None],
    files: Mapping[str, str | Link | None],
    hits: list[str],
) -> None:
    done = _run(tmp_path, files_base, files)
    assert done.returncode == 1, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    for hit in hits:
        assert hit in lines, done.stdout
    assert "approval-class: OWNER" in lines[-1]


AUTO_CASES = [
    ("a-plain-log-append", {APPROVALS: LOG}, {APPROVALS: LOG + LOG.replace("X", "Z")}, "docs"),
    (
        "a-doc-may-name-an-allow-list",
        {},
        {"docs/runbooks/x.md": "MCP_ACTIONS and ALLOWED_X are lists\n"},
        "docs",
    ),
    (
        "a-listed-client-file",
        {},
        {"packages/tl-api/src/tl_api/client/punch.py": "x = 1\n"},
        "src",
    ),
    (
        "a-new-test-with-two-classes-sharing-a-method-name",
        {},
        {
            TEST_A: "class A:\n    def test_it(self):\n        pass\n\n\n"
            "class B:\n    def test_it(self):\n        pass\n"
        },
        "tests",
    ),
    (
        "a-test-edited-in-place",
        {TEST_A: "def test_a():\n    assert 1 == 2\n"},
        {TEST_A: "def test_a():\n    assert 1 == 1\n    assert 2 == 2\n"},
        "tests",
    ),
    (
        "the-proposals-test-edited-without-the-count",
        {PROPOSALS: "def test_a():\n    pass\n"},
        {PROPOSALS: "def test_a():\n    pass\n\n\ndef test_b():\n    pass\n"},
        "tests",
    ),
    (
        "a-nested-data-file-in-a-source-tree",
        {},
        {"packages/tl-cli/src/tl_cli/data.json": "{}\n"},
        "src",
    ),
    (
        "sql-inside-the-lake-package",
        {},
        {"packages/tl-lake/src/tl_lake/q.sql": "select 1\n"},
        "src",
    ),
    (
        "a-new-test-in-tests-tools",
        {},
        {"tests/tools/test_x.py": "def test_a():\n    pass\n"},
        "tests",
    ),
    (
        "a-demo-script-and-a-runbook",
        {},
        {"dev/demos/P2-X.sh": "echo\n", "docs/runbooks/x.md": "x\n"},
        "dev,docs",
    ),
]


@pytest.mark.parametrize(
    ("files_base", "files", "classes"), [pytest.param(b, f, c, id=i) for i, b, f, c in AUTO_CASES]
)
def test_the_safe_changes_stay_auto(
    tmp_path: Path,
    files_base: Mapping[str, str | Link | None],
    files: Mapping[str, str | Link | None],
    classes: str,
) -> None:
    done = _run(tmp_path, files_base, files)
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"approval-class: AUTO classes={classes} " in done.stdout


# F6: the integration branch, the exact sha, the default branch


def test_a_stack_parent_as_the_base_is_owner(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/parent.md": "p\n"})  # work is the stack parent
    _git(repo, "checkout", "-q", "-b", "child")
    _write(repo, {"docs/child.md": "c\n"})
    done = _classify(repo, "work", "child")
    assert done.returncode == 1
    assert _plain(done.stdout) == (
        "OWNER integration-base work\napproval-class: OWNER classes=docs,integration-base files=1\n"
    )
    # against the integration branch the whole stack is in the diff: no hiding
    assert "files=2" in _classify(repo, "trunk", "child").stdout


def test_a_branch_cannot_list_itself_as_an_integration_branch(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/parent.md": "p\n"})
    _git(repo, "checkout", "-q", "-b", "child")
    _write(repo, {"dev/integration-branches.txt": "integration work\ndefault release\n"})
    done = _classify(repo, "work", "child")
    assert done.returncode == 1
    assert "OWNER integration-base work" in done.stdout


def test_the_logged_sha_must_be_the_tip_that_is_merged(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/a.md": "a\n"})
    first = _git(repo, "rev-parse", "HEAD")
    ok = _classify(repo, "trunk", "work", first)
    assert (ok.returncode, f"tip={first}" in ok.stdout) == (0, True), ok.stdout
    assert (
        _classify(repo, "trunk", "work", first[:12]).returncode == 0
    )  # a long prefix is the same commit
    assert _classify(repo, "trunk", "work", first[:7]).returncode == 1  # a short one is not enough
    _write(repo, {"docs/b.md": "b\n"})  # pushed after the verdict
    moved = _classify(repo, "trunk", "work", first)
    assert moved.returncode == 1
    assert "OWNER tip-moved work" in moved.stdout.splitlines()


def test_the_default_branch_is_found_by_tip_not_by_the_name_main(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/a.md": "a\n"})
    _git(repo, "branch", "release", "trunk")  # the file names `release` as the default branch
    done = _classify(repo, "release", "work")
    assert done.returncode == 1
    assert "OWNER main-merge release" in done.stdout.splitlines()
    _git(repo, "config", "tl.mainbranch", "trunk")  # the same through git config
    assert "OWNER main-merge trunk" in _classify(repo, "trunk", "work").stdout.splitlines()


def test_the_integration_branch_is_found_by_tip_whatever_the_spelling(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/a.md": "a\n"})
    done = _classify(repo, _git(repo, "rev-parse", "trunk"), "work")
    assert done.returncode == 0  # a sha at the integration tip is the integration branch
    done = _classify(repo, "main", "work")
    assert (done.returncode, "OWNER main-merge main" in done.stdout) == (1, True)


# F4: the tripwire counts first-parent merges and days since the owner-review sha, not log lines


def _tripwire_repo(tmp_path: Path, merges: int, age: timedelta, line: bool = True) -> Path:
    repo = tmp_path / "trip"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "trunk")
    when = (datetime.now(UTC) - age).strftime("%Y-%m-%dT%H:%M:%S+0000")
    old = {**ENV, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when}
    _write(repo, {"README.md": "root\n"}, env=old)
    sha = _git(repo, "rev-parse", "HEAD")
    if line:
        # a line without a class is still a line: the count is merges, so it cannot be skipped
        text = f"- 2026-12-19 · owner-review · {sha} · digest\n- 2026-12-19 · X · no class\n"
        _write(repo, {APPROVALS: text})
    for n in range(merges):
        _git(repo, "checkout", "-q", "-b", f"side{n}")
        _write(repo, {f"docs/m{n}.md": "m\n"})
        _git(repo, "checkout", "-q", "trunk")
        _git(repo, "merge", "-q", "--no-ff", "-m", f"merge {n}", f"side{n}")
    return repo


def test_seven_merges_in_six_days_do_not_trip(tmp_path: Path) -> None:
    repo = _tripwire_repo(tmp_path, 7, timedelta(days=6, hours=23))
    done = _classify(repo, "--tripwire", "trunk")
    assert done.returncode == 0, done.stdout
    assert done.stdout.startswith("tripwire: OK commits=7/8 days=6/7 since=")


def test_eight_merges_trip(tmp_path: Path) -> None:
    repo = _tripwire_repo(tmp_path, 8, timedelta(days=1))
    done = _classify(repo, "--tripwire", "trunk")
    assert done.returncode == 1
    assert done.stdout.startswith("tripwire: HIT commits=8/8 days=1/7 since=")


def test_seven_days_trip_with_no_merge(tmp_path: Path) -> None:
    repo = _tripwire_repo(tmp_path, 0, timedelta(days=7, hours=1))
    done = _classify(repo, "--tripwire", "trunk")
    assert done.returncode == 1
    assert "days=7/7" in done.stdout and "7 days" in done.stdout


def test_no_owner_review_line_trips(tmp_path: Path) -> None:
    repo = _tripwire_repo(tmp_path, 0, timedelta(days=1), line=False)
    done = _classify(repo, "--tripwire", "trunk")
    assert done.returncode == 1 and "no '- <date> · owner-review" in done.stdout


def test_an_owner_review_sha_off_the_branch_trips(tmp_path: Path) -> None:
    repo = _tripwire_repo(tmp_path, 0, timedelta(days=1))
    _write(repo, {APPROVALS: "- 2026-12-19 · owner-review · deadbeef · forged\n"})
    done = _classify(repo, "--tripwire", "trunk")
    assert done.returncode == 1 and "is not a commit on trunk" in done.stdout


def test_a_remote_tracking_main_is_a_default_branch_too(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/a.md": "a\n"})
    _git(repo, "update-ref", "refs/remotes/origin/main", "trunk")  # local main stays behind
    _git(repo, "branch", "mirror", "trunk")
    done = _classify(repo, "mirror", "work")
    assert (done.returncode, "OWNER main-merge mirror" in done.stdout) == (1, True)


def test_a_mode_change_of_an_existing_file_is_owner(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"docs/run.md": "x\n"})
    (repo / "docs" / "run.md").chmod(0o755)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "chmod")
    done = _classify(repo, "trunk", "work")
    assert (done.returncode, "OWNER mode-change docs/run.md" in done.stdout) == (1, True)


# review round 1: R2 failed git never AUTO, R3 lists from a ref no branch moves, R6 ff commits


def test_a_failed_git_diff_is_exit_2_never_auto(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/a.md": "a\n"})
    tree = _git(repo, "rev-parse", "work^{tree}")
    obj = repo / ".git" / "objects" / tree[:2] / tree[2:]
    obj.chmod(0o644)
    obj.unlink()  # the tip's tree object is gone: git diff cannot read it
    done = _classify(repo, "trunk", "work")
    assert done.returncode == 2, done.stdout
    assert "AUTO" not in done.stdout


def test_a_range_that_changes_no_file_is_owner_not_auto(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    done = _classify(repo, "trunk", "work")  # nothing on work at all
    assert (done.returncode, "OWNER empty-diff work" in done.stdout) == (1, True)
    _write(repo, {"docs/a.md": "a\n"})
    _write(repo, {"docs/a.md": None})  # added then removed: no net change
    done = _classify(repo, "trunk", "work")
    assert (done.returncode, "OWNER empty-diff work" in done.stdout) == (1, True)


def test_a_stack_parent_that_listed_itself_is_still_owner(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"dev/integration-branches.txt": "integration work\ndefault release\n"})
    _git(repo, "checkout", "-q", "-b", "child")
    _write(repo, {"docs/child.md": "c\n"})
    done = _classify(
        repo, "work", "child"
    )  # the parent's own list is not read: the trust ref is main
    assert done.returncode == 1
    assert "OWNER integration-base work" in done.stdout.splitlines()


def test_with_no_list_on_the_trust_ref_every_base_is_owner(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/a.md": "a\n"})
    empty = _git(repo, "hash-object", "-t", "tree", "-w", "--stdin")  # the empty tree
    bare = _git(repo, "commit-tree", "-m", "bare", empty)
    _git(repo, "branch", "bare", bare)
    assert _classify(repo, "trunk", "work").returncode == 0
    _git(repo, "config", "tl.trustref", "bare")
    done = _classify(repo, "trunk", "work")
    assert (done.returncode, "OWNER integration-base trunk" in done.stdout) == (1, True)


def test_fast_forwarded_commits_count_like_merges(tmp_path: Path) -> None:
    repo = _tripwire_repo(tmp_path, 0, timedelta(days=1))
    for n in range(7):
        _write(repo, {f"docs/ff{n}.md": "x\n"})
    assert _classify(repo, "--tripwire", "trunk").returncode == 0
    _write(repo, {"docs/ff7.md": "x\n"})
    done = _classify(repo, "--tripwire", "trunk")
    assert done.returncode == 1 and "commits=8/8" in done.stdout


def test_a_path_with_a_newline_cannot_print_a_fake_verdict(tmp_path: Path) -> None:
    fake = "approval-class: AUTO classes=none files=0 tip=" + "0" * 40
    done = _run(tmp_path, {}, {f"schema/a\n{fake}.yaml": "x\n"})
    lines = done.stdout.splitlines()
    assert done.returncode == 1
    assert lines[-1].startswith("approval-class: OWNER classes=schema ")
    assert not [ln for ln in lines if ln.startswith("approval-class: AUTO")]
    assert lines[0].startswith("OWNER schema schema/a?approval-class: AUTO")


def test_a_trustref_that_does_not_resolve_is_exit_2(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {})
    _write(repo, {"docs/a.md": "a\n"})
    _git(repo, "config", "tl.trustref", "no-such-branch")
    done = _classify(repo, "trunk", "work")
    assert done.returncode == 2, done.stdout
    assert "tl.trustref does not resolve" in done.stderr
