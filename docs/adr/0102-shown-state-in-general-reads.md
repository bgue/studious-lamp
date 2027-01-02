# ADR-0102 — General reads give the shown state

Status: proposed
Date: 2027-01-02
Deciders: P2-READY builder (drafts); the owner approved the module hook (gate G1)
Brief sections: §5.2, §8; ADR-0016, ADR-0010

## Context
A permit's stored state stays Active after its time ran out. The permit log, board and export show
it as Lapsed, but the general reads (a record by id or key, lists, links, trace, search, the
workflow panel, webhook bodies) said Active.

## Decision
1. The module spec names a hook per record type, `ModuleSpec.shown_states`:
   `(conn, record_ids, now) -> {id: shown state}`, for records whose stored state is out of date.
   `tl_core.shown_state` calls it after the viewer's filter, at most 500 ids a call.
2. The shown state goes in the field the read already has: `status`, `other_status`,
   `state_label`. There is no second field: a program that ignores one would read Active.
3. It is computed at read and never stored. A hook that does not resolve or fails is an error of
   the read, never the stored state.
4. The permits hook uses the rule of the permit log: Active with no end, or with an end at or
   before `now`, is Lapsed.

## Consequences
- `status:Active` still finds a lapsed permit and prints it Lapsed; counts, sorting, `ETag`,
  events, rules, enrichers and the lake keep the stored state.
- One statement more per read that holds a hooked type; none otherwise.
- Module views that print another record's status and text-channel replies are not covered.
- `workflow_status` keeps `state` and `options` stored; only `state_label` reads Lapsed. The
  `state` of `GET /records/{id}/actions` is the stored one too: it goes with the actions offered.
- A fault of a hook is a server error with a fixed text. In the webhook dispatcher it holds back
  all deliveries until it is mended, like any read that fails there: nothing is lost or sent with
  the wrong state, and the worker shows the error.

## Alternatives
- A second field for the shown state.
- A job that stores Lapsed: late by its schedule, and it changes the workflow.
