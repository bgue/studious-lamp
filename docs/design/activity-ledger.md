# Activity ledger: what was done to a model set, replayable

Status: spec, 2026-11-29. Built (first round, 2026-11-29): `web/src/ledger/` (types, recorder with the cap rule, JSONL writer and verifier with the
sha256 hash chain, per-model-set IndexedDB store, privacy scrub, digests, re-apply replay engine), `web/src/plugins/ledger.ts`, source sha256 at
load (Models list tooltip), every event kind of section 3 that has a change point (not recorded: a manual code override typed in the drawer,
`export.*` other than the manifest and the cleaned IFC), **Export ledger…** (review walk History, Classification tab, Models ⋯ menu), the manifest's
event count and head hash, **Replay ledger…** in re-apply mode with revisions (signature comparison and re-matching of re-keyed elements by
`revision/` code; no base snapshot is needed). Built (second round, 2026-11-30): `configHash` and the resolved configuration in the header and `data.configHash` on runs, saves, exports and imports
(`CONFIG_KINDS`); **re-derive** mode (`ledger/derive.ts`, `rederiveLedger`): classification runs (rules, mock) and id exports are computed again from the
model files and the recorded configuration, each reported same, differs or cannot re-derive (model-backed providers, facets, saved files);
`tools/xray-replay.mjs` (`--mode reapply|rederive`, hash chain first, JSON report). Not built: selection sets, issues, views and 4D are recorded but not re-applied. Chapter 18C of the manual and `C-file-formats.md` describe the file. Built after per-element decisions, sticky selection and the model set (Models list); uses the decision
events of `web/src/classify/decisionStore.ts`. Related: `docs/design/configuration.md` (held), `docs/design/classification-offline.md`
(held), `docs/design/classification-facets.md`, `docs/design/ifc-save-and-revision.md`.

## 1. Why

The review log and the classification manifest say what the classification looks like now. A ledger says how it got there: which
files, which settings and models, which runs, which human decisions, which edits and saves, in order. With it, someone else can
replay the session later on the same files (or on a newer revision) and get the same result, or see exactly where it differs.

## 2. The file

Format id **`xray-activity-ledger/1`**, JSON Lines (`*.xray-ledger.jsonl`): one header line, then one event per line, oldest first.
A ledger can be exported for the whole session, or for a time range, or filtered to classification events.

Header:

```json
{"schema":"xray-activity-ledger/1","created":"2026-11-29T10:12:00Z","viewer":{"release":34,"commit":"bd8eadd"},
 "modelSet":[{"file":"AC20-FZK-Haus.ifc","sha256":"9f2c...","bytes":2610402,"schema":"IFC4","elements":82}],
 "settings":{"params":{...},"classify":{...}},"configHash":null}
```

- `modelSet`: every source file of the federated model, with its sha256 (computed at load) and IFC schema. The model set's id is the
  sha256 of the sorted file hashes.
- `settings`: the effective settings at the start (the params document and the classifier settings), without keys or tokens.
  When the configuration work lands, `configHash` and an inline resolved configuration replace `settings`.

Event (every line):

```json
{"seq":17,"t":"2026-11-29T10:20:31.402Z","kind":"review.correct","target":{"gid":"2O2Fr$t4X7Zf8NOew3FLOH","file":"9f2c..."},
 "sig":"g:5c1e…|p:a01b…","data":{"part":"discipline","before":"ARCH","after":"STRUCT"},"prev":"b7d0…"}
```

- `seq` counts from 1; `prev` is the sha256 of the previous line, so a cut or edited ledger is detected (hash chain).
- `target` names elements by GlobalId and source file hash, never by session ids; `sig` is the element signature the decision
  store uses for staleness.
- Reviewer names appear only with the existing explicit opt-in. No API keys, tokens, pictures or thumbnails, ever.

## 3. Event kinds

| Kind | Data |
| --- | --- |
| `model.load`, `model.add`, `model.remove` | file, sha256, schema, load options (federation rules) |
| `settings.change` | path and new value (params document paths, classifier settings), coalesced like undo steps |
| `classify.run` | provider, model id and pinned revision, decision mode, thresholds, rules mode, seed, scope (all, selection, set), counts, a digest of the results |
| `facets.run` | facets on, model ids, counts, digest |
| `review.confirm`, `review.correct`, `review.candidate`, `review.unsure`, `review.revert`, `review.commit` | from the decision store events |
| `review.import` | a review log or decisions read from an IFC: how many, from where |
| `cleanup.apply`, `cleanup.revert` | rule id, elements, result digest |
| `selection.set.save`, `issue.create`, `issue.update`, `issue.import`, `issue.bulkCreate`, `view.save` | names and element keys (not the camera of every move) |
| `fourd.link`, `fourd.plan` | schedule file sha256, link rules digest, counts |
| `save.ifc`, `export.*` | options, output sha256 and size |

Camera moves, hovers and plain selection changes are not recorded (too many, no effect on results).

## 4. Replay

**Replay ledger…** in the viewer and `xray-replay <ledger> <files...>` on the command line (with the offline work):

1. Check the model set: each file's sha256 must match. A file that differs is offered as a **revision**: the revision matcher maps
   old GlobalIds to new, and events on deleted or changed elements are reported instead of applied.
2. Apply the header settings.
3. Walk the events. Two modes:
   - **Re-apply** (default): recorded outcomes are applied as recorded (classification results from the digest's stored values,
     decisions as made). Fast, no model downloads, exact.
   - **Re-derive**: runs are executed again with the recorded settings and pinned models; then the recorded decisions are applied.
     Differences between the recorded and the new run are listed (element, before, after). This is the check that a pipeline is
     reproducible.
4. Report: events applied, skipped (with reason: element gone, element changed, file missing), differing; the final state's
   digest compared with the ledger's last `review.commit` or `save.ifc` digest.

A ledger replay never writes keys and never contacts a provider in re-apply mode.

## 5. Where it lives

- `web/src/ledger/`: event types, the recorder (subscribes to the app's existing change points: load, classify service, decision
  store, cleanup, issues, views, 4D, save), the JSONL writer with the hash chain, the reader and verifier, the replayer.
- The recorder keeps the session ledger in memory and in IndexedDB per model set id, capped (oldest settings events thin out first;
  decisions and runs are never dropped).
- **Export ledger…** in the Classification drawer's History and in the ⋯ menu; the manifest export can include the ledger's
  summary and hash.

## 6. Tests and acceptance

- Hash chain: editing or removing a line is detected with the line number.
- Round trip on FZK-Haus: load, classify (mock provider), confirm 5, correct 3, save IFC; export; reload a fresh page; replay in
  re-apply mode gives the same decisions and the same saved-IFC hash.
- Revision replay: the same ledger on `fzk-v2.ifc` applies the unchanged elements' decisions and reports the changed and deleted
  ones.
- Re-derive with the mock provider reports no differences; with a changed threshold it lists the differing elements.
- Privacy: no key-like field, no reviewer name without opt-in, no data URLs in an exported ledger.
