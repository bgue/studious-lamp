# Report — P2-MOD3-T7c

Branch: `p2/mod3-t7c-docs`   Commit(s): see the final commit on the branch

## Deviations
1. AGENTS.md row not applied by this ticket: the row (ticket edit 4) was applied by the DONE round in commit acf5f6dce on p2/mod3, per the coordinator's change of order. This branch merges that commit and does not change AGENTS.md. An earlier local AGENTS.md edit on this branch was reverted before the merge.
2. Report path: the ticket's Allowed paths name `docs/reports/P2-MOD3/T7c.md`; the predecessor's report `M3T7C.md` was moved there with `git mv`.
3. Commit trailer: the trailer requested for this commit names a different model than the standing attribution for this session, and the predecessor's commit trailer also named a different model than the standing trailer. This commit uses the standing attribution trailer.
4. Placement, not wording: the ADR `attach-view` sentence (decision 3) is appended after "...never from the message." (end of that sentence), since the ticket's anchor sentence continues into a clause.
5. Merge: the first `git merge p2/mod3` (f621bee67) and a second merge of p2/mod3 head acf5f6dce were both taken. The second needed the staged rename unstaged first, because the rename conflicted with the merge; the rename was then redone with `git mv`.

## Changed files
- `docs/adr/0033-viewer-host-and-fragment-contract.md` — decision 3 (snapshot_upload_id, the answer, AttachView, annotate), decision 9 (GET route, web mirror POST, cursor sentence), table (row updated, attach-view row added).
- `docs/runbooks/viewer-locations.md` — section `## Create from a place`, three Troubleshooting rows, demo in Related.
- `packages/tl-modules/models/README.md` — Commands row (seven), `models.annotate` access row, proposal tool sentence.
- `docs/reports/P2-MOD3/T7c.md` — this report (renamed from `M3T7C.md` with `git mv`).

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
The AGENTS row's paths (`dev/demos/p2_mod3_demo.py`, `dev/demos/p2_mod3_views.py`, and the rest) were checked after the merge: all exist.

## Commands and output
```
$ just check
bash dev/check-pins.sh
uv run python -m tl_schema.compat --check
event schemas are additive over the baseline
uv run python -m tl_api.openapi --check
uv run python -m tl_api.openapi --compat
uv run python dev/tools/check_licences.py
licences ok
(exit 0)
```
`just gate tests/tools/test_demo_p2_mod3_script.py` not run (docs only; the orchestrator runs it).

## Tests added
none (docs ticket).

## Learnings (proposed)
- The AGENTS row was ready on p2/mod3 (applied by the DONE round); the docs ticket and the DONE round both edited the same row, so the order of merges decides which copy survives.
- The predecessor report's path (`M3T7C.md`) and the ticket's Allowed path (`T7c.md`) differ; use the ticket's path.

## Open questions / Blocked
none
