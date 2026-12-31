# P2-COMPLETIONS: questions for the owner

**Answered 2026-12-30: the owner accepts the default of all 23 questions.** What each default promises before first site use
stays owed (Q19, Q20, Q26, Q27, Q32, Q38, Q41). An ITR is an inspection and test record (a check done on one tag). A
category A item is a punch item or deficiency that must be closed before the certificate. "Signing" is the mechanical
completion certificate of a subsystem.

## Permission and confidentiality (only you can decide)
| # | Default, and what "no" changes |
|---|---|
| Q24 | **Yes, accept:** the older quality code that holds an issue's step reads issue rows without the confidentiality filter; its author argues that nothing can leak. No: a small fix in the quality module, then a new check of it. |
| Q28 | **Yes, for now:** creating a system and assigning tags are marked as acts an agent may propose and a rule could one day accept, although the design record said "reserved". No rule accepts anything today. No: the agent proposal tools must be rebuilt another way, or withdrawn. |
| Q29 | **Yes:** generating ITRs needs the right to create travelers as well as the right to edit systems (stricter). No: the right to edit systems would be enough. |
| Q30 | **Yes:** someone who may edit systems can put any tag into a subsystem and take it out with no engineering right, and taking a tag out before signing removes what it held. No: these acts also need an engineering right. |
| Q33 | **Yes:** if something the lowest reader may not read holds the certificate, the page says it is blocked and shows no numbers, so a reader learns that something hidden exists; such a subsystem can then be signed by nobody. No: the hold or the message must change. Cannot happen today. |
| Q34 | **Yes:** everyone who may view systems sees tag numbers, ITR step counts, keys of open category A items and the names of who recorded and who signed, without quality or engineering rights; no titles or texts. No: parts of the page are hidden from readers without those rights. |
| Q39 | **Yes:** a person who waived a tag's ITR step may also sign the certificate, as long as someone else did the walkdown. A certificate step is never waived before a walkdown is recorded. No: whoever waived a member's ITR may not sign. |
| Q40 | **Yes:** only a controller may take a punch item or deficiency out of category A, because that ends its hold on the certificate; the raiser and the assignee cannot. A route controller can still end a deficiency's hold by waiving its steps. No: anyone who may edit the item can, as before. |

## Decide before first site use
| # | Default, and what "no" changes |
|---|---|
| Q19 | **Yes:** the demo signs without keeping a frozen count of what was covered, and that is added before site use. No: it is built before the demo is accepted. |
| Q20 | **Yes:** the first ITR sheets cover construction checks only. No: pre-commissioning and commissioning sheets must be built first. |
| Q26 | **Yes:** vessels, heat exchangers, compressors, transmitters and lines have no ITR yet, so they do not hold the certificate. No: their sheets are needed first. |
| Q27 | **Yes:** the check sheet questions are demo samples and your company writes the real ones. No: say who supplies them. |
| Q32 | **Yes, accept for the demo:** a signed certificate cannot be withdrawn or reopened, so a wrong signature stays; withdrawal is built before site use. No: it is built now. |
| Q35 | **Yes:** an ITR that a second person verified counts as complete even if its sheet has a "no" answer. No: any "no" would hold the certificate. |
| Q38 | **Yes, accept for the demo:** if a finished tag's class or ITR route changes, it holds for good and the only way out is to remove the tag, which also drops its open items; a way to redo the ITRs comes before site use. No: it is built now. |
| Q41 | **Yes, accept for the demo:** when an ITR's check sheet is voided or returned after a second person verified it, the ITR still counts. The hold comes before site use, together with the way to redo ITRs (Q38), as without that way the tag could never be finished. No: it holds now. |

## Accept for the demo (already built this way)
| # | Default, and what "no" changes |
|---|---|
| Q21 | **Yes:** a tag leaves a subsystem only through completions, never with the general "remove link" button. One exception: an administrator's repair command can end any link, with a reason, and it is in the history. No: say which side is wrong; either the general button also removes members, or the repair command refuses them. |
| Q22 | **Yes:** a tag whose class has no ITR may be in a subsystem without holding it, and is listed. A tag whose ITRs are not made yet can so stop holding when someone gives it such a class. No: it would hold until a sheet exists. |
| Q23 | **Yes:** the proposed additions to the design record (ADR-0090, in the plan README) are accepted, so the record matches what is built. No: say which line is wrong; code may change with it. |
| Q25 | **Yes:** a replaced or deleted tag holds the certificate until a person removes it. No: it would drop out by itself. |
| Q31 | **Yes:** a walkdown that answers "no" to the boundary question cannot be signed until a new one is recorded ("n/a" can be signed). No: the signer decides, as before. |
| Q36 | **Yes:** a tag that has no class holds the certificate until it is classed. No: it would pass like a class without an ITR. |
| Q37 | **Yes:** an open item counts when raised from the subsystem or a tag in it, not when only the system name is typed on it; the runbook says so. No: typed names must be matched too. |

Separately from these questions, the schema, access-word and wording approvals of this work (gates G1, G2, G3 and G5 in the plan) are
still pending with you. One low-risk security note is open: an agent's pending proposal keeps tag numbers as text, which
matters only once tags can be restricted.

## Slice 1b: new questions (2026-12-31)

**Q42 to Q46 answered 2026-12-31: the owner accepts all five defaults.** Q47 to Q49 were not asked; they are built with
their defaults. Gates G6 to G10 stay pending.

A "sign code" is a short fingerprint of what a signature rests on. It is shown with the signature button and sent back
with it.

### Answer before the piece is built
| # | Plain question | Recommended default | Piece |
|---|---|---|---|
| Q42 | What should the frozen record of a signature hold? | **Counts and a fingerprint:** number of tags, ITR steps verified and waived, and a fingerprint that shows whether those records changed later. No copy of tag numbers or answers. It is worked out as the reader with the lowest clearance sees it (ADR-0090 d6 said the signer). No: say what a printed certificate must list. | S9 |
| Q43 | PERMISSION: may a certificate still be signed or waived without the sign code, through any door? | **No.** Web and command line send it for you; the API must send it; confirming it through an assignment is refused. ADR-0090 d6 amended: the module declares the check beside its holds, not through a new plug-in list. | S8 |
| Q44 | PERMISSION: who may withdraw a signed certificate? | **Anyone who may sign it,** alone, with a reason that is kept; the signer may withdraw their own. No: a second person must confirm a withdrawal (more to build). | S10 |
| Q45 | When ITRs are redone, is the whole tag redone or one step? | **The whole tag:** its ITR sheets are filled and verified again; the old ones stay in history. This works for a changed class, a changed route and a voided sheet alike. No: a second way is needed for one step. | S11 |
| Q46 | PERMISSION: who may redo ITRs, and when? | **Someone who may edit systems and may also void travelers;** never while the subsystem's certificate is signed (withdraw it first). No: say who. | S11 |

### Can wait (built with the default, changeable later)
| # | Plain question | Recommended default |
|---|---|---|
| Q47 | After a redo, a tag whose class has no ITR route any more gets no new ITR. May it then stop holding the certificate (as Q22)? | Yes, and it is listed as "no ITR for this class". |
| Q48 | A check sheet is voided after the certificate was signed. Should the certificate be withdrawn by itself? | No: the page says the covered records changed; a person withdraws. |
| Q50 | A walkdown is recorded, then ITRs of a tag are redone. May that walkdown still be signed, or must it be walked again? | It may be signed: the walkdown is of the subsystem, and the signer sees the counts of the new ITRs. |
| Q49 | Should the report `tl report completions` name who recorded and who verified each ITR? | No names, only tag, step and state. |
