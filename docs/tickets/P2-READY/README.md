# P2-READY: fixed before any site uses the system

## Goal
Close the faults that `docs/build-spec/DEFERRED.md` owes before first site use: a screen or a read that gives a wrong
answer (a lapsed permit reads Active), a feed or free text that tells a reader something about a record they may not see,
an error or a trap that stops a person, and a check a person signs without seeing what was done. No new feature.
Out: viewers and `packages/tl-modules/models` (owner's own work), SMS provider, what the owner allowed for the first
version (Q34, Q35: asked again below, no work).

## Faults (each checked against the code on 2027-01-01)
| Fault (DEFERRED row) | Example | Unit |
|---|---|---|
| Lapsed permit reads Active in general reads | `GET /records/{id}` and the terminal list say Active for a permit whose time ran out | `S1`, `T1` |
| Feed: a hidden event removes a visible card | A burst of 2 you may see plus 1 you may not: the whole card goes | `S2` |
| Feed: `Enrichment.*`, `Action.Requested` cards name no record | Everyone sees "requested an action" on a restricted item | `S2` |
| Feed: counts are events; raw wording | "moved 2 records" for one record moved twice; "threadassigned a correspondence" | `S2` |
| "Done on" only on photo steps | A step done Monday evening, recorded Tuesday, is dated Tuesday; crew rule reads the wrong day | `T2` |
| Null character in the project answers 500 | `GET /projects/%00/travelers` | `T3` |
| Typed record id in free text tells whether it is hidden | A void reason holding a guessed id: the event vanishes for you | `S3` |
| Same through an agent's `create_record` / `propose_action` | Hidden id and never-made id answer differently | `S3` |
| Agent-proposed text takes line breaks, direction and zero-width characters | A title that reads as another one in the review queue | `S3` |
| Check page links to no evidence | Controller confirms "Fit-up" without a link to the sheet or the photos | `S4` |
| Impact report counts no travelers | Admin adopts a changed route; 40 running travelers are not mentioned | `S5` |
| Failed calibration refused when its issue cannot start | An instrument found bad cannot be blocked | `S6` |
| Controller can restrict an item, then never see it again | `set-class restricted` without the document controller role | `S6` part B (waits Q2) |

**Already gone:** `classify.py` does not look at `permits.kinds` (`tl_schema/classify.py` compares it with
`_keyed_section`): `T4` deletes the row. The permit state on the web record page and the terminal record screen
(P2-WEB A-S5, A-S7) and the permit log, board, permit API and scan card are already right.

**Left in DEFERRED (missing features, not wrong answers):** offline draft of `RaiseIssue`, person pickers, person names in
kit CLI output, certificate and instrument pickers (Q3). Rows "before agents get a first site": Q5.

## Units (10; `t` = haiku ticket, `p` = builder piece)
| Unit | Tier | What | Review | Starts after |
|---|---|---|---|---|
| `S2` | p | feed cards: counted per reader, named records, wording | full | nothing |
| `S3` | p | id-shaped and hidden characters in free text | full | nothing |
| `S5` | p | impact report counts travelers | full | nothing |
| `S6` | p | failed calibration is always recorded; (B) set-class refusal | full | A nothing, B Q2 |
| `T2` | t | "Done on" on every step form | full | nothing |
| `T3` | t | null character answers 422 | full | nothing |
| `S4` | p | check page links to sheet and photos | full | `T2` merged |
| `S1` | p | core hook "shown state", permits, API, MCP, link and trace reads | full | gate G1; `S2`, `S3` merged |
| `T1` | t | screens and CLI print the shown state | full | `S1` merged |
| `T4` | p | demo `dev/demos/P2-READY.sh`, runbooks, DEFERRED rows | full | all |

## Waves (at most 3 agents)
1. `S2`, `S3`, `T2`+`T3` (one workflow); then `S5`, `S6` as slots free.
2. `S4`; `S1` once G1 is answered and `S2`, `S3` are merged (shared `link_queries.py`, `services/workflow.py`).
3. `T1`, `T4`.

Shared files: `traveler.html` (`T2` then `S4`); `confidentiality.py` (`S2` only); `proposals.py` (`S3` only).

## Decisions
- **Feed: count per reader at read time.** Not "never fold across classes": classes change after the fact (set-class), so
  the projector would fold by the class of that moment, a rebuild would give other cards than the live run, and a hidden
  event would still split a burst. Cost of the choice: no schema change; `cur_feed_tags` gets one row per card, record and
  event (today per card and record); feed projector changes, so rebuild that projector once
  (`just rebuild-projections`, no migration, ADR-0034); two read-side queries (visibility, count).
  Cost of the other: the same rebuild, plus the projector reading class tables; no schema change either.
- Left over after `S2` (one DEFERRED row): a hidden event that extends a visible card still moves it up the list, and one
  between two events still splits the card. Closing that needs a time column on `cur_feed_tags` (core schema gate).
- `status` stays the stored workflow state in tables and handlers; every answer to a reader gives the shown state.

## Sec rows (one review at the end, range `<base>..head`)
| Row | Must hold |
|---|---|
| Sec1 | A card shows, counts and names only what the reader may read; a card with nothing readable is absent |
| Sec2 | Every card of a record event names its record, also after a rebuild of the feed alone or of all |
| Sec3 | The shown state is asked only for records already past the viewer's filter; a hook error fails the read |
| Sec4 | Text refusals answer the same for a hidden id and a never-made id, before any lookup |
| Sec5 | New evidence links show only what the reader's own reads return; hidden answers as missing |
| Sec6 | Null character: 422 or the MCP refusal, nothing echoed |

## Demo `dev/demos/P2-READY.sh` (SQLite and Postgres)
1. A permit past its time reads Lapsed on the API record, MCP record, search, the terminal list and its workflow menu.
2. Two visible and one hidden act in a burst: the lower reader sees one card of 2; no card for a hidden-only burst.
3. A plain step recorded with "Done on" yesterday is dated yesterday.
4. `%00` in a project answers 422; a void reason with an id is refused with a fixed text.
5. The check page links to the sheet and photos; a reader without access gets no link.
6. A route change shows its travelers in the impact report; a failed calibration with no usable route is recorded.

## Gate block (owner). One block; each line is answered by name
```
G1  core interface. I approve this addition:
    packages/tl-core/src/tl_core/modules.py, class ModuleSpec, after `detail_sections`:
        #: Per record type, "<dotted.module>:<Name>" in the module's own tl_mod_<name> package:
        #: (conn, record_ids, now) -> {id: shown state}, only for records, not voided, whose stored
        #: state is out of date at `now` (a permit: Active to Lapsed). A record with no stored state
        #: is left out. Called after the viewer's filter, at most 500 ids a call, never for a page
        #: without such a type. `now` is read once per read. A ref that does not resolve, or an
        #: error of the hook, is an error of the read, never the stored state.
        shown_states: Mapping[str, str] = field(default_factory=_no_words)
    The general reads (record, lists, search, links, trace, link picker, key detection, MCP, webhook
    record) give the shown state in `status` (`other_status` on a link) and in `state_label` on the
    workflow read. No new response field. The stored state stays `state` on the workflow read.
    Filters, counts, sorting by status and the lake use the stored state. (ADR-0102, written by S1.)
    Your line: "G1 approved"   (or "G1 no: <what instead>")
Q1  Your line: "Q1 default" (`status` says Lapsed) or "Q1 second field" (`status` stays Active)
Q2  Your line: "Q2 default" or "Q2 warn only"
Q3  Your line: "Q3 default" or "Q3 build the pickers"
Q4  Your line: "Q4 default" or "Q4 leave free text"
Q5  Your line: "Q5 default" or "Q5 include agents"
Q6  Your line: "Q34 keep" / "Q34 change"; "Q35 keep" / "Q35 change"
```
No schema, access word, permission snapshot or walk row changes in this increment. A unit that finds it needs one stops.

## Owner questions (plain words)
1. **What should an outside program read for a lapsed permit?** Example: a program asks for permit PTW-12, whose time ran
   out. Default: `status: Lapsed`, as the permit screens already say. Price: a search for `status:Active` still finds it.
   The other way keeps `status: Active` and adds a second field; a program that ignores that field reads Active.
2. **A controller restricts an item they could not see afterwards. Stop them?** Example: without the document
   controller role, they restrict weld W-7 and it is gone for them. Default: refuse, with a text that says which role.
3. **Screens cannot choose instruments or a certificate.** Example: a pressure result recorded on the phone names no
   gauge, so an out-of-date gauge is not caught there. Default: leave for a later increment and write it in the runbook.
4. **Refuse record ids in reasons and locations?** Example: pasting a 26-character internal id into a void reason is
   refused; keys like `P123-NCR-0042` still work. Default: refuse. `S3` starts on the default.
5. **Agents: close their two gaps now?** Example: an agent reads the traveler of an issue through the plain record read.
   Default: no, decide when agents first go to a site.
6. **Asked again (Q34, Q35):** someone who cannot see a restricted item can still learn who acted on its package, its
   type from a refusal, and that a hold point on it was rejected. Keep for now? No default; you allowed it for v1.

## Plan check
2027-01-01, planner tier, 15 findings, all accepted: F1, F3, F4 gate G1 and Q1 (the shown state goes in `status`); F2 falls away;
F5 to F8 `S2`; F9 to F11 `S3`; F12 `T3`; F13 `S6`; F14 `S5`; F15 waves. `S1`, `T1`, `T4` have specs (T4 is a builder piece, by size).
