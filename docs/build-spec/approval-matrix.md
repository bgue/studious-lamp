# Approval matrix: who may approve a merge

Status: adopted pending plan check, 2026-12-19. Owner decision 2026-12-19: mitigate the risk of an open-ended "approve merges"
delegation. Where this file and `KICKOFF.md` ("Delegated approvals") disagree, this file wins, because it is stricter.
Why: in RT-1 four owner waits cost 67.6 of 94.4 hours and all six asked items were approved; the fix is to ask less and to
make "less" mechanical, not to widen the delegation.

## 1. Two verdicts, three routes

`bash dev/approval-class.sh <base> <branch>` classifies the diff (`<base>` is the branch being merged into) and exits 0 with
`AUTO` or 1 with `OWNER`. It reads paths and a few added-line patterns; it needs no network and no database.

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
| access | `tl_core/auth/`, access words, agent scope, module grants and `names.py`, admin and auth routes, feed policy cards | access words |
| security | confidentiality code, walk and confidentiality tests that lose a line, the size-cap test, inbound signing, guards, secrets | security and confidentiality code |
| allow-list | an added line naming an allow-list (`MCP_ACTIONS`, `POLICY_EVENT_TYPES`, `PAYLOAD_REFS`, `ALLOWED_*`), `tests/pins/allow.txt` | allow-lists |
| dependency | any `pyproject.toml`, `uv.lock`, `package*.json`, `requirements*.txt` | dependency additions |
| baseline | OpenAPI baseline, event-schema compat baseline, pin manifest, valid-time baseline | baseline refreshes |
| gates-and-rules | `.claude/`, `AGENTS.md`, `CLAUDE.md`, `justfile`, gate scripts, `04-gates.md`, `KICKOFF.md`, process docs, this file and the script | the rules are the owner's |
| test-weakening | an added `xfail` or skip in a test | AGENTS.md "Never skip" |
| main-merge | `<base>` is the tip of `main` or `origin/main` | main-branch merges |
| unlisted | a path no rule names (fails closed) | unknown means ask |

Everything else is AUTO: docs, tickets, reports, state files, tests (a walk or confidentiality test may only gain lines), demos,
dev tools outside the gates, and product source outside the lists above. A walk or confidentiality test that only gains lines is
a stronger test, so it stays AUTO.

Replay over the 18 RT-1 piece merges (`git log --merges`): 12 AUTO (T0b, T1a, T1b, T2a, T2b, T2c, T4, T5a, T5b, T5c1, T5c2,
S9), 6 OWNER (S4 access and security, S6 access, S7 schema, S8 confidentiality code, T0a one changed line in a twin walk,
T3 a `pyproject.toml`). RT-1 asked the owner about all of them; this would have asked 6, in batches.

## 3. Logging: the verdict is part of the line

Every approval line in `docs/reports/APPROVALS.md` names its class and the verdict, in this form:

```
- <date> · <id> · <what> · class <c1,c2> · approval-class AUTO (dev/approval-class.sh <base> <branch> @<sha7>) · approved by orchestrator under the owner delegation of 2026-12-19 · merge into <branch>
```

An OWNER item records `approved by owner (<date>, batch <n>)`. A line without `class` and `approval-class` is a defect: the
tripwire does not count it, and the next owner digest lists it. The script's exit code is the verdict; an orchestrator never
writes AUTO when the script said OWNER, and never splits a diff to get AUTO (the script sees the union of the branch).

## 4. Tripwire

Count the AUTO lines after the last line that starts `- <date> · owner-review`:

```
awk '/· owner-review/{n=0} /approval-class AUTO/{n++} END{print n+0}' docs/reports/APPROVALS.md
```

At **8** the orchestrator stops merging AUTO items (work continues on stacked branches), sends the owner a plain-English digest
(per merge: one sentence of what it does, class list, the risky file if any, how to undo; plus any line missing a class), and
resumes when the owner replies or adds an `owner-review` line. Also at 7 days since the last owner review. The owner may
raise or lower 8 here.

## 5. Limits (say them, do not hide them)

The check is by path and by added line. It cannot see a new user-facing word inside a file no rule names, an access word in a
module spec outside `names.py`, or a wrong value in an allowed file. It fails closed on unknown paths, and the security
review still runs on every access or confidentiality diff. The classes are lists to grow: a missed protected path is a bug in
this file, fixed in `dev/approval-class.sh` and `dev/tests/test_approval_class.py` (a gates-and-rules change: owner).
