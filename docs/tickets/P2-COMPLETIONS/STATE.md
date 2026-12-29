# P2-COMPLETIONS STATE  r=1 base=245cdc7f8 C=C0 ck=0 gate=n/a wt=/home/user/wt/comp-plan
r1 (2026-12-29): re-plan only; no suite, `just check` not re-run (ck=0 is the base as merged). README "Re-plan r1" wins.
Pieces are `p2/register-comp-*`, cut from `p2/comp-plan`, merged one by one into `p2/register`; no own integration branch.
## BOARD
S1 p disp f c6f3a8b5d link source, tag subject, evidence author
S2 p disp f - module spine, turnover traveler
T1 t todo l - ITR routes and check sheets; after S2
S3 p todo f - assign, remove, generate; after S1 S2 T1
S4 p todo f - holds, quality read, page tables; after S3
T2 t todo f - demo clauses 1-8; after S4
T3 t todo l - docs, AGENTS row, DEFERRED rows; last
## DEC
D1 2026-12-29 Slice 1 = 4 pieces, 3 tickets, 4 waves; kit and detail sections replace views, surfaces, MCP (README)
D2 2026-12-29 engineering declares `engineering.Tag`: the built registry refuses a type the module does not own
D3 2026-12-29 No route attestation in slice 1; hold = ready blocker inside the confirm; attestation is 1b (README, Q19)
D4 2026-12-29 No package section or phases in slice 1: ITR routes hold construction checks; MC waits for Complete (Q20)
D5 2026-12-29 Demo package lives in `dev/seed/demo_project/data/`, not `schema/fixtures` (register D26 precedent)
D6 2026-12-29 Slice 1 needs neither register S7 nor P2-RT2A; `open_issues` and `itp_compliance` not needed
D7 2026-12-29 Generic link acts refused on `module` links, else any link user empties a subsystem past its hold (S1)
D8 2026-12-29 Orchestrator check of r1: the author rule covers waivers and quality issues (ADR-0090 d6 says every traveler; closes P2-QUAL Q15); the certificate shows members changed since signing.
D9 2026-12-29 After S1: `applies_to.subtype` is a tag class code for `engineering.Tag` routes only (`Pump`; review F2); T1 and S3 name classes as the standards spell them.
D10 2026-12-29 After S1: a waiver, like a confirm, is refused when a sheet of any attempt is hidden from the actor; a refusal stays free.
D11 2026-12-29 For S3 (S1 review note): a person's own `belongs_to` on the same two records makes the module's `AddLink` raise DuplicateLinkError; S3 reserves `completions.System` in `MODULE_COMMAND_TARGETS` or handles the duplicate.
## SEC
none yet. Wave review at W4 over `<p2/completions base>..<head>`: S1 doer and links, S4 filtered reads in the blocker.
## OPEN
Q19 May the first demo sign without a frozen count of what was covered, added before site use? default yes needs owner raised r1
Q20 May the first ITR sheets cover construction checks only? default yes needs owner raised r1
Q21 Membership removable only through completions? default yes needs owner raised r1
Q22 A tag whose class has no ITR does not hold the certificate? default yes needs owner raised r1
Q23 Accept the proposed ADR-0090 amendment lines (README)? needs owner raised r1
Q24 `tl_mod_quality/traveler_subject.py` `_blockers` reads with no viewer filter; accept or change? needs owner raised r1
Q25 A tag is renamed, split, merged or deleted after it joined a subsystem or got its ITRs (S1 review N1: its traveler can still complete, its successor has none). Default (S4): the old tag holds the certificate as `replaced or deleted` until a person removes it; the successor is assigned and gets its own ITRs. needs owner raised S1 review
## NEXT
1. S1 and S2 run side by side (builder), full review each.
2. After S2 merges: write T1 (Haiku; checklist of 01-tiers §6) and S3 spec.
3. After S3: S4 spec. After S4: T2, T3, security review, full gate, demo.
4. Regenerated files of S1 and S2 overlap (`just gen`, pins): the later merge regenerates, never hand-merges.
## REFS
Plan `README.md` (re-plan r1 on top), specs `S1-core-seams.md`, `S2-module-spine.md`; no provided tests or stubs.
Design `docs/build-spec/module-designs/completions.md`; ADR `docs/adr/0090-completions-on-routes.md`.
Precedents: techreg `handlers/travelers.py`, `sections.py`, `traveler_subject.py`; quality `handlers/issue.py`.
Not verified: that route CLI and web traveler pages show a Tag or System subject; class codes of the P200 valve tags.
## TRAPS
`uv run` in a new worktree builds a venv first. `uv sync --all-packages` after the new package.
`just gate PATHS` is one process: set TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" for large package sets.
