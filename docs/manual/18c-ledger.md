# 18C. The activity ledger

A reviewer confirms 300 elements on Monday. A colleague asks on Friday: which file was that, with which settings, which decisions were
yours and which came from the model, and can I get the same result on the new revision? The review log says what the classification
looks like now. It does not say how it got there. Without that, the answer is "trust me".

## 18C.1 What the ledger is

### The idea

The **activity ledger** is a diary of what was done to the open model set (the IFC files in the Models list), in order. It records the
files (with a fingerprint of each), the settings, each classification run, each decision, each cleanup, each save. It does not record
camera moves, hovers or plain selections: they are too many and change no result.

The diary is chained. Each line carries the **sha256** of the line before it, the way each page of a bound ledger book is numbered.
Edit or remove a line and the next line no longer fits, so the change is found, with the line number.

The viewer keeps the ledger for you in the browser (one per model set: the same files give the same ledger). **Export ledger…** writes it
as a file, `<model>.xray-ledger.jsonl`. **Replay ledger…** reads such a file and applies it to a model you have open.

### Try it

Use **FZK-Haus**, opened from `models/AC20-FZK-Haus.ifc` (an IFC file, not the built-in sample, so there are source files to fingerprint).

1. Open the file. In the **Models** list at the top of the Model tab, point at the file name. The tooltip shows its **sha256**. The
   viewer computes it while the file loads, from the file in pieces, so a large IFC is not copied.
2. Open the **Classification** tab, set a provider (the rules alone are fine) and click **Classify all**.
3. Start the **Review walk** (`Shift+R`), confirm a few elements and correct one, then **Commit**. Type your initials first.
4. Open the **History** tab of the walk and click **Export ledger…**. Choose **Whole session** and **Save ledger**. The same item is in
   the **Export…** menu of the Classification tab and in the **⋯** menu of the Models list.
5. Reload the page and open the same IFC file again. Open the **⋯** menu of the Models list and choose **Replay ledger…**. Pick the file you
   saved. A report appears: how many events were applied, which were skipped and why, and whether the decisions you have now match
   the ledger's last commit or save.
6. Open **Classification** > **Review walk** > **History**: your commits are back, with the same ids and times.

### How it works

**What goes in.** The first line is a header: the files of the model set (name, sha256, size, IFC schema, element count), the viewer
version and the settings in force at the start (the parameters and the classifier settings). Then one line per event. The kinds:

| Kind | What it says |
| --- | --- |
| `model.load`, `model.add`, `model.remove` | A file was opened, added or removed (with its sha256). |
| `settings.change` | A setting changed: its path, before and after. A slider drag is one event. |
| `classify.run`, `facets.run` | A run: provider, models, thresholds, rules mode, scope, counts, a digest, and the results themselves. |
| `review.confirm`, `review.correct`, `review.candidate`, `review.unsure`, `review.revert` | One decision on one element: its GlobalId, source file, signature, before and after. |
| `review.commit`, `review.import` | A commit of the review walk (with a digest of all decisions in force) and imported or carried commits. |
| `cleanup.apply`, `cleanup.revert` | Cleanup rules applied or restored, how many elements, a digest of which. |
| `selection.set.save`, `issue.create`, `issue.update`, `issue.import`, `issue.bulkCreate`, `view.save` | A set, an issue (title, status, element ids, no picture) or a view was saved. |
| `fourd.link`, `fourd.plan` | 4D links made and plan built, with the schedule file's sha256. |
| `save.ifc`, `export.cleaned-ifc`, `export.manifest` | A file written: options, size and sha256. |
| `replay` | A replay was run on this page. |

**Elements** are named by GlobalId and the sha256 of their source file, never by an id of this session. The **signature** is the one the
decisions use to notice a change of the element (chapter 18.2): a short string of hashes of its attributes, properties, storey and shape.

**Size.** Per model set the viewer keeps at most 20,000 events. Over that, the oldest `settings.change` events thin out first. Decisions,
runs, saves and model changes are never dropped. A run is stored with its results (up to 20,000 elements); beyond that only its digest
and counts are kept, and Replay says it cannot put such a run back.

### What replay does (re-apply)

Replay in this version is **re-apply**: the recorded outcomes are put back as recorded. Nothing is classified again, no model is
downloaded, no provider is contacted, no key is written.

1. **The chain is checked.** A ledger whose chain is broken is refused, with the line number.
2. **The files are checked by sha256.** A file of the ledger that is not open and has no stand-in is reported and its events are skipped.
   A file with other content but the same name, the same name apart from a version or date ("rev B", "v2"), or the only file left
   over on each side, is offered as a **revision**. You choose **Replay as revision** or **Cancel**.
3. **The header settings are applied**, then the events in order: settings changes, runs (the stored results are taken into the model),
   decisions (proposed, then committed with the recorded commit id and time).
4. **On a revision**, each decision is compared with the element now, by the signature of the revision comparison (chapter 20). An element
   that is gone is reported **element gone**; one that changed (shape, position, attributes, properties, storey) is reported
   **element changed**; neither is applied. An element whose GlobalId changed but whose signature is the same is found again and its
   decision is applied (the report says how many).
5. **The report** lists: events applied, noted (model changes), skipped with the reason, differences, commits made, and the **digest** of the
   decisions now compared with the digest at the ledger's last commit or Save IFC. On the same files the two are equal. **Save report**
   writes the report as JSON.

On the same file, a replay followed by **Save IFC** with the same options gives a file with the same sha256 as the original save.

These events are recorded in the ledger but not re-applied: `selection.set.save`, `issue.*`, `view.save`, `fourd.*`, `save.ifc`,
`export.*`. The report names them as "recorded for the audit, not re-applied yet".

### Choices and settings

- **Export ledger…**: **Whole session** or **Classification events only** (models, runs, review). A classification-only file has its
  own chain and says in its header how many events were left out.
- **Include reviewer names** (off by default): adds the commit's author to each `review.commit` line. A name is personal data. Without
  the box the ledger has no names.
- The **manifest** (**Export manifest…**) carries the ledger's event count and head hash (the sha256 of its last line) when a ledger
  exists. A ledger exported later has more events; the manifest's head is the `prev` of event number count + 1.

### Limits and gotchas

- A cut at the end of a ledger does not break the chain by itself. Compare the event count or head hash with the manifest.
- **Re-derive** mode (run the recorded runs again with the recorded models and list what differs) and the command-line tool
  `xray-replay <ledger> <files...>` are not built yet. They need the offline classifier and the configuration work, which are held.
  Replay refuses `re-derive` with a plain message. The engine has no browser code in it, so the command line can reuse it.
- Facet decisions need the facet results of the run; a ledger from a session where facets were off carries none, and those decisions are
  skipped with the reason.
- A manual override of a code (typed in the drawer, not committed in the walk) is not an event yet.
- Keys, tokens, endpoint credentials, pictures, thumbnails and `data:` URLs never enter a ledger. Settings fields whose names look like
  a secret are left out, and a URL keeps only its host and path. Do not put secrets into notes or issue titles: those are text you wrote.
- Replay on a different model set fails the file check; it never guesses which file a decision belongs to.
- Release number and commit of the viewer are not known to the build, so the header holds the version and `null` for both.

### See also

Chapter 18 (review walk and commits), chapter 20 (revisions), chapter 19 (Save IFC), appendix C (file formats), appendix G (privacy).
