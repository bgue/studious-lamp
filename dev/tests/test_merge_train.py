"""dev/merge-train.sh on fixture git repos in tmp_path (P2-TOOLS-T7).

The fixture is one worktree on the integration branch `p2/x`, with a seeded merge commit (its
trailers are the repository convention the train copies). Three unit branches are cut from the
same base: `p2/x-a` and `p2/x-b` touch their own files (clean); `p2/x-conf` changes `f.txt`, which
the integration branch also changed, so it conflicts. Nothing heavy runs: git only.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "dev" / "merge-train.sh"
ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}
SEED_TRAILERS = (
    "Co-Authored-By: Fixture Author <fixture@example.invalid>\n"
    "Claude-Session: https://example.invalid/session/fixture\n"
)


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=ENV, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def train(wt: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=wt,
        env=ENV,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    wt = tmp_path / "wt"
    wt.mkdir()
    git(wt, "init", "-q", "-b", "main")
    (wt / "f.txt").write_text("base\n")
    git(wt, "add", "f.txt")
    git(wt, "commit", "-q", "-m", "base")
    git(wt, "branch", "p2/x")
    git(wt, "branch", "p2/x-a")
    git(wt, "branch", "p2/x-b")
    git(wt, "branch", "p2/x-conf")

    git(wt, "checkout", "-q", "p2/x-a")
    (wt / "a.txt").write_text("a\n")
    git(wt, "add", "a.txt")
    git(wt, "commit", "-q", "-m", "unit a")

    git(wt, "checkout", "-q", "p2/x-b")
    (wt / "b.txt").write_text("b\n")
    git(wt, "add", "b.txt")
    git(wt, "commit", "-q", "-m", "unit b")

    git(wt, "checkout", "-q", "p2/x-conf")
    (wt / "f.txt").write_text("conf\n")
    git(wt, "commit", "-q", "-am", "unit conf")

    git(wt, "checkout", "-q", "p2/x")
    (wt / "f.txt").write_text("integration\n")
    git(wt, "commit", "-q", "-am", "integration change to f")

    git(wt, "checkout", "-q", "-b", "p2/x-seed")
    (wt / "seed.txt").write_text("seed\n")
    git(wt, "add", "seed.txt")
    git(wt, "commit", "-q", "-m", "seed")
    git(wt, "checkout", "-q", "p2/x")
    message = wt.parent / "seed-message.txt"
    message.write_text(f"P2-X: merge seed\n\n{SEED_TRAILERS}")
    git(wt, "merge", "-q", "--no-ff", "-F", str(message), "p2/x-seed")
    return wt


def test_dry_run_orders_and_pins_clean_and_conflict(repo: Path) -> None:
    before = git(repo, "rev-parse", "p2/x")
    branches_before = git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
    done = train(
        repo, "--dry-run", "--worktree", str(repo), "p2/x", "p2/x-a", "p2/x-conf", "p2/x-b"
    )
    assert done.returncode == 1, done.stderr
    assert done.stdout.splitlines() == [
        "order: p2/x-a p2/x-conf p2/x-b",
        "would-merge p2/x-a",
        "conflict p2/x-conf f.txt",
        "would-merge p2/x-b",
        "train: STOPPED (dry-run, nothing changed)",
    ]
    assert git(repo, "rev-parse", "p2/x") == before
    assert (
        git(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
        == branches_before
    )
    assert git(repo, "status", "--porcelain") == ""


def test_dry_run_clean_train_passes(repo: Path) -> None:
    done = train(repo, "--dry-run", "--worktree", str(repo), "p2/x", "p2/x-a", "p2/x-b")
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "order: p2/x-a p2/x-b",
        "would-merge p2/x-a",
        "would-merge p2/x-b",
        "train: PASS (dry-run, nothing changed)",
    ]


def test_full_train_merges_in_order_with_message_and_trailers(repo: Path) -> None:
    done = train(repo, "--worktree", str(repo), "p2/x", "p2/x-b", "p2/x-a")
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert len(lines) == 3
    assert re.fullmatch(r"merged p2/x-b [0-9a-f]{7}", lines[0])
    assert re.fullmatch(r"merged p2/x-a [0-9a-f]{7}", lines[1])
    assert lines[2] == "train: PASS"
    assert git(repo, "status", "--porcelain") == ""

    # Two train merges on top of the seed merge, each a real merge (--no-ff) of its unit branch.
    head = git(repo, "rev-parse", "HEAD")
    assert git(repo, "rev-list", "--parents", "-n", "1", "HEAD").split()[1:] == [
        git(repo, "rev-parse", "HEAD^1"),
        git(repo, "rev-parse", "p2/x-a"),
    ]
    assert git(repo, "log", "-1", "--format=%s", "HEAD") == "P2-X: merge a"
    assert git(repo, "log", "-1", "--format=%s", "HEAD^1") == "P2-X: merge b"
    assert git(repo, "log", "-1", "--format=%B", head).splitlines() == [
        "P2-X: merge a",
        "",
        *SEED_TRAILERS.strip().splitlines(),
    ]


def test_stop_at_first_conflict_leaves_tree_clean(repo: Path) -> None:
    done = train(repo, "--worktree", str(repo), "p2/x", "p2/x-a", "p2/x-conf", "p2/x-b")
    assert done.returncode == 1, done.stderr
    lines = done.stdout.splitlines()
    assert len(lines) == 3
    assert re.fullmatch(r"merged p2/x-a [0-9a-f]{7}", lines[0])
    assert lines[1] == "conflict p2/x-conf f.txt"
    assert lines[2] == "train: STOPPED"
    assert git(repo, "status", "--porcelain") == ""
    assert not (repo / ".git" / "MERGE_HEAD").exists()
    # The clean branch merged before the conflict stays merged; the one after it is not tried.
    assert (repo / "a.txt").exists()
    assert not (repo / "b.txt").exists()


@pytest.mark.parametrize(
    ("setup", "args", "message"),
    [
        ("dirty", ["p2/x", "p2/x-a"], "refused: dirty tree"),
        ("none", ["p2/x", "p2/x-nope"], "refused: missing branch: p2/x-nope"),
        ("none", ["main", "p2/x-a"], "refused: main is never a train target"),
        ("none", ["p2/x", "main"], "refused: main is never merged by a train"),
    ],
)
def test_refusals(repo: Path, setup: str, args: list[str], message: str) -> None:
    if setup == "dirty":
        (repo / "f.txt").write_text("dirty\n")
    before = git(repo, "rev-parse", "HEAD")
    done = train(repo, "--worktree", str(repo), *args)
    assert done.returncode == 2
    assert done.stderr.strip().startswith(message)
    assert done.stdout == ""
    assert git(repo, "rev-parse", "HEAD") == before


def test_refuses_train_when_worktree_is_on_another_branch(repo: Path) -> None:
    git(repo, "checkout", "-q", "p2/x-a")
    done = train(repo, "--worktree", str(repo), "p2/x", "p2/x-b")
    assert done.returncode == 2
    assert "not p2/x" in done.stderr
