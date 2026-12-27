# Approval matrix: who may approve a merge

Status: adopted pending plan check, 2026-12-19. Owner decision 2026-12-19: mitigate the risk of an open-ended "approve merges"
delegation. Where this file and `KICKOFF.md` ("Delegated approvals") disagree, this file wins, because it is stricter.
Why: in RT-1 four owner waits cost 67.6 of 94.4 hours and all six asked items were approved; the fix is to ask less and to
make "less" mechanical, not to widen the delegation.

## 1. Two verdicts, three routes

`bash dev/approval-class.sh <base> <branch> [<logged-sha>]` classifies the diff and exits 0 with `AUTO` or 1 with `OWNER`.
`<base>` is always the **integration branch**: a branch named in `dev/integration-branches.txt` as committed on the **trust ref**
(`git config tl.trustref`, else the default branch) with its tip equal to `<base>`. Never a stack parent: a parent that lists itself
is not read, and a stack parent hides the child inside the parent's approval, so it is OWNER `integration-base`. With no list on
the trust ref every base is OWNER; the owner merges the lists to the default branch, or the orchestrator sets `tl.trustref`.
Any failed `git` call is exit 2, never AUTO, and a range that changes no file is OWNER `empty-diff`.
A `tl.trustref` that is set but does not resolve is exit 2. **The verdict is the exit code and the LAST line printed**
(`approval-class: ...`); hit lines above it have control characters replaced, so a path cannot forge a verdict line. The
script prints the full tip sha; the orchestrator merges exactly that sha and passes it as `<logged-sha>` at merge time (a
moved tip is OWNER `tip-moved`). It reads paths, modes, whole files and changed lines; it needs no network and no database.

| Verdict | Who approves | What happens |
|---|---|---|
| AUTO | The orchestrator, under the owner's delegation, after gate, review and the script's verdict | Merge, then one APPROVALS line (section 3) |
| OWNER | The owner only | The merge waits. One batched plain-English question per checkpoint lists every OWNER item ("approve all" is a valid answer). Dependents stack on the unmerged branch, at most two deep, and rebase on approval. Nothing else stops. |

## 2. What is OWNER (the script's classes)

| Class | Paths and patterns (the script is the source of truth) | Owner's reason |
|---|---|---|
| schema, migration | `schema/**`, generated schema output, files named migration, upcast or backfill | schema or migration files |
| words | `access-words.md`, `links/vocabulary.py`, `tl_tui/*_text.py`, `tl_web` word and text files | new vocabulary or user-facing words |
| core-interface | `modules.py`, `intent.py`, `uow.py`, `actions.py`, `ledger/`, `numbering/`, `proposals/`, `*contract*.py`, adapters, `openapi.py` | core interfaces and contracts |
| money | the cost module, files named money, currency, price, invoice, payment | money |
| access | `tl_core/auth/`, `workflow/roles.py`, access words, agent scope, module grants, a module's `names.py`, `module.py` and `roles.py`, `tl_mcp/identity.py` and every `tl_mcp/*_tools.py`, admin, auth and requisitions routes, the CLI sign-in and admin files, feed policy cards | access words |
| security | confidentiality code, any edit of an existing walk or confidentiality test, the size-cap test, every `conftest*.py` and pytest config, `tl_core/webhooks/`, inbound code, guards, secrets | security and confidentiality code |
| allow-list | a changed non-doc file that names an allow-list anywhere, before or after (`MCP_ACTIONS`, `POLICY_EVENT_TYPES`, `PAYLOAD_REFS`, `ALLOWED_*`), `tests/pins/allow.txt` | allow-lists |
| core-product | any path in `tl-core`, `tl-api`, `tl-mcp` source that no glob of `dev/approval-auto-paths.txt` (read from `<base>`) names | permissions live there; the owner grows the list |
| permission-pin | `tests/pins/*`, the proposable exclusions, delegation marks, undecided and prehook files, the agent-command count in `test_api_proposals.py`, TUI snapshots and any `.raw` | a hand edit can make a command agent-proposable; a pin-regeneration output must print a PERMISSION DELTA, non-empty means OWNER |
| dependency | any `pyproject.toml`, `uv.lock`, `package*.json`, `requirements*.txt` | dependency additions |
| baseline | OpenAPI baseline, event-schema compat baseline, pin manifest, valid-time baseline | baseline refreshes |
| gates-and-rules | `.claude/`, `AGENTS.md`, `CLAUDE.md`, `justfile`, `docs/build-spec/*`, the brief, `docs/adr/*`, `docs/templates/*`, every `dev/*.sh`, `dev/lib`, `dev/tools`, `dev/tests`, the two list files, this file and the script | the rules are the owner's |
| test-weakening | in a test: `xfail`, any `skip`, `collect_ignore`, `deselect`, `addopts`, a module-level def written twice, a test removed or a test file deleted | AGENTS.md "Never skip" |
| approvals-log | a removed line in `APPROVALS.md` or `DEFERRED.md`, or an added `owner-review` line | only the owner resets the tripwire |
| symlink, mode-change | a symlink or submodule anywhere; a changed file mode | a link can point a safe path at a protected one |
| config | any `.gitattributes` (class gates-and-rules: it can hide a patch), dotfiles, nested `.claude/`, `CLAUDE.md`, `justfile*`, `uv.toml`, `*ruff.toml`, `pyrightconfig*`, `setup.py`, `Pipfile*`, `environment*.yml`, `Makefile`, `MANIFEST.in`, `*.pth`, `sitecustomize.py`, and any `.toml` or `.json` at the top of a package | tool and instruction files change what runs and what agents read |
| migration | also `*.sql` outside `tl-lake` | schema or migration files |
| main-merge | `<base>` is at the tip of a default branch: `main`, `master`, `origin/HEAD`, a `default` line of `dev/integration-branches.txt`, `git config tl.mainbranch` | main-branch merges |
| integration-base, tip-moved | `<base>` is not a listed integration branch; the tip is not the logged sha | stack parents and late pushes are not approved |
| unlisted | a path no rule names (fails closed) | unknown means ask |

Everything else is AUTO: tickets, reports, state files, runbooks, ordinary tests, demos, seed and tour, CLI and web source, module
source outside the lists above, and the globs of `dev/approval-auto-paths.txt`. A NEW walk or confidentiality test file is a
stronger test and stays AUTO; an edit of an existing one is OWNER. Product code in `tl-core`, `tl-api` and `tl-mcp` is
OWNER until a glob names it: the default is closed, the owner opens paths.

Replay over the 18 RT-1 piece merges (run against the first script; the inverted rules above make the AUTO count lower) (`git log --merges`): 12 AUTO (T0b, T1a, T1b, T2a, T2b, T2c, T4, T5a, T5b, T5c1, T5c2,
S9), 6 OWNER (S4 access and security, S6 access, S7 schema, S8 confidentiality code, T0a one changed line in a twin walk,
T3 a `pyproject.toml`). RT-1 asked the owner about all of them; this would have asked 6, in batches.

## 3. Logging: the verdict is part of the line

Every approval line in `docs/reports/APPROVALS.md` names its class and the verdict, in this form:

```
- <date> · <id> · <what> · class <c1,c2> · approval-class AUTO (dev/approval-class.sh <integration-branch> <branch> tip=<40-hex>) · approved by orchestrator under the owner delegation of 2026-12-19 · merge into <integration-branch>
```

An OWNER item records `approved by owner (<date>, batch <n>)` and, for a permission pin, the pasted PERMISSION DELTA. A line
without `class` and `approval-class` is a defect the next owner digest lists; it cannot hide a merge, because the tripwire
counts merges, not lines. Editing the log is classified too: a removed line or an added `owner-review` line is OWNER. The script's exit code is the verdict; an orchestrator never
writes AUTO when the script said OWNER, and never splits a diff to get AUTO (the script sees the union of the branch).

## 4. Tripwire

Every merge into an integration branch is `git merge --no-ff`, so each is one first-parent commit. The owner's review is a line
`- <date> · owner-review · <sha> · <what>` where `<sha>` is a commit of the integration branch. Only the owner adds one: the script
calls any branch's addition OWNER, but it cannot tell WHO authored the commit, so the owner makes that commit themselves (open
point, not enforced by code). `bash dev/approval-class.sh --tripwire <integration-branch>` counts the **first-parent commits**
after the commit that added that line (a fast-forwarded merge counts too) and the days since the sha's commit, prints both, and
exits 1 at **8 commits** or **7 days**, and when the line is missing or its sha is not on the branch. `just approval-class` runs it before every classify; an AUTO
verdict needs both exits 0.

At a hit the orchestrator stops merging AUTO items (work continues on stacked branches), sends the owner a plain-English digest
(per merge: one sentence of what it does, class list, the risky file if any, how to undo; plus any line missing a class), and
resumes when the owner adds an `owner-review` line. The owner may raise or lower 8 and 7 in the script.

## 5. Limits (say them, do not hide them)

The check is by path, mode, whole file and changed lines, and it fails closed. It cannot see a new user-facing word inside a file no rule names, an access word in a
module spec outside `names.py`, or a wrong value in an allowed file. It fails closed on unknown paths, and the security
review still runs on every access or confidentiality diff. The classes are lists to grow: a missed protected path is a bug in
this file, fixed in `dev/approval-class.sh` and `dev/tests/test_approval_class.py` (a gates-and-rules change: owner).

## 6. Confidentiality test runs deferred (owner, 2026-12-19)

The gate rules changed, not the classes. Per `process-v3.md` section 9, a piece gate or DONE gate no longer includes
`tests/confidentiality` or the module walk suites unless the piece changes confidentiality code; those runs are on the pre-live
checklist (`DEFERRED.md`). No class in section 2 changes, no AUTO or OWNER verdict changes, and the security review still runs on
every access or confidentiality diff (section 5). A diff to `tl_core/confidentiality.py`, a subject link (`ModuleSpec.subjects`) or the hidden-SQL
statement stays OWNER and still runs the existing confidentiality tests once on sqlite.
