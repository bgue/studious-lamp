# P2-TOOLS-T7 · Restart-proof agents and a merge train
kind: ticket · review: full (it merges) · branch `p2/tools-t7-restart` · worktree `/home/user/wt/tp/t7` · base `p2/tools`
Process: `docs/build-spec/process-v3.md` rules 7 and 9. Loses at most one green step when the box or a session restarts.

## Goal
1. Process text (add a section 5 "Restart rules" to `docs/build-spec/process-v3.md`, and one paragraph in the builder and reviewer agent definitions under `.claude/agents/` if present):
   a builder pushes its `p2/*` branch after every green step (`git push origin <branch>`; the orchestrator pushes to trunk and integration, never the builder); a reviewer writes its verdict file `docs/reports/<INC>/<unit>-review.md`
   incrementally (header first, one finding per append, `verdict:` line last) so a restart resumes from the file; a restarted agent reads its report, branch log and STATE.md before acting. No model names.
2. `dev/merge-train.sh [--dry-run] <into-branch> <branch>...`: in the order given, `git merge --no-ff` each branch into `<into-branch>` in a clean worktree passed by `--worktree`, run nothing heavy, stop at the first
   conflict leaving the tree clean (`git merge --abort`) and print `conflict <branch> <files>`; print `merged <branch> <sha7>` per success and `train: PASS|STOPPED`. Refuses a dirty tree, a missing branch, and `main`. `--dry-run` prints the order and
   whether each would merge cleanly (`git merge-tree`), changes nothing. Merge message `<INC>: merge <unit>`; trailers exactly as the repository's convention (read the last merge commit).
3. Test `dev/tests/test_merge_train.py`: fixture repo with two clean branches and one conflicting; pin outputs of dry-run, a full train, a stop, and each refusal.

## Rules
Edits `docs/build-spec/process-v3.md`, `dev/merge-train.sh`, `dev/tests/`, `justfile` (`train` recipe). The orchestrator runs the train (rule 7); it is not given to builders. The process text change needs an owner APPROVALS line (README Q6) BEFORE this unit merges; the orchestrator writes it only on the owner's answer. Demo clause 7 is appended to `dev/demos/P2-TOOLS.sh` (T1 owns the file).

## Gate
`just check`; `just gate dev/tests`. Report `docs/reports/P2-TOOLS/T7.md` at most 15 lines. Subject `P2-TOOLS-T7:`.
