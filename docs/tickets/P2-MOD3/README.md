# P2-MOD3 — create a record from a model fragment (stub; planned, not built)

Status: planned (2026-12-11). Starts after P2-MOD2 is merged (S1, S3, S5, S6 at least). The plan is the section "MOD-3: create from a fragment" of `docs/tickets/P2-MOD2/README.md`; the contract is `docs/adr/0033-viewer-host-and-fragment-contract.md` decision 3 (and 6, 7, 7a, 8). Owner go-ahead for MOD-3 in this order: 2026-12-11 (`docs/build-spec/roadmap-2026-12-10.md`).
Branch (when it starts): `p2/mod3`, from the head of `p2/mod2`.

## Objective
A person selects something in the viewer and presses Create: the web opens the create form for a requisition (labour, material, general), a punch item, an RFI or an inspection with the place prefilled from rows the person can read; on submit one unit of work writes the record, its `xref`, a `models.Viewpoint` linked to it and any photos, or nothing. An agent files the same command as a proposal. Order of targets, so a slip drops the tail: requisitions, punch, RFI, inspection.

## Ticket skeletons (ids, one line each; files are written by the MOD-3 supervisor in its round 1)
| Id | Kind | What |
|---|---|---|
| M1 | piece, full | `models.CreateFromFragment` and `models.AttachView`: resolve again as the reader, target command through the command door, `xref` through the S6 guard, Viewpoint, photos, all or nothing; `offline_drafts` row |
| M2 | piece, full | Snapshot re-encode in the bounded worker, the `snapshot` slot fixture, Viewpoint takes its model's class |
| M3 | piece, full | Prefill from visible rows only (Sec6) |
| M4a to M4d | tickets, full | The form pair per target: requisitions, punch, RFI, inspection (the tail) |
| M5 | ticket, full | `handOver` hook: upload the snapshot, post the fragment, open the form; `attach-view` from a record page |
| M6 | ticket, full | MCP `propose_create_from_fragment` and its allow line; five-reader walk |
| M7 | tickets | Demo clauses, tour shots, docs; `upload_missing` and the capture rule with a fragment create |

Sec rows: Sec1 (resolve), Sec6 (prefill), Sec7 (snapshot class), Sec4 and Sec11 (photo, late window). Gate 8: the allow lines of the create pair and the MCP tool. The owner's cheapest cut (inspection and RFI out, about 1.5 points) is not taken without the owner.
