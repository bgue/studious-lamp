# P2-WEB STATE  r=3 base=7a5ef3ef4 C=C0 ck=- gate=n/a wt=/home/user/wt/web-plan

## BOARD
A-T08 t mrg f - log hooks, page clock; W0
A-T02 t mrg f - read mirrors; W0
A-T06 t mrg f - site day and time; W0
A-S6 p mrg f - demo red; W0
A-S5 p mrg f - record page; W1
A-S4 p mrg f - suspend, resume; W1
A-T05 t mrg l - phone layout; W1
A-S7 p mrg f - terminal permit state; after S5
A-T00 t mrg f - stubs, walk; A-G1 yes
A-S2 p mrg f - next list; A-G2 yes
A-T03 t mrg f - inspections; on t00
A-T04 t mrg f - permits; on t00
A-S3 p mrg f - feed; on t00
A-S1 p disp f - today; on all others

## DEC
D1 2027-01-01 scaffolds, issues: kit registers suffice; README
D2 2027-01-01 no /web/go route, no menu table, base.html untouched; README
D3 2027-01-01 web act rows in WEB_ACTION_UI, Suspend and Resume only; A-S4
D4 2027-01-01 plan check r1 all accepted; PLANCHECK-r1.md, README
D5 2027-01-01 record page split out (A-S5) so it merges without A-G1; README
D6 2027-01-01 fill code is account-bound, survives sign-in; README OQ1
D7 2027-01-01 docs ticket folded into DONE round; README
D8 2027-01-01 Resume: confirm and version, no reason (the command has no field); orch
D9 2027-01-01 F1 terminal: A-S7; records API and MCP read: DEFERRED, before first site use; orch
D10 2027-01-01 no account lacks a module read: tests without the word patch `module_roles.holds_word` as `test_web_log_hooks.py` does (A-S1, A-T03, A-T04, A-S5)
D11 2027-01-01 A-S4 review: Resume shows reason, holder, validity, newest gas test and checks both; Suspend never needs a version (stop wins); A-S4 rulings
D12 2027-01-01 owner: yes to gate A-G1 (test_web_imports.py, walk.py, clock fixture), exactly the README block
D13 2027-01-01 `WebLog.kept_query()`: a log names the query its panels and filter box keep (A-T04 report)
D14 2027-01-01 owner: yes to gate A-G2, exactly the README list of return addresses

## SEC
F1 HI open today: lapsed permit reads "Active" on web record page (header, Details Status),
  terminal record screen (widgets/record_view.py:259) and GET /records/{id} (stored status).
  Permit log, board, permit API, scan card say Lapsed. Web alone: A-S5 (needs A-T02). Terminal
  and records API: not in A, see Q3. MCP record read not checked.
F-link MD open today: every notice link /web/p/{p}/records/{KEY} is 404 on the web (signed in);
  signed out the address is dropped. Terminal and API unaffected. Alone: A-S5 (404), A-S2 (next).
F2 HI planned, not in the tree (web has no Resume yet): A-S4.

## OPEN
Q4 W1..W8 defaults stand unless owner answers needs owner raised r1

## NEXT
1. Dispatch W0: A-T08, A-T02, A-T06 (one workflow), A-S6 (builder).
2. Merge W0; dispatch A-S5, A-S4, A-T05 (merge at once), A-T00, A-S2 (held).
3. Show the owner the README A-G1 and A-G2 blocks.
4. On t00: A-T03, A-T04 (branch after A-S4 merged), A-S3; then A-S1.
5. After a yes: merge t00, t03, t04, s3, s1; s2 on A-G2.
6. DONE: docs, gates, demo both backends, older demos, security review.

## REFS
Specs docs/tickets/P2-WEB/A-*.md; findings PLANCHECK-r1.md. No provided tests or stubs committed (A-T00 makes the stubs).

## TRAPS
Permit test world: default window ends 2099 since 2027-01-01 (it ended 2026-12-31 and broke real-clock users that night).
The whole tl-web suite takes 34 min here: units run the files they touch, the hosted run does the rest.
The studious-lamp venv has stale entry points: use /home/user/wt/web-plan/.venv (kit registers missing otherwise).
Demo seed today is 2026-11-06: its issued permits are Lapsed on the real clock.
