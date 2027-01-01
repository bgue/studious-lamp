# A-S5: the record page takes a key, and never says a lapsed permit is Active

Deviation: the header's `since <time>` badge is left off a permit shown as Lapsed, or shown with no
state word (no `permits.view`). It dates the stored state, so "Lapsed ... since <issue time>" misled.

## Done (`packages/tl-web/src/tl_web/pages/record.py`)
- A path segment that is no id is read as a key of the path's project; found: 303 to the id page with
  only a known tab and `mode=technical`. A hidden key and an unknown one get the same 404 bytes.
- `forms.Distribution`, by key or id: 303 to `/web/forms/my?project={project}`.
- `permits.Permit`: the state line is the permit view's state with `as of`, or empty when the read is
  refused; no Details `Status` row. A failure the API does not map still raises.

## Tests
- New `tests/test_web_record_links_by_key.py`: red first (9 failed), then green; 17 passed under
  `--adapters sqlite,postgres` (the distribution case is SQLite only).
- No existing pin changed.
- `just check` passed. The new file, `test_web_record*.py`, `test_web_plain*.py`,
  `test_web_confidentiality_walk.py` and `test_web_imports.py`: 197 passed.
- `just demo P2-QR` passed on SQLite and Postgres.
- `TL_DEMO_BACKENDS=sqlite CLAUSES=4 just demo P2-WEB-A`: the lapsed check passes; it stops at
  `/web/p/P200/permits` (404, that page is not built yet).
- The whole web gate was not run here (full suite on the hosted runners).

## Mutation check
Sentinel (state line says Active) killed; 5/5 killed: other-project scope test, Status row drop,
`since` condition, unmapped-error re-raise, `mode` carried on the redirect.

## Other places on this page that could print the stored state
- Title and heading are the record's own title; technical mode adds the version only.
- Every tab of a lapsed permit, plain and technical, holds no "Active" (tested).
- Badges: `since` handled above; link counts carry no state.

## Outside this piece
- The terminal's record view still prints the stored state (ticket A-S7).

## Security review (@ac02444db): 1 MD, 3 LO
- F1 MD fixed: the clock is read before the state, so a permit that lapses in between never shows Active at a later time (new test, fails on
  the old order).
- F2 LO fixed: a refused state read says `state not shown`; the conformance mark no longer stands alone.
- F3 LO: a key that holds `/` still answers 404 (fails closed): DEFERRED. F4 LO: one more statement for a hidden key, as in the API: accepted.
