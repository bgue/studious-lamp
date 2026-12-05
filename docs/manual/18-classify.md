# 18. Classifying elements

A model arrives with 20,000 elements and no trade on any of them. You need to know which are mechanical, which are structural,
which belong to the piping contractor. Doing that by hand takes days, and two people will draw the line in different places.
A check, a quantity sum or a query that depends on the answer is only as good as the labels.

This chapter covers the discipline and its review. The other questions (who builds it, is it outside, when is it built) are
facets, chapter 18A. Concrete elements get extra data, chapter 18B.

## 18.0 Classification in five minutes

### The idea

Classification answers questions about every element that its IFC class cannot. It works in two parts.

**The main code: whose element is it?** Every element gets one code such as `STR·BRC·05`: a **discipline** (who owns it: `STR`
structural, `ARC` architectural, `MEC` mechanical), a **sub-discipline** inside it, and a **division** (the section of the
specification it belongs to, from MasterFormat). The allowed codes come from a **schema**, a fixed code list. The built-in one is
the default; your company's own list goes in **Settings… › Schema**.

**Facets: the other questions.** One code cannot say everything about an element, so the classifier answers six more questions,
each on its own. Each answer is a **facet**:

| Facet | The question | Example answers |
| --- | --- | --- |
| **Trade** | Who builds it (the work package)? | Concrete works, Roofing, Glazing, Doors |
| **Placement** | Inside or outside? Does it carry load? | Exterior, Interior, Envelope; load-bearing yes or no |
| **Material** | What is it mainly made of? | Concrete, Timber, Glass, Steel |
| **Phase** | When in the job is it built? | Substructure, Frame, Envelope, Fit-out |
| **Orientation** | Which way does it point? Measured from the shape. | Horizontal, Vertical, Inclined |
| **Class repair** | What is a generic `IfcBuildingElementProxy` really? | A suggested IFC class, never applied without you |

So one external wall can read: discipline `ARC`, trade Masonry, placement Envelope and load-bearing, material Masonry, phase
Envelope, orientation Vertical. Facets let you slice the model the way your question needs: the tree groups by them, the model is
coloured by them, and queries ask for them (`count where Trade = 'CONC' and Placement = 'BOUNDARY'`).

**Where answers come from.** The cheapest reliable source goes first, for the main code and for every facet:

1. **You.** A value set by hand always wins.
2. **Rules.** The element's class, name, material and its own IFC properties. Free and instant.
3. **Measurement.** Orientation is measured from the geometry; Placement reads the element's own `IsExternal` and `LoadBearing`.
4. **A model provider**, only for what the rules leave open, and only when one is chosen in **Settings… › Provider**. With no
   provider, the rules answer what they can and the rest stays unclassified.

Every answer carries a **confidence**. An answer below the review line, or one where two sources disagree, **needs review**.

### Try it

Use **FZK-Haus** (Sample Projects).

1. Open the **Classification** tab of the right sidebar. Before the first run it says what **Classify all** will do.
2. Click **Classify all**. The main code and every facet that is switched on run in one go. The line at the top reads like
   *82 classified · 42 need review · rules only*.
3. Click **Needs review** above the results to list the doubtful ones. **Review walk** steps through them and flies to each.
4. Click a wall in the model. The **Selected element** block shows its code and all its facets, each with confidence and source.
   Choose another value in **Set by hand…** to correct one.
5. In the **Model** tab, click **By classification**. Click **Group by** and choose **Construction**: the tree reads Phase, then
   Trade, then IFC class, with counts and, in amber, the share that needs review.
6. Back in the Classification tab, set **Colour by** to **Trade**. The model is painted by who builds what.

### Where things are

- **Settings…** (collapsed at the bottom of the tab): **Provider**, **What to send**, **Schema**, **Run options** (Rules and
  model, Minimum confidence, Write properties to the model, Review zoom), **Facets** (a switch per facet, all on, and **Re-run
  facets**), **Calibration**, and **Data** (**Clear results**, **Clear cache**).
- **Export…**: the results (CSV, JSON, Throughline JSON), the review (review log, decisions, manifest, ledger) and the imports.
- The answers are stored on the elements as property sets named `XR_Classification`, `XR_Trade`, `XR_Material` and so on, each
  with a `Code`, `Confidence`, `Source` and `NeedsReview`. Writing them into a saved IFC is a choice in the save dialog (chapter 19).
- Concrete data is not part of this flow. It is in the experimental **Concrete** tool (chapter 18B).

The rest of this chapter explains the main code and its review in depth; chapter 18A does the same for facets, the tree and colours.

## 18.1 Run rules and a decision model

### The idea

Classifying means giving every element three labels: a **discipline** (for example `MEC`, mechanical and HVAC), a
**sub-discipline** (`DUC`, ductwork) and, for building elements, a **MasterFormat division** (`23`, heating and ventilating).
The labels come from a **code list**: a fixed list of allowed values called the schema. An answer outside the list cannot
happen, so a later query never meets a free-text value.

The viewer decides cheapest first, the way a clerk sorts mail. A letter with a clear address goes straight to its box. Only the
odd ones go to a person who has to think. Here the steps are:

1. **Your own answer** (a manual override or a committed review) always wins.
2. **Rules.** A built-in table of IFC classes and name hints. An `IfcDuctSegment` is HVAC; a column is structural; a pipe follows
   its system name (sprinkler, chilled water, process). A rule that is at least 0.85 sure is final: nothing else is asked.
3. **The signature cache.** Many elements are twins: same class, same type name, same material, same storey kind. The viewer
   decides once per kind (one **signature**) and reuses the answer. A model of 5,000 elements needs tens of questions, not thousands.
4. **A decision model**, for the kinds the rules left open. It does not write prose. It answers typed questions
   ("which of these 11 disciplines?") and gives a probability for every option. That probability is the **confidence**.

Why a decision model and not a chat model? A chat model writes text that must be parsed, and its "I am 90 % sure" is whatever
it wrote. A decision model can only pick from your list, and its numbers are real probabilities.

An answer **needs review** when any of its three confidences is below the minimum confidence (default 0.6), when the top two
options are close (under 0.15 apart), or when the model is unsure whether the element is a building element at all.

### Try it

Use the **Process plant** sample. It has pumps, vessels, piping, paving and kerbs, which makes the rules do real work.

1. Open **Sample Projects** and choose **Process plant**.
2. Open the **Classification** tab of the right sidebar. On a phone it is a bottom sheet. If the sidebar is folded, press `]`.
3. Keep the provider on its default (rules and cache only, under **Settings… › Provider**). Click **Classify all**.
4. Read the results list: element, code (discipline · sub-discipline · division) and confidence with a letter for its source.
   Most rows show *r*, for rules. Click a row to see the top 2 answers and the source in the **Selected element** block.
5. In the **Colour** section choose **Discipline** in the list **Colour by**. The plant is tinted by trade and the legend lists the codes.
6. Click **Select needs review**. Only the elements the rules were not sure about are selected.
7. In the search bar type `count where discipline = 'PIP'`. The count comes from the classification, because the results are
   written back to the elements as properties.

With rules alone on this plant, 2,955 of the 2,957 elements get a discipline: 1,534 are piping (`PIP`: pipes, fittings, valves, flange bolting and pipe
insulation by the service of their line, pumps, compressors, vessels, exchangers and supports), 480 civil site works (paving, kerbs, the bund,
fence posts, drain trenches, equipment foundations), 365 electrical, 277 structural, 141 fire protection (the fire water ring main, hydrants,
monitors and valves), 113 instrumentation, 39 architectural and 6 plumbing. The other two (the battery-limit marker board, a sign that fits no
discipline, and the diesel engine of the fire pump) have no rule and get no result without a model. Against the plant's own design-intent labels
the rules are right for 99.6 % of the elements, but they were written against this one plant: on an independent water works the same rules get
66.5 % (`web/bench/truth-bench-process-plant.md`, `truth-bench-independent.md`).

Now try the decision model. In **Settings… › Provider** choose **Decision model (in browser, WebGPU)**, click **Test model**, then
**Classify all**. The first use downloads the model weights (87 MB for the default) and the browser keeps them. Set **Rules and
model** to *off* if you want to see the model answer every kind of element.

### How it works

**The decision model.** The default is a small zero-shot language-inference model (a DeBERTa family model from Hugging Face)
that runs in your page. For each option it reads the element's description (class, type, name, key properties, system,
material, storey) as a premise and a sentence such as "This building element belongs to the Mechanical and HVAC discipline" as a
hypothesis, and rates how well they fit. The ratings of all options become probabilities. The element data stays in the page;
only the model files are downloaded. With WebGPU it is fast. Without it the model runs on the processor and the tab says so.

**Choosing a model.** The model list offers larger zero-shot models (ModernBERT base and large, a large DeBERTa) and, under
**Decision mode**, the choice **Embed**. The embed mode does not rate sentences: it turns the element's description and each
option into vectors and picks the closest. On the 20-element test set with its default model, EmbeddingGemma, it got 15 of 20
sub-disciplines right against 6 for the default model, at about the same speed, but its download is 309 MB against 87 MB.
That is why it is offered, not the default. The small Granite and Bekko models are about 10 times faster and less exact. The
larger zero-shot models were slower and not better on this test, so the default stays the small DeBERTa model. Test on your
own models before you switch: the test set is small.

**Other providers.** The tab also offers Decision 3.0 d3-edge (in the browser with WebGPU after a large download, or on a
server of your own), a small chat or embedding model in the browser (WebLLM) and Jev, a model reached over HTTP. Jev needs an
endpoint and an API key. The key is kept in the tab or, if you choose, on this device. It is never part of any file the viewer
writes (see 19.4). A browser cannot call an endpoint that forbids cross-origin requests; run it through a proxy of your own.

**Confidence and calibration.** A small model is timid: with 11 disciplines its top probability is often 0.2 to 0.5, so
with the default limit of 0.6 almost every answer needs review. **Calibrate on rules** corrects this. It takes the kinds of element
that a final rule labels, lets the model answer them, and fits one temperature per question so that "70 % sure" means right
about 70 % of the time. The chosen option never changes, only the number. The rules are a proxy for the truth, not the truth,
so a model that agrees with a wrong rule looks worse than it is. **Calibrate on confirmed** (18.2) uses your own answers instead.

### Choices and settings

All of these but the run buttons are under **Settings…** at the bottom of the tab.

| Setting | What it changes |
| --- | --- |
| **Provider** | Rules and cache only, decision model, d3, WebLLM, Jev |
| **Minimum confidence** | The line under which an answer needs review (0.6 unless the schema says otherwise) |
| **Rules and model** | `final`: a rule at 0.85 or more decides alone. `off`: the model answers every kind |
| **Write properties to the model** | On by default. Off: results stay in the table |
| **Classify selection** / **Classify all** / **Stop** | Run on the selected elements or all. **Stop** ends after the requests in flight |

Before a run the tab estimates the work: elements, how many by rules, how many cached, how many signatures, and how many
requests. A repeated run costs zero requests, because the cache answers.

### Limits and gotchas

- Rules cover common IFC classes and names. A model with odd class use (everything as `IfcBuildingElementProxy`) sends most
  kinds to the model.
- A small in-browser model is a draft maker. On a test of 20 kinds it got the discipline right about 14 times, the
  sub-discipline 8 times and the division 5 times. The rules stay the first step for that reason.
- Software rendering without WebGPU makes the decision model slow: about 10 s per kind in one measurement.
- A process plant and a hospital use the same words differently. The rules decide "process context" for the whole model,
  conservatively, from line numbers, plant-only services and process equipment.
- The authors have not run the WebGPU path of the in-browser model (no GPU on their test machine). Treat its speed as untested.

## 18.2 Review: Accept, Change, Unsure

### The idea

A label you did not look at is a guess with a number on it. Review turns guesses into decisions that other people can trust.
Every answer you give is recorded as a **change** in a **review log**. The log is append-only: you can add a commit and revert
one, but you cannot rewrite history.

### Try it

1. On the **Process plant**, with results from 18.1, click one pump in the model.
2. At the top of the Classification tab, the card shows that element: class, name, the three labels with their confidences, the
   source, the rule's reason, and whether it needs review.
3. Click **Accept** if the labels are right. Click **Change...**, pick other values in the three lists and **Apply change** if
   not. Click **Unsure** if you can only guess.
4. A button **Commit N pending** appears. Click it. The first time, the viewer asks for your name or initials.
5. Press `Shift+R` to start the **Review walk**. The camera frames one kind of element at a time, with its surroundings, and
   ghosts the context. `Enter` or `Y` confirms. The card numbers the best candidates: `1` is the proposal, `2` the runner-up, `3`
   to `9` the next ones, and each key takes that one. `E` opens the correction form, where typing filters the code lists. `N` or
   the right arrow skips. The left arrow goes back. `?` flags the next answer as a guess. `A` switches between "all N of this kind"
   and "this element only". `F` frames the current item again and `Z` changes how far the camera stands back.
6. `Q` ends the walk and puts back your camera and selection. `Esc` is safer: it leaves the correction form, or brings the focus
   back to the walk when it is in a text box. Pressing `Esc` twice within about a second and a half also ends the walk; after the
   first one the panel says "Esc again to close".

### How it works

A decision does not touch the results immediately. It goes into a **pending** set (tab **Pending**, with **Undo** on each row).
**Commit** writes the pending set as one commit: who, when, a note, and for each element the before and after.
**History** lists the commits, and **Revert** appends a new commit that puts the earlier state back. The old commit stays.

The newest committed change per element becomes its result: source *confirmed* or *corrected*, confidence 1, no review needed.
A re-run of the classifier never overwrites it. If a later run disagrees, the table marks it ("the model now disagrees")
and you decide again.

**Review zoom** sets how far the camera stands back at each item. **Close** frames the element alone. **With surroundings** (the
default) keeps at least 4 m of distance and a wide margin, so a small fitting shows what it is fixed to. **Room** frames the room
(the IfcSpace around the element's centre; a wide margin when the model has no room there). **Storey** frames the element's storey.
`Z` cycles the four, the list on the walk card sets it, and the choice is saved with the classification settings.

The walk can also visit **facet answers** (Trade, Placement, Material, Phase, Orientation, ClassRepair and the concrete sets) that
need review. The list **Show** on the walk card chooses **Classification** (default), **Facets** or **Both**. A facet item is one
element and one facet. It has the same keys: `Enter` confirms, `1` to `9` take a candidate, `E` picks another code from the facet's
list, `N` skips, `?` marks a guess, `U` undoes. A commit writes the change into the review log and sets the facet result to source
*human*, with no review needed (a guess keeps confidence 0.75 and stays under review). A run of the facets keeps what you decided.
The concrete sets that have no code list (measured geometry and the strength and cover suggestions) can only be confirmed or skipped.

The order of the walk matters. **By type, then location** (default) shows one item per kind of element and confirms all N at once,
storey by storey. **Along systems** follows a pipe or duct run from one end. **By location** sweeps storey by storey.
**Needs review first** starts with the shakiest answers. Filters narrow it further: only needs review, only unconfirmed, only
unsure, only skipped, one discipline.

**Skip** leaves the element as it is. It writes nothing, so it never enters the log. The header counts what you skipped
this session. **Unsure** is different: it sets the codes but marks them as a guess. An unsure answer gets confidence 0.75, still
needs review, and is left out of **Calibrate on confirmed**.

**By element.** The list **Show** also offers **By element**: one card per element with every question about it in one table: the
class, the facets and the concrete sets, each with its answer, confidence, source and who said it. Rows in doubt are highlighted
and the first one has the focus; automatic rows are dimmed. Up and Down move between rows, `1` confirms the focused row, `2` to
`9` take a candidate for it, `E` picks by hand. `Enter` accepts the card: the classification and every row in doubt or changed
become one pending item, so **Commit** writes one change plus one facet change per row and `U` takes the whole card back. A row
that needed no review is left alone unless you changed it. `A` accepts every element that has the same signature and the same
answers. An element is **verified** when its classification is committed and sure and no row is in doubt; the header counts
them. Nothing about this is stored in the log.

Your reviewer name is kept in this browser and written in the review log and the exports you choose to make. It is personal
data. It is never in a share link, saved view, preset, parameters file, packed page or the element properties.

### Decisions stay with the element

A decision belongs to the **element**, not to the model it was made in. Each commit also puts one **decision event** per element into a
store in this browser (IndexedDB, local storage as the fallback). The event holds the time, the action (confirm, correct, candidate,
unsure or revert), the element's GlobalId and **source file** (its file name), a **signature** of the element as it was, the codes
before and after, the schema and its version, and your note. Your name is not in an event unless a save or export asks for it.

So you never review an element twice. Open the structural model alone, review it, then open the federated set (the same file plus
others), a subset, or the model with one element added: the elements you decided come back as *confirmed* or *corrected*, and the walk
skips them. An element is found by GlobalId (a "~1" that a federation adds to a clash is ignored) and the name of its file. A copy of a
file under another name is found too when the first and last 64 KB and the size of the two files are the same. A file with another name
and other content does not find the decision, even when the GlobalId is the same: it is another element. The History tab still lists
only the commits of the exact model on screen. Decisions from other loads count, but belong to no commit here.

A decision applies **only while the element is unchanged**. The signature uses the same comparison as the revision walk (chapter 20):
class, type, name, tag, description, material and systems; the common property sets and base quantities (not `Xray_` or `XR_`
properties); the storey; and, once the viewer has measured the shapes, the size, shape and position of the element within the same
tolerances. If the element changed, the decision is **stale**. The walk shows "Stale: review again" on the card with the earlier codes,
the day and what changed, counts the stale elements in the header, and the result is the run's result again. A stale decision is never
applied and never deleted: confirm or correct the element again, and the new decision replaces it. Elements without loaded properties
or measured shapes are compared on what both sides have.

**Read back from the file.** Save IFC (19.3) writes the `XR_Classification` set, the `XR_<Facet>` sets and `Xray_Review`. When you open
that file again, every element whose classification has the source *confirmed* or *corrected*, and every facet with the source *human*,
is a certified decision with source **file**. The time is the `ReviewedAt` of the element when the file has it. The walk says "12
decisions read from the file." A decision of this browser that is **newer** than the file's wins, and so does one when the file has no
time. A decision read from a file is not copied into the store: the file stays its source, and the signature is the element as it was
opened.

**Older logs.** A review log from before this version is kept as it is. The first time its model opens, its commits are also added to
the store, so they work for the other loads too. Export and import of the log did not change (appendix C).

### Choices and settings

- **Review walk** order, filters, **Show** and **Review zoom**, above.
- **Export manifest...** (in the **Export…** menu): a summary of the classification and the review, for a report or an audit (see below).
- **Calibrate on confirmed**: refits the confidence on your committed answers. It needs at least 8 kinds and 4 answers per question.
- **Export review log** and **Import review log** (in the **Export…** menu): a file of commits (`xray-classification-review/1`). Importing the same file
  twice changes nothing, and a file for another model is refused with both fingerprints named.
- The pencil on a result row opens a manual override. It wins over rules, cache and model, and survives **Clear results**.

### The manifest

**Export manifest...** (History tab of the walk, and the **Export…** menu of the Classification tab) saves a high-level record in the
format `xray-classification-manifest/1` (JSON), or a short Markdown summary of the same numbers. It holds the model's file name and
review fingerprint, the schema, the provider and model ids, the rules mode and thresholds, the facets that are on, the counts of
results by source (rule, model, human), by code (the ten most frequent), by confidence band and the number that still need review.
It also holds the review actions, a table of corrections from one code to another, and the time of the first and last decision. See
appendix C for the fields.

Two boxes, both off, add detail: **List the corrections element by element** adds one row for each human correction (GlobalId, class,
name, what changed, before and after, note and time), and **Include reviewer names** adds the names. The file never holds an API key,
a token or an endpoint. The log does not keep skips and undone items, so the manifest counts those for the current session only.

### Limits and gotchas

- The log is kept per model, in the browser's database (IndexedDB), with local storage as the fallback. If both fail the walk
  still works, and the History tab says "Not saved on this device". Export the log to keep it.
- The log (the commit history) belongs to one model and one schema: a changed set of element ids gives a new fingerprint and an empty
  History. The decisions themselves follow the element (see "Decisions stay with the element"), as long as the schema's id and version
  are the same and its codes still exist. For a new version of the same model, use the revision walk (chapter 20).
- The store is per browser. Clearing the site data clears it. Saving the IFC with the box for classification results ticked keeps the
  decisions in the file; the facet sets also need **Include classification facets**. The loader reads at most 200 of these properties
  per element, so a very large facet set is read in part.
- "Stale" cannot tell a real change from a different loader setting for properties it does not compare. Only the common property sets
  and base quantities are compared, because every property mode reads them.
- Changing a code in the table does not edit the IFC file. To write results into a file, see 19.3.

## 18.3 Code lists: the default schema, your own, export

### The idea

The shipped schema is a stand-in. Your company has its own list of disciplines, and the labels are only useful downstream when
they use yours.

### Try it

1. In the Classification tab, open **Settings…** and then **Schema**.
2. To use a Throughline list, click **Import Throughline list** and pick the JSON file of the `Discipline` list. The tab names any
   entry it skips (another list, retired values) and warns when an entry has no description.
3. To use a schema file of your own, click **Load schema file**. Plain messages list every problem in it. **Use built-in schema** goes back.
4. Run **Classify all** again. A new schema has a new identity, so old cache entries and overrides are not mixed in.
5. Open **Export…** and choose **Export CSV**, **Export JSON** or **Export Throughline JSON** to save the results.

### How it works

A schema is a JSON file (`xray-classification-schema/1`). Each discipline has a code, a label, a short description and its
sub-disciplines. The description is what the decision model reads, so write it for a reader who must choose between options.
The MasterFormat list (2018 edition) is part of the schema too.

The built-in rules speak in the codes of the default schema. If your code for mechanical is `M`, give it a `rules_key` of
`MEC`, and the rules keep working for you. The Throughline importer reads that from the list's `rules_key`, its crosswalk, or
the code itself.

The results are written to the model as a property set, by default `XR_Classification`, with `Discipline`, `SubDiscipline`,
`MasterFormatDivision`, `MasterFormatTitle`, `Confidence`, `Source`, `Model` and `NeedsReview`. You can query them like any
property: `where XR_Classification.NeedsReview = TRUE`. **Save needs-review set** opens the set editor with that query, so the
list stays current (chapter 8).

The exports: **Export CSV** and **Export JSON** hold the GlobalId, the codes, the top two disciplines with probabilities, the
confidence, the source and, for committed answers, who confirmed it and when. **Export Throughline JSON** holds the code list
as rows plus each element's discipline. It can be imported again with the same importer.

### Choices and settings

- The default schema's disciplines include `PIP`, `MEC`, `ELE`, `INS`, `CIV`, `STR` (from the Throughline list) and `ARC`, `PLB`,
  `FPR`, `TEL`, `GEN` (added).
- `schemaUrl` in a parameters file loads a schema from an address. The settings for the classifier are in a `classify` section of
  the parameters; the API keys and the Hugging Face token are not.
- Appendix B lists every setting.

### Limits and gotchas

- The MasterFormat list is the shipped one. Throughline has none to import.
- A discipline added by the project, such as `ARC`, has no crosswalk to the company list. The Throughline export lists such
  codes under `needs_crosswalk`. A closed company list takes company codes only: load the real list before you load results
  elsewhere.
- Results held in the model are not saved with it. Export them, or write them into a copy of the IFC (19.3).

## 18.4 [D] Calibration and truth files

### The idea

If you change rules, schema or model, you need to know whether the labels got better. For that you need a file with the
right answer for every element: a **truth file**.

### Try it

From the `web` folder of the source:

```
npm run classify:truth -- --ifc <model.ifc> --truth <truth.json> --arms rules,majority
```

The command checks the truth file against the schema, converts the IFC, runs the classifier arms and prints tables
of accuracy per discipline, sub-discipline and division. Add `xsmall`, `base2`, `d3` or `hybrid-d3` to the arms to include the
models; those need their model files.

### How it works

The truth file is `xray-truth/1`: for each GlobalId a name, an IFC class, and the right discipline, sub-discipline and
division. A sub-discipline or division may list alternates that a lenient column accepts. Exit code 0 means done, 2 a bad truth
file or an element without a truth entry, 3 a failure of the converter or the bench, 64 bad usage, so the command can run in CI.
Results are cached per signature in the output folder, so a rerun costs nothing.

The repository ships a truth file for the Process plant (`models/Process-Plant.truth.json`) and an independent water works model
(`models/independent/Water-Works.ifc`) that the rules were not tuned on.

### Limits and gotchas

- The Process plant truth is one synthetic plant: 2,957 elements. Numbers from it are measurements, not a general result.
- The rules were written while looking at that plant. The independent model exists to check that they are not memorising it.

### See also

Chapter 18A (facets, the By classification tree, colour by facet), chapter 18B (concrete), chapter 8 (queries over the classification properties), chapter 19 (writing results into the IFC), chapter 20 (carrying
decisions into a new model version).
