# Report — P2-MOD3-T7c (M3T7C)

Branch: `p2/mod3-t7c-docs`   Commit(s): see the final commit on the branch

## Deviations
1. Blocked item not applied: the AGENTS.md row (ticket edit 4) is NOT in this commit. It names `dev/demos/p2_mod3_demo.py` and `dev/demos/p2_mod3_views.py`, which do not exist (see Open questions).
2. Report path: the ticket's Allowed paths name `docs/reports/P2-MOD3/T7c.md`; this report is written to `docs/reports/P2-MOD3/M3T7C.md` as the workflow instruction asked.
3. Commit trailer: the instruction named a Co-Authored-By line for "Sonnet 5.5"; the implementer is Haiku 5.5, so the trailer names Haiku 5.5.
4. Placement, not wording: the ADR `attach-view` sentence (decision 3) is appended after "...never from the message." (end of that sentence), since the ticket's anchor sentence continues into a clause.

## Changed files
- `docs/adr/0033-viewer-host-and-fragment-contract.md` — decision 3 (snapshot_upload_id, the answer, AttachView, annotate), decision 9 (GET route, web mirror POST, cursor sentence), table (row updated, attach-view row added).
- `docs/runbooks/viewer-locations.md` — section `## Create from a place`, three Troubleshooting rows, demo in Related.
- `packages/tl-modules/models/README.md` — Commands row (seven), `models.annotate` access row, proposal tool sentence.
- `docs/reports/P2-MOD3/M3T7C.md` — this report.

## Old/new text pairs (first 80 characters)
1. old: "upload_ids[]}`, in the Models module" -> new: "snapshot_upload_id?}`, in the Models module" (ADR d3)
2. old: "the API route `POST /projects/{project}/locations/records` and" -> new: "the API route `GET /projects/{project}/locations/records` (a GET, so the twin walk" (ADR d9)
3. old: "`POST /web/p/{project}/viewer/records` and `POST /projects/{project}/locations/records` (MOD-2)" -> new: "... and `GET /projects/{project}/locations/records` (MOD-2, MOD-3)" (ADR table)
4. old: "| Commands (`module.py` `COMMANDS`) | five;" -> new: "| Commands (`module.py` `COMMANDS`) | seven (`CreateFromFragment`, ..." (models README)
5. old: "`get_model`); no agent holds" -> new: "`get_model`) and files one proposal tool, `propose_create_from_fragment`; no agent holds" (models README)

## Paths named in the new text (ls)
```
$ ls -l dev/demos/P2-MOD3.sh docs/runbooks/viewer-locations.md docs/adr/0033-viewer-host-and-fragment-contract.md packages/tl-modules/models/README.md
-rwxr-xr-x 1 root root 11161 dev/demos/P2-MOD3.sh
-rw-r--r-- 1 root root  7417 docs/runbooks/viewer-locations.md
-rw-r--r-- 1 root root 74580 docs/adr/0033-viewer-host-and-fragment-contract.md
-rw-r--r-- 1 root root  2946 packages/tl-modules/models/README.md
```
Not present (named only in the held AGENTS row): `dev/demos/p2_mod3_demo.py`, `dev/demos/p2_mod3_views.py`. Their tickets T7b1 and T7b2 are not merged.

## Commands and output
```
$ just check
uv run python -m tl_api.openapi --compat
uv run python dev/tools/check_licences.py
licences ok
(exit 0)
$ git diff --stat
 docs/adr/0033-viewer-host-and-fragment-contract.md | 24 +++++++++++++++-------
 docs/runbooks/viewer-locations.md                  | 12 +++++++++++
 packages/tl-modules/models/README.md               |  5 +++--
 3 files changed, 32 insertions(+), 9 deletions(-)
```
Pin check: grep of `tests/` and `packages/*/tests/` for `0033`, `viewer-locations` found only unrelated test docstrings; no test pins the edited text.

## Tests added
none (docs ticket).

## Learnings (proposed)
- The ticket's AGENTS row named two demo driver files owned by unmerged tickets (T7b1, T7b2); the ticket's paths-exist check should be run against the dependency order before a docs ticket is released.
- The T7c ticket's Allowed paths and the report path given by the dispatcher differ (`T7c.md` vs `M3T7C.md`).

## Open questions / Blocked
BLOCKED on the AGENTS.md row (ticket edit 4). Question for the supervisor: the row names `dev/demos/p2_mod3_demo.py` and `dev/demos/p2_mod3_views.py`, which are created by T7b1 and T7b2 (T7b2 waits on T9b2). Should the row be applied after T7b1 and T7b2 merge, or should the row drop those two names now? The other four edits are applied and `just check` is clean.
