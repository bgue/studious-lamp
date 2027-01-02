# ADR-0103 — Decisions taken while the owner was away, 1 to 3 January 2027

Status: proposed
Date: 2027-01-01
Deciders: orchestrator session; the owner reviews it on return
Brief sections: none

## Context
On 2027-01-01 the owner approved three gates ("Yes- proceed without askjng"), then wrote: "I'm offline for 36 hours" and "Just add
things to the adr". Questions that would have gone to the owner are decided here with the recommended default, and the work goes on.
Every row can be undone as its last column says. A row the owner turns down becomes a fix ticket.

## Decision
Take the safer reading where the default was open, keep what the owner allowed before, and write each choice below.

| # | Question | Chosen | Why | To undo |
|---|---|---|---|---|
| 1 | P2-READY Q1: what an outside program reads for a lapsed permit | `status: Lapsed` (gate G1, approved) | A program that ignores a second field would read Active | ADR-0102; one hook line of the permits module |
| 2 | P2-READY Q2: a controller restricts an item they could not see afterwards | Refused, with the role that is needed | They lock themselves out and cannot undo it | One check in `techreg/handlers/classify.py` |
| 3 | P2-READY Q3: instrument and certificate pickers | Later | A missing feature; the runbook says so | Plan a unit |
| 4 | P2-READY Q4: record ids in reasons and locations | Refused; keys still work | A typed id tells whether a hidden record exists | One helper in `tl_core/text.py` |
| 5 | P2-READY Q5: the agents' two gaps | Later, before agents get a first site | No agent works on a site yet | Plan a unit |
| 6 | P2-READY Q6: Q34 and Q35, the hints about hidden items | Kept as allowed for the initial version | The owner's earlier answer | Register slice 2 |
| 7 | P2-WEB B1, B2: decide proposals and sent forms on the web | No, read only | A new way to approve is the owner's | Held unit `B-S3` |
| 8 | P2-WEB B3: a toolcrib page | No | The terminal line stays | Plan a unit |
| 9 | P2-WEB B4: run the weekly plan from the web | Yes; confirm on Open, Commit and Close; Close for controllers only | The same rights as in the terminal | Leave out `B-S2` |
| 10 | The start check of the lapsed-permit hook | A wrong hook reference fails at the first read, not at start-up | Gate G1 lists the lines of `modules.py` exactly; a start check would be one more | Ask for the extra line, move the check |
| 11 | Sent forms on the web: answers that point to a record | The record's key as the reader may see it, never the stored id; no Open link | An id of a hidden record would be told | `pages/submissions.py` |
| 12 | Weekly plan forms | "Done" also asks once; the lists of IWPs and reasons start blank | No act on a wrong line by one tap | `pages/weeks.py` |
| 13 | Weekly plan buttons on a phone | One `Done` and one `Missed` button; the form asks which IWP | Two buttons per IWP filled a phone screen from about eight IWPs | `pages/weeks.py` |
| 14 | An older gap: the events of a link from a hidden post are readable, with the post's id, author and time | Fixed now as its own piece (P2-READY S7), with a check that open posts lose nothing | It tells a reader of a restricted post; found by the S2 security review | Drop the piece |
| 15 | Where a typed record id is refused | One check where events are written, for the event types that are hidden by what they name; every field is refused unless it is a known reference | Field by field left gaps (security review of S3); a new field is now safe without anyone thinking of it. A register item's key or property value can no longer hold an internal id | `tl_core/typed_ids.py` and its call in `tl_adapters/_unit.py` |
| 16 | An agent proposes a form with a question that picks a record | Allowed: an id passes only in an answer whose question, in the form's own template, picks a record; in any other answer it is refused | Refusing all ids would stop agents filing such forms; allowing the field by name would reopen the gap for typed answers. Adds one optional field to `ProposableCommand` | `reference_paths` in `tl_core/modules.py` and its use in the forms module |
| 17 | Older side reads that show the links of a hidden post: key suggestions, the analytics copy, a count in the document register | Fixed in the same piece (S7 round 2) instead of later | They answer the same question the piece closes; found by its security review | Drop round 2 of S7 |
| 18 | A step recorded by two people: whose check sheet and files the check page shows | Everybody's, in the order recorded | The confirmation signs every record of the step; a note that only the first is shown would leave the signer to look for the rest | Read only `evidence_json` in `tl_mod_route/views.py` |
| 19 | May a step be confirmed while one of its two cited check sheets was returned or voided since? | No: every cited sheet must stand (piece S9) | The signature covers every record of the step; the signer can refuse the step, and it is recorded again | Judge the newest sheet only, as before, in `require_sheet_stands` |
| 20 | May a person or an agent type a record's internal id in a chat message? | No, refused with the same words as elsewhere; `#KEY` names a record. A message that arrives by SMS or a chat bridge is always kept as it came | The event of a message with the id of a restricted record is hidden from its writer, so the writer learns that it is one. Losing a message from site would be worse than that hint | Drop the check in the handlers of `PostThreadMessage` and the dispatch |
| 21 | What does a subscriber cleared for restricted records get when a proposal, chat message, IWP, weekly plan, register item, traveler, assignment, transmittal or counter event names a restricted record? | The trimmed notice (`thin`): which event, about which record, no content. Before, the full content | ADR-0016 lets restricted content out as a trimmed notice only; the receiver fetches the rest with its own rights | Ask `names_hidden(LOWEST)` for post events only, in `Dispatcher._enqueue` |
| 22 | A null character in the query of an API read | Refused with 422, as in a path. Two lists (travelers, assignments) answered "no rows" before, other reads failed with an error 500 on Postgres. The web pages still open with nothing found | One answer for every read and both databases; no real text holds this character | The query part of `_holds_nul` in `tl_api/nul_guard.py` |
| 23 | The program read of a sent form (`GET /forms/submissions/{key}`, and its event) holds the stored id of a picked record, beside what the reader may see of it | Left as it is; screens and the command line print the key or `not available` | A program needs the id to send a draft again. An id alone names nothing, and asking for a hidden one answers as one that never existed | Show the looked-up text in the value for everybody but the author, in `tl_mod_forms/views.py` and for the events |
| 24 | Which check sheets must stand for a system's certificate? | Every sheet that a record of the step's newest attempt cites, also after the confirmation; before, the newest record's only. A walkdown whose newest record cites no sheet still fails. A signature given while all stood reads "changed since signing" once one of them is voided or returned | A certificate should not rest on a sheet somebody took back; the safer side only holds more | `_sheets` and `_failed` in `tl_mod_completions/holds.py`, `covered` in `attest.py` |

## Not decided here: waits for the owner
- A merge to `main`, a release, publishing anything, the event baseline (`just compat-update`), deleting remote branches.
- ADR-0045, 0100 and 0101, still `proposed`; SMS and chat providers; the model and drawing viewers.
- Lines in protected files beyond the ones the owner saw. A unit that needs one is built and held, and listed here:

| Unit | What it needs | State |
|---|---|---|
| P2-READY S6 part B: restricting an item is refused to a person who could not read it afterwards | `tests/confidentiality/test_techreg_rows.py`, `test_an_actor_who_cannot_read_the_replaced_item_gets_no_new_answer`: line 1188 restricts as `con`, who is now refused; the test would expect that refusal. Also a cleared actor for the module kit's conformance suite (`tl_testkit`, not protected) | **Test edits approved by the owner 2027-01-02; merged the same day.** `KitCase.actors` names the cleared person of the conformance suite |
| P2-READY S2: a feed card tells each reader only what they may read. Security review passed | Two expectations of `tests/confidentiality` that pin the old feed. (1) `test_rt1_walk.py`, lines 394 to 396: a card goes only when **all** its records are hidden, so the condition becomes `if not i["record_ids"] or not all(cf.is_hidden(conn, rid, READERS[reader]) for rid in i["record_ids"])`, and its docstring says so. (2) `twin_channels.py`: the entry `"feed-card-group"` of `LEAKS` goes, as the leak it excuses is closed; the walk then checks the feed without that excuse | **Test edits approved by the owner 2027-01-02; merged the same day.** After the upgrade the feed is rebuilt once, before the services start (runbook) |
| The feed's `event_count` field (S2, finding F6) | One line each in `tl_core/feed/types.py`, `schema/core/feed.yaml` and `openapi.json`: the number counts only the events the reader may read | Wording of a released field; still open, S2 is merged without it |
| P2-READY S10: a feed card is withheld when its event names a record the reader may not read, as the event itself is. Security review passed | One entry in `LEAKS` of `tests/confidentiality/twin_channels.py`, `"feed-card-group"`: the walk then accepts that the feed also lacks the "defined a transmittal" card for a reader who may not read a revision the transmittal lists. The name is that of the entry removed for S2, the reason is a different one. The exact lines are in `docs/reports/P2-READY/S10.md` (branch `p2/register-ready-s10`) | **Asked 2027-01-02, no answer yet; built and held, not merged.** Full run on both databases: only `test_twin_walk` fails, for two readers; with the entry tried in memory it passes |
| P2-READY S3: a record id typed into free text is refused where events are written | One line of `tests/confidentiality/test_techreg_sections.py` (95): the test builds an item key from a whole id, which the rule now refuses. New: `return self.item("piping.line", key=f"L-{new_ulid()[-12:]}", values={"piping_line": data})`. What the 7 tests prove stays the same | **Test edits approved by the owner 2027-01-02; merged the same day** |

## Consequences
- Contracts changed: none beyond the gates named above.
- Tickets re-issued: none.
- Gates affected: the owner reviews this file; `docs/reports/APPROVALS.md` holds the merges.

## Alternatives considered
| Option | Why not |
|---|---|
| Stop and wait 36 hours | The owner asked for the work to go on |
| Take every open question as approved | Some cannot be undone; those wait |
