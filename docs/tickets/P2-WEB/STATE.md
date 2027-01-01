# P2-WEB STATE  r=1 base=7a5ef3ef4 C=C0 ck=- gate=n/a wt=/home/user/wt/web-plan

## BOARD
A-S0 p todo f - stubs, imports and walk lines; owner gate
A-S1 p todo f - today page and link
A-S2 p todo f - record links, next list
A-S3 p todo f - feed page, read only
A-S4 p todo f - web act rows
A-T01 t todo f - demo red
A-T02 t todo f - read mirrors
A-T03 t todo f - inspections page
A-T04 t todo f - permits page
A-T05 t todo l - phone layout
A-T06 t todo f - site time
A-T07 t todo l - docs

## DEC
D1 2027-01-01 scaffolds, issues: kit registers suffice, no pages; README
D2 2027-01-01 no /web/go route, no menu table, base.html untouched; README
D3 2027-01-01 web act rows in WEB_ACTION_UI, terminal unchanged; A-S4
D4 2027-01-01 "mine, today" filtered by the page, no API change; A-T03
D5 2027-01-01 notice links carry keys and 404 today; record page takes a key; A-S2

## SEC
(none)

## OPEN
Q1 plan check of README needs orch raised r1
Q2 W1..W8 defaults stand unless owner answers needs owner raised r1
Q3 "button wording" has no source row; which button? needs orch raised r1

## NEXT
1. Plan check; answer findings in README.
2. Dispatch W0: A-S0 (owner gate A-G1), A-T01.
3. Then waves W1..W5 per README.

## REFS
Specs docs/tickets/P2-WEB/A-*.md. No provided tests or stubs committed yet (A-S0 makes the stubs).

## TRAPS
The studious-lamp venv has stale entry points: use /home/user/wt/web-plan/.venv (kit registers missing otherwise).
