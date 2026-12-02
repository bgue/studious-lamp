# Checking an element at once, and consensus between sources

Status: accepted, 2026-12-02. Contract: `web/src/classify/evidenceTypes.ts`. Builds on classification-facets.md and
classification-offline.md.

Two user questions: can every classification of one element be checked and verified in one place before moving on (A); and should
the answer come from a consensus of sources, given that the model's own properties can be wrong (B).

## Corrections to the first draft (from the review)

- The main code (discipline, sub-discipline, division) is one `ReviewChange`; a card is 1 classification row + up to 6 facet rows
  (+ the LoadBearing field) + up to 5 concrete rows.
- Classification walk stops are groups by signature; only the `location` and `systems` orders are per element. By element drops `type`.
- Committing rows that need no review would mean ~7 changes per element and would overwrite `ifc`/`geometry` provenance with `human`:
  auto rows are not committed unless edited.
- "Verified" is derived, stored nowhere: no change to the log schema, the decisions digest, replay or xrd.
- Author classification references are not loaded today (only the IFC save scans them). They go in a side table, never in `props`
  (keeps `decisionSig` stable, avoids the 24-entry / 80-character cap). GLB-packed models have none.
- Circular evidence: our own save writes `IfcClassificationReference`; refs whose classification name/source matches the schema's
  `systemMeta` are excluded.
- The signature cache is per kind, refs are per element: consensus is a post-pass after `pipeline.ts`, never cached.
- Ledger: the answer mode is in `header.settings.classify` and honoured by `ledger/derive.ts`.
- Write-back into the author's psets is unsafe (shared `IfcRelDefinesByProperties`, type-level psets): cut.
- No new property set: conflict fields are additive fields of each facet's own set.

## A. By element review

- **Entry:** a fourth walk Kind, `elements` ("By element"), in `WALK_KINDS`. Orders: `review` (default), `location`, `systems`; `type` is hidden and falls back to `review`.
- **Item:** `WalkItem` gains `rows?: CardRowRef[]`; key `el:<globalId>`; `elements: [e]`. Built by pure `buildElementItems` in `src/classify/elementWalk.ts`.
- **Rows:** Classification (one row, three pickers); then the facets in `REVIEWED_FACETS` order; LoadBearing shown under Placement (display only); concrete rows only when the concrete store has a result for the element.
- **Row state:** `doubt` (needsReview or stale), `auto` (not needsReview, not human), `decided` (committed or human).
- **Order `review`:** minimum confidence over doubt rows, then the number of doubt rows, then the location sweep; elements with no doubt row last.
- **Desktop card:** a table: question, answer (code + label), confidence, source, "who said" (from `EvidenceHost`; empty when absent). Doubt rows highlighted, first one focused; auto rows dimmed but visible; the focused row's rationale below.
- **Phone card:** one line per doubt or decided row; all auto rows fold into one line ("5 automatic: CONC, INT, …") that expands on tap. Tapping a row opens its picker as a full sheet replacing the list. The dock keeps Accept, Skip, Unsure.
- **Keys:** Up/Down move row focus; Enter/Y accept the card; 1 confirms the focused row; 2–9 pick its candidate; E opens its picker; ? toggles unsure for the card; A accept all like this; N/Right skip; Left back; U undo the card.
- **Accept card:** `propose([gid], confirm)` for the classification row always; `proposeFacet` for every doubt row and every edited row; auto rows are not committed unless edited; all share item `el:<gid>` (so `undoPending` takes the card back). The commit stays the existing foot button: one `ReviewCommit`, no schema change.
- **Accept all like this:** same signature and the same code on every row; one pending change set per element.
- **Verified (derived):** the classification is committed and sure, every enabled facet row is human-sure or not needsReview, and nothing is stale. `review.verified(gid)`, counted in `state().progress`.
- **Filters:** "Only needs review" = any doubt row; "Only unconfirmed" = not verified; the Discipline filter still applies. Other Kinds unchanged. The terminal review is unchanged.

## B. Consensus, step 1 (sources inside the file; no extra requests)

- **Questions and sources:** Placement exposure (`Pset_*Common.IsExternal`, geometry, the model answer when present); LoadBearing (own property, `loadBearingRule`, model); Material (`IfcMaterial` association, name and type words, model); main code (author refs mapped, rules, cache or model). `ClassifyInput` unchanged; provider payloads never carry refs.
- **Author refs:** `model/ifcRaw.ts` reads `IfcRelAssociatesClassification` into `SceneModel.authorRefs: Map<expressId, AuthorRef[]>`; the headless loader the same.
- **Mapping file:** `web/public/classification/author-map.json`, schema `xray-classify-author-map/1`, imported like `default-schema.json` (single-file build and Node). Shape `{ systems: [{ match: "<regex on name/source>", id, rules: [{ prefix, discipline?, subDiscipline?, division?, facet?: { Trade?, Material? }, trust }] }] }`. Step 1: MasterFormat (direct to division), Uniclass 2015 (EF, Ss, Pr), OmniClass tables 21–23. Longest prefix wins. Unmapped refs show on the card as text with weight 0, are counted in the report and never vote.
- **Maths:** each source gives a code and weight `w` = its confidence × a fixed trust (own property 0.9, exact author ref 0.8, prefix 0.5; rule/geometry/model as they report). Support `S(c) = 1 − Π(1 − w)`; winner = highest S; confidence = `S(win) × (1 − S(second))`; conflict = `S(second) ≥ 0.5` → needsReview. One source alone gives today's confidence. A human decision is never voted on.
- **Setting:** `answerMode: 'first' | 'consensus'`, default `first` (goldens and ledger digests pinned). Evidence and conflicts are computed in both modes; only the chosen answer differs. In the ledger header; honoured by `derive.ts`.
- **Conflict fields** (additive, through `FacetResult.fields` → `facets/write.ts`, xrc, ifcsave `facetSets`): `Conflict` (boolean), `AuthorValue`, `AuthorSource`; for load-bearing `LoadBearingConflict`, `LoadBearingAuthorValue`. `XR_Classification` gets `AuthorCode`, `AuthorSystem`, `Conflict`.
- **Report:** `src/plugins/classifyConflicts.ts`, "IFC property conflicts": grouped by question, author value, our value and class, with counts; click selects; CSV. Computed on demand.
- **Save dialog:** no write-back; the conflict fields ride the existing "Classification facets" box.
- **Privacy:** no requests; no names in any field; the CSV holds GlobalIds and model values only.

## Cut (later, if ever)

Write-back into the author's psets; by-element grouping in the terminal review; a stored verified flag or ledger kind; committing auto
rows; multi-provider voting; consensus over concrete facets; a command-line conflicts report.
