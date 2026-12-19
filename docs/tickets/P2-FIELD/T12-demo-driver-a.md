# P2-FIELD-T12: demo driver world and clauses 1 to 3 (bind, notice, stop): `p2_field_world.py` and `p2_field_demo_a.py`

Status: draft until S3, S4, T06 and T07a merge (r4 2026-12-19); every interface below is copied from the S3, S4 and S2b specs and must be confirmed against the merged code first (a stale name is Blocked)
Tier: haiku
Kind: ticket
Review: lite (demo driver, no access path; the demo itself is the test, precedent P2-RT1-T5c)
Labels: dev, demo
Depends on: T01 (script and dispatcher, merged); T06 (the roster and permits); S2b; S3 (notifier, `NoticeWorker`); S4 (`receive`, `ReceiveEnv`); T07a (the page of clause 1). Clauses 4 to 6 are T13, 7 to 10 T14: both import the world this ticket creates, so T13 and T14 are dispatched after T12 merges.
Branch: `p2/field-t12-demo-driver-a`
Worktree: `/home/user/wt/field-t12`

## Haiku-ability check (`01-tiers.md` section 6), run r4 (re-run when the dependencies merge)
1 files to read: `dev/demos/p2_rt1_world.py`, `p2_rt1_demo.py` (the dispatcher shape), `dev/demos/p2_field_demo.py`, `packages/tl-web/tests/conftest.py` (lines 255 to 310: the app), the channel tests' `channel_support.py`, this ticket (6): yes. 2 interfaces exist once the dependencies merge: yes then. 3 the check is the demo itself: `TL_DEMO_BACKENDS=sqlite CLAUSES="1 2 3" just demo P2-FIELD`, and the clause list below is its specification: yes. 4 about 380 lines of code (world 190, clauses 190), 2 files plus a 40-line test: yes (the supervisor's estimate; the world is cut to what T12 to T14 call, and a builder at 450 lines stops and reports, the split is then T12 world and clause 1, T12b clauses 2 and 3). 5 no builder-table row: yes. 6 no schema, dependency or interface change: yes. 7 a reviewer verifies from the diff and the demo output: yes.

## Goal
`dev/demos/p2_field_demo_a.py` exposes `CLAUSES = {"bind": f, "notice": f, "stop": f}` (T01's dispatcher imports it) and `dev/demos/p2_field_world.py` is the shared world: one process, one ledger (`TL_DB`), both fakes in this process (the fake outbox is process-local, D30), the web app in this process over a `TestClient`, an injected clock. `CLAUSES="1 2 3" just demo P2-FIELD` prints `PASS clause 1`, `2`, `3` on sqlite (and, when Postgres is up, on postgres). The driver imports no `dev.seed`.

## Brief references (pasted; README "Demo" clauses 1 to 3, D14, D30)
1. **Bind.** Each person proves an address on their own signed-in page: code to the fake, typed back; three wrong codes void it; an `agent:` or `sim` account is refused at bind; an admin cannot bind for another person; the events hold the binding id and a keyed hash, never the number or user id; `Binding.OptedIn` records the consent text version.
2. **Notice.** A punch item raised with assignee `user:rgarcia` puts one line in the fake SMS outbox and one for `pnair` in the fake chat outbox: key, kind word, link, nothing else; a person bound on both kinds gets it on the preferred kind only; the same notice is in the web feed.
3. **STOP.** `STOP` by SMS, and `LEAVE`, `ARRET` or the "Stop notices" press in chat: exactly one confirmation naming `START`, then silence; `STOP crane zone B` is an opt-out and plans no command; a later punch notice reaches the feed only; `START` reverses it.
People: `rgarcia` (SMS), `pnair` (chat), `lchen` (both kinds), `mokafor` (chat), `hsato` (admin of the channel); password `P2_FIELD_PASSWORD`; the roster and two permits come from the seed section `channel` (T06). Time comes from an injected clock (D14); the default instant is a weekday 15:00 Toronto time, outside quiet hours.

## Interfaces to create (the world; T13 and T14 import exactly these)
```python
# dev/demos/p2_field_world.py
class Clock:                       # settable, tz-aware UTC; set(dt), advance(timedelta), __call__() -> datetime
class World:
    def __init__(self) -> None     # reads TL_DB, P2_FIELD_PASSWORD; load_channels(allow_fakes=True); builds the app as conftest.make_app and a TestClient per person on demand
    clock: Clock ; sms: FakeSms ; chat: FakeChat          # the process-wide instances from provider(); reset() at start
    def rows(sql, **p) -> list[dict] ; one(sql, **p) ; scalar(sql, **p)      # read-only, as p2_rt1_world.World
    def act(person: str, command: str, **fields) -> Any    # run a module or core command in process as the person (principal of that account, source "web", scope as the command needs); a refusal is returned as the raised exception object, never swallowed silently
    def web(person: str) -> Web                              # signed-in TestClient: get(path), post(path, data) with the csrf token handled
    def ensure_bound(person: str, adapter: str, address: str) -> str   # binding id; binds through StartBinding and ConfirmBinding with the code read from the fake outbox, only if no active binding exists
    def raise_punch(by: str, assignee: str) -> str          # a punch item through the seeded project and the quality commands; returns its key
    def work(self) -> None                                   # NoticeWorker.run_once(clock) once
    def inbound(adapter: str, sender: str, text: str, *, message_id: str | None = None) -> Any   # builds the request with the fake's request_for_message and calls receive(env, adapter, request)
    def press(adapter: str, sender: str, action_id: str, message_ref: str) -> Any
    def outbox(adapter: str) -> list[Any] ; def lines(adapter: str, to: str) -> list[str]
    def feed(person: str) -> list[str]                       # the project feed lines the person can read (JSON read through the app)
def check(cond: bool, text: str) -> None  # prints "ok <text>" or raises AssertionError(text)
```
Constants: `PROJECT = "P200"`, `SCOPE = "project:P200"`; numbers `rgarcia +14165550101`, `lchen +14165550102`; chat ids `pnair pn-2001`, `lchen lc-2002`, `mokafor mo-2003`. The exact names of the S3 and S4 calls (`NoticeWorker`, `NoticeEnv`, `ReceiveEnv`, the opt-out hooks `apply_opt_out` and `apply_opt_in` passed in, the command runner) come from the merged code: confirm them first.

## Clause specification (each clause prints `ok ...` lines and returns a RESULT text; an unmet check raises `AssertionError`)
1. `bind`: for `rgarcia` (fake-sms) and `pnair` (fake-chat) through the web page of T07a (`web(person).post("/web/me/channels/start", ...)`): the code appears in the fake outbox and not in any page; three wrong codes void the proof (each answer is the bad-code text); a new start with the right code activates; `Binding.OptedIn` exists with a consent text version. Refusals: a sim or agent account (create one in process) cannot `StartBinding`; `hsato` cannot bind for `rgarcia` (a form field `account` changes nothing; `StartBinding` with an `account` key raises a validation error); after the clause every event of the binding streams is scanned for the number, the chat id and the code: none; `address_hash` is present and is not a plain hash of the number. RESULT: `bound 2 people, 3 refusals, events clean`.
2. `notice`: `ensure_bound` for `rgarcia` sms, `pnair` chat, `lchen` both kinds; raise a punch item for each assignee text `user:rgarcia`, `user:pnair`, `user:lchen`; `work()`; the fake SMS outbox holds exactly one line to `rgarcia`, the chat outbox one to `pnair`, `lchen` gets one on the preferred kind (chat) and none by SMS; each line is `Throughline: punch item <key> needs you. <link>` and holds no title or other text (compare to the template with the key and link filled); the same notice is in each person's feed lines. RESULT: `3 notices, one per person, same lines in the feed`.
3. `stop`: `inbound(sms, "+14165550101", "STOP")`: exactly one outbound line naming START; `raise_punch` for `rgarcia` then `work()`: no new SMS line, a feed line with the reason; `inbound(..., "START")` re-opts in and the next notice is sent. In chat: `LEAVE` (pnair), then `START`, then the "Stop notices" press (action id from the fake chat's fixtures), then `START`: one confirmation each, silence between. `ARRET` from `lchen`'s SMS and `STOP crane zone B` from `rgarcia`: each is an opt-out with one confirmation and no row in `ch_session` and no suspended permit. Both bindings end opted in again. RESULT: `5 opt-outs, one confirmation each, START reverses`.

## Steps
1. Read `p2_rt1_world.py` and `p2_rt1_demo.py` for the shape (a `run_clause` table, `check` and `miss`); write the world with the interfaces above; keep every SQL read-only.
2. Write the three clause functions in `p2_field_demo_a.py` and `CLAUSES`.
3. Run the acceptance command; paste the `ok` lines of each clause into the report.

## Context (read these, nothing else)
`dev/demos/p2_field_demo.py`, `dev/demos/P2-FIELD.sh` (header and `run_backend`), `dev/demos/p2_rt1_world.py`, `dev/demos/p2_rt1_demo.py` (1 to 90), `packages/tl-web/tests/conftest.py` (255 to 310), `packages/tl-modules/channel/tests/channel_support.py`, `docs/templates/haiku-report.md`. may explore: `packages/tl-testkit/src/tl_testkit/channels/` (the fakes' test API: `request_for_message`, outbox).

## Allowed paths
`dev/demos/p2_field_world.py` (create), `dev/demos/p2_field_demo_a.py` (create), `tests/tools/test_demo_p2_field_world.py` (create: imports the world without a ledger and checks `Clock`, `check` and the CLAUSES keys), `docs/reports/P2-FIELD/T12.md`. Not allowed: `P2-FIELD.sh` (T01's; a needed change is Blocked), `p2_field_demo.py`, any `packages/` file.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_field_world.py tests/tools/test_demo_p2_field_script.py | tee .gate/summary.txt
TL_DEMO_BACKENDS=sqlite CLAUSES="1 2 3" just demo P2-FIELD
```
Expected: `gate: PASS`; `PASS clause 1`, `2` and `3`. Commits `P2-FIELD-T12: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T12.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the fake numbers and chat ids as above; D? `ensure_bound` is used by clauses 2 and 3 so that each runs alone, default yes.

## Escalation triggers
Stop and report *Blocked* if: a name from the S3, S4 or S2b specs differs from the merged code; the app cannot be built in this process with the fakes loaded; a clause needs `P2-FIELD.sh` to change; a check fails and the cause is the product, not the driver (report the clause, the check and the output: the supervisor routes it to the piece); two attempts at one failing check have not passed it.

## Blocked
(implementer writes here)

## Decision
D14, D19, D30 (r4, STATE).
