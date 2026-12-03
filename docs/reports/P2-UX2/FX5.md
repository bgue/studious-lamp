# P2-UX2-FX5: P2-UX1 demo clause 1 (rob reads someone)

Verdict (b): the demo's expectation predates the default source; not a U1c regression, no product change.
- Proof: the demo fails identically on trunk 522f9dc5 (scratch worktree, before U1c), so U1c did not cause it.
- Cause: the demo world never sets `ui.people_source`, so it is `members` (default since P2-UX1-U1b). Rob holds
  superuser grants on P123, so he is a project member and the members read legitimately names Maria to him.
  D8 line: "Author names follow `ui.people_source`"; under `members` a member is named.
- Fix: the world sets `ui.people_source = admin` (company) in dev/demos/P2-UX1.sh. Under `admin` only the accounts
  list names people, which Rob cannot read, so he reads `someone`; U1c names no author under `admin` (D8, nothing extra).
- Clause text and the driver are unchanged. `bash dev/demos/P2-UX1.sh`: PASS clause 1 (144 s). No tests touched.
