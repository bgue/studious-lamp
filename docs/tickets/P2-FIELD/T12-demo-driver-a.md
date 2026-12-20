# P2-FIELD-T12: demo driver world and clauses 1 to 3 (bind, notice, stop): `p2_field_world.py` and `p2_field_demo_a.py`

Status: ready after T12a merges (r5 2026-12-20; every name below was read from the merged tree on `p2/field` `e6dc8d0c2`; a name that differs is Blocked)
Tier: haiku
Kind: ticket
Review: lite (demo driver, no access path; the demo itself is the test, precedent P2-RT1-T5c)
Labels: dev, demo
Depends on: T01 (script and dispatcher, merged); T06 (roster and permits, merged); T07a (the page of clause 1, merged); S2b, S3, S4, S6b (merged); T12a (the testkit door to `receive`).
Branch: `p2/field-t12-demo-driver-a`
Worktree: `/home/user/wt/field-t12`

## Haiku-ability check (`01-tiers.md` section 6), run r5 against the merged tree
1 files to read: `dev/demos/p2_field_demo.py`, `P2-FIELD.sh` (header, `run_backend`), `packages/tl-core/tests/test_channels_notify_world.py` (the lab: the model of this world), `test_channels_inbound_world.py`, `packages/tl-web/tests/conftest.py` (141 to 235), this ticket (6): yes. 2 every interface exists: yes (table below). 3 the check is the demo, `CLAUSES="1 2 3"`, plus a 45-line unit test: yes. 4 about 400 lines (world 200, clauses 200) in 2 files plus a 45-line test: at the limit; a builder at 450 lines stops and reports, and the split is T12 world with clause 1, T12b clauses 2 and 3. 5 no core-table row (a driver over merged commands, reads and fakes): yes. 6 no schema, dependency or interface change (the one new module is T12a's): yes. 7 yes. Note: the Sec-1 fence scans `dev/**`: the world must not import `tl_core.channels.inbound`; it texts through `tl_testkit.channels.inbox` (T12a).

## Goal
`dev/demos/p2_field_demo_a.py` exposes `CLAUSES = {"bind": f, "notice": f, "stop": f}` (T01's dispatcher imports it) and `dev/demos/p2_field_world.py` is the shared world: one process, the ledger in `TL_DB`, two fakes made in this process (the outbox is process-local, D30), the app on a `TestClient`, an injected clock. `CLAUSES="1 2 3" just demo P2-FIELD` prints `PASS clause 1`, `2`, `3` on sqlite (and on postgres when it is up).

## Brief references (pasted; README "Demo" clauses 1 to 3, D14, D30)
1. **Bind.** Each person proves an address on their own signed-in page: code to the fake, typed back; three wrong codes void it; an `agent:` or `sim` account is refused at bind; an admin cannot bind for another person; the events hold the binding id, its account and a keyed hash, never the number, chat id or code (Binding.Created names its account: Q8, owner decision pending); `Binding.OptedIn` records the consent text version.
2. **Notice.** A punch item raised with assignee `user:rgarcia` puts one line in the fake SMS outbox and one for `pnair` in the fake chat outbox: key, kind word, link, nothing else; a person bound on both kinds gets it on the preferred kind only; the same notice is in the web feed.
3. **STOP.** `STOP` by SMS, and `LEAVE`, `ARRET` or the "Stop notices" press in chat: exactly one confirmation naming `START`, then silence; `STOP crane zone B` is an opt-out and plans no command; a later punch notice reaches the feed only; `START` reverses it.
People: `rgarcia` (SMS), `pnair` (chat), `lchen` (both kinds), `mokafor` (chat; company admin of the seed), `hsato` (controller of the channel). The roster password is `dev.seed.demo_project.core.PASSWORD` (`p200-demo-pass`); `P2-FIELD.sh` exports the same text as `P2_FIELD_PASSWORD`; the world reads only `P2_FIELD_PASSWORD`; the unit test pins that the script's literal equals `PASSWORD` (T06 review F5). The default instant is Friday 2026-11-06 15:00 Toronto (20:00 UTC), the seed's "today", outside quiet hours.

## Merged interfaces the world uses (confirmed r5; copy, do not rename)
| Need | Name and signature |
|---|---|
| fakes | `tl_testkit.channels.fake_sms.FakeSms(clock=)`, `fake_chat.FakeChat(clock=)`; `.name` is `fake-sms` or `fake-chat`; `.outbox` entries have `.message.body`, `.message.to.value`, `.message.actions` (each `.id`, `.label`), `.receipt.provider_message_id`; `fail_next(reason, count)`, `rate_limit(retry_after_s, count)`, `block(Address)`; `reset()` |
| text in | `tl_testkit.channels.inbox` (T12a): `receive_env(open_uow, notice, *, stopwork=True)`, `deliver(env, adapter_name, request) -> Received`, `message_request(fake, sender, text, *, provider_message_id=None)`, `press_request(fake, sender, ref, action_id)` |
| answers | `Received` (StrEnum: `killed`, `duplicate`, `opted_out`, `started`, `helped`, `posted`, `refused`, `stale`, `handled`, ...), the `deliver` result |
| services seam | `tl_mod_channel.handlers.common.use_services(adapters=lambda: {...}, clock=, rng=)` (process-global, so the app's threads see it); enter once for the world's life with an `ExitStack` |
| notifier | `tl_core.channels.notify.send.NoticeEnv(adapters, clock, sleep, zone_of, tries=3)`; `tl_core.channels.notify.worker.NoticeWorker(open_uow, env, purge=)` with `.run_once(clock=None) -> NoticeStats` (`.read .raised .released .failed .purged`); purge: `tl_mod_channel.handlers.purge.purge_due(conn, now)` (whoever builds the worker passes it, S4 decision) |
| unit of work | `tl_adapters.db.open_uow(target, **kw)` with `target = tl_adapters.db.as_target(os.environ["TL_DB"])`; the factory handed to the worker is `lambda **kw: open_uow(target, **kw)` |
| app | `tl_api.app.create_app(backend, settings=ApiSettings.from_env(), tokens=TokenStore(path), source_limiter=SourceLimiter(10_000))` with `backend = tl_adapters.backend.open_backend(target)`; set `os.environ["TL_WEB"] = "on"` first; `tl_core.auth.sessions.sign_in(backend, username=, password=)[1]` is a bearer token for `POST /commands/<Name>` (body `{"scope": ..., fields}`) |
| web sign-in | `POST /web/sign-in` form `username`, `password`, header `Origin: http://127.0.0.1`, client base url `http://127.0.0.1`, cookie `tl_session` from the answer; the csrf token is the hidden input `name="csrf"` of the last page; every web POST sends `csrf` and the `Origin` header |
| the page | T07a: `GET /web/me/channels`; `POST /web/me/channels/{start,confirm,opt-out,opt-in,end,notices-only}`; `start` takes `adapter`, `address`; `confirm` takes `code`; the others take `binding_id`; a wrong code answers 422 with `tl_mod_channel.handlers.texts.MSG_BAD_CODE` |
| commands | `StartBinding(address_kind, address, adapter_instance)`, `ConfirmBinding(code)`, scope `company`; `RaisePunchItem(subject, assignee, area)`, scope `project:P200`, raised by `hsato` (the seed's quality inspector) |
| settings | `tl_core.settings.service.set_setting(uow, key=, layer="company", value=, actor="user:mokafor", source="demo", reason="demo", accept_risk=True)`; keys `threads.enabled`, `threads.enabled_types` (a list incl. `quality.PunchItem`) |
| link base | `api.public_base_url` is platform-only: write a scratch copy of `schema/settings/platform.yaml` with it set to `https://tl.demo.example` into `$P2_FIELD_WORKDIR` and set `TL_SETTINGS_PLATFORM_FILE` BEFORE the first settings read (`issue_code` in `p2_rt1_world.py` does this); without it the notice line has no link |

## Interfaces to create (the world; T13 and T14 import exactly these)
```python
# dev/demos/p2_field_world.py   (imports tl_testkit.channels.inbox; never tl_core.channels.inbound)
PROJECT = "P200"; SCOPE = "project:P200"; BASE = "https://tl.demo.example"
NUMBERS = {"rgarcia": "+14165550101", "lchen": "+14165550102"}; CHAT_IDS = {"pnair": "pn-2001", "lchen": "lc-2002", "mokafor": "mo-2003"}
class Clock:                     # tz-aware UTC; __call__() -> datetime; set(dt); advance(**timedelta_kwargs)
class World:
    clock: Clock; sms: FakeSms; chat: FakeChat; waits: list[float]     # waits: what the notifier slept (the sleep also advances the clock)
    def __init__(self) -> None   # reads TL_DB, P2_FIELD_PASSWORD, P2_FIELD_WORKDIR; scratch platform file; own FakeSms(clock=) and FakeChat(clock=), NOT provider(); use_services for the process; backend and app
    def close(self) -> None
    def rows(sql, **p) -> list[dict]; one(sql, **p) -> dict; scalar(sql, **p)      # read-only
    def api(person) -> Api       # .command(name, **f) -> (status, body); .ok(name, **f) -> body; .get(path, **q) -> (status, body)
    def web(person) -> Web       # .get(path) -> (status, text); .post(path, **fields) -> (status, text, headers); csrf and Origin handled; signs in on first use
    def module_command(actor: str, name: str, **fields) -> Any    # a channel module command in this process as `actor` (any actor text, for the refusals of clause 1): the CHANNEL_COMMANDS handler under use_services, as the notify lab's `Lab.command`; a refusal propagates
    def ensure_bound(person, adapter: str, address: str | None = None) -> str     # active binding id; starts and confirms through the JSON commands, reads the code from the fake's outbox, only if no active or notices_only binding of that person on that adapter exists; does NOT clear outboxes
    def quiet_outboxes() -> None # clears both outboxes (call after every binding of a clause is made)
    def raise_punch(assignee: str, by: str = "hsato", subject: str = "Guard missing") -> tuple[str, str]   # (record id, key)
    def enable_threads() -> None # threads.enabled and threads.enabled_types through set_setting
    def set_setting(key, value, layer="company") -> None
    def notify(record_id: str, recipient: str, klass: str = "blocking") -> Route   # tl_core.channels.service.send_notice(uow, env, NoticeRequest(...), recipient) in its own unit, as the lab's `notify` helper (test_channels_notify_world.py, bottom); template NOTICE_BLOCKING or NOTICE_SAFETY
    def safety(permit_ids: list[str], actor: str) -> FanoutResult   # tl_core.channels.notify.fanout.safety(uow, env, permit_ids, actor) in one unit (permit ids are record ids; `actor` is the sender, left out of the parties)
    def permits(self) -> list[tuple[str, str]]   # (record id, key) of the two crane zone B permits ordered by key: `cur_core_record` joined to `cur_permits_permit` on `id` where the permit's area is `crane zone B`
    def notice_env() -> NoticeEnv; def worker() -> NoticeWorker; def work() -> NoticeStats        # run_once with the world clock; purge=purge_due
    def inbound(adapter: str, sender: str, text: str, *, message_id: str | None = None) -> Received    # adapter is "fake-sms" or "fake-chat"; a fresh unique message id each call unless one is given
    def press(sender: str, ref: str, action_id: str) -> Received       # fake-chat only
    def lines(adapter: str, to: str | None = None, since: int = 0) -> list[str]      # bodies in order; `to` the address value
    def feed() -> list[str]      # summaries of the project feed posts of svc:channel-notifier, oldest first (read-only SQL on cur_feed_items, item_type 'post')
    def segments(text: str) -> int   # tl_core.channels.limits.segments(text, "sms"): the meter is core's, not the fake's (Q12)
def check(cond: bool, text: str) -> None   # prints "ok <text>" or raises AssertionError(text)
```
Inbound message ids: every `inbound` gets `f"{self.run}-{n:04d}"`, `self.run` being 8 hex characters made once per World. The replay row is keyed by adapter instance and provider message id and lives in the ledger, so a second clause process that reused the fake's default `in-000001` would be dropped as `duplicate`.

## Clause specification (each prints `ok ...` lines and returns a RESULT text; an unmet check raises `AssertionError`)
1. `bind`: for `rgarcia` (`fake-sms`) and `pnair` (`fake-chat`) through the page (`web(person)`): `start` sends one code to the fake and the code appears on no page; three wrong codes each answer 422 with `MSG_BAD_CODE`; the right code then is refused too (voided; T07a report); a new `start` sends a new code (the limit is 3 sends an hour; two are used) and the right code activates (303; the page lists the binding as active). `Binding.OptedIn` exists with a consent text version; the `payload` text of the binding streams' events holds neither number, chat id nor either code; `address_hash` is present and differs from `sha256` of the number. Refusals (4): an `agent` account and a `sim` account (create each with `tl_core.auth.accounts.create_account(..., kind="agent" | "sim", password=None, by="svc:demo")`; the actor text from `tl_core.auth.names.actor_for(kind, username)`) run `module_command(actor, "StartBinding", ...)` and are refused; `module_command("user:hsato", "StartBinding", ..., account="user:rgarcia")` raises a validation error (extra field forbidden); `hsato` posts `start` on the page with an extra form field `account=user:rgarcia` and gets a pending binding of his own only (no row for `rgarcia` is added). RESULT: `bound 2 people, 4 refusals, events clean`.
2. `notice`: `ensure_bound` `rgarcia` (sms), `pnair` (chat), `lchen` (sms and chat), `mokafor` (chat); `quiet_outboxes()`; `raise_punch("user:rgarcia")`, `raise_punch("user:pnair")`, `raise_punch("user:lchen")`; `work()`: the SMS outbox holds exactly one line to `rgarcia`, the chat outbox one to `pnair`, `lchen` gets one on chat and none by SMS (preferred order `chat_direct`, `sms`); each line equals `Throughline: punch item <key> needs you. https://tl.demo.example/web/p/P200/records/<key>` (template `notice.blocking`; no subject, no name); `feed()` has a line for each (`Blocking notice about punch item #<key> sent to user:<name> by <sms|chat>.`). RESULT: `3 notices, one per person, fixed lines, the same in the feed`.
3. `stop`: `ensure_bound` `rgarcia`, `pnair`, `lchen`; `quiet_outboxes()`. SMS: `inbound("fake-sms", NUMBERS["rgarcia"], "STOP")` answers `opted_out`: exactly one line to that number, naming `START`; `raise_punch("user:rgarcia")`, `work()`: no new SMS line and a feed line says it was not sent; `inbound(..., "START")` answers `started` with one confirmation; the next punch notice is sent. Chat for `pnair`: `LEAVE` (one confirmation), `START`, then `press("pn-2001", <provider ref of the last chat line>, "stop")` (action id `stop`; no notice carries this button in this slice, the press is accepted by its id), `START`: one confirmation each, silence between (a notice raised while stopped reaches the feed only). `ARRET` from `lchen`'s SMS number and `STOP crane zone B` from `rgarcia`: each is an opt-out with one confirmation, no `ch_session` row for that binding and no `Permit.Suspended` event. End with all three opted in again (`START` each). RESULT: `5 opt-outs, one confirmation each, START reverses`.

## Steps
1. Read the lab and the inbox world: this world is theirs, minus pytest. Write the world with the interfaces above.
2. Write the three clause functions and `CLAUSES`.
3. Write `tests/tools/test_demo_p2_field_world.py` (about 45 lines, no ledger): imports the world module with `TL_DB` unset; `Clock` set and advance; `check` ok and miss; module a's `CLAUSES` keys; the script's `P2_FIELD_PASSWORD=` literal equals `dev.seed.demo_project.core.PASSWORD`; the world file has no import of `tl_core.channels.inbound` and no use of `parse_inbound`.
4. Run the acceptance command; paste the `ok` lines of each clause into the report.

## Context (read these, nothing else)
`dev/demos/p2_field_demo.py`, `dev/demos/P2-FIELD.sh` (header, `run_backend`), `dev/demos/p2_rt1_world.py` (220 to 236), `packages/tl-core/tests/test_channels_notify_world.py` (1 to 170), `packages/tl-core/tests/test_channels_inbound_world.py` (1 to 120), `packages/tl-web/tests/conftest.py` (141 to 235), `packages/tl-testkit/src/tl_testkit/channels/inbox.py` (T12a), `docs/templates/haiku-report.md`.

## Allowed paths
`dev/demos/p2_field_world.py` (create), `dev/demos/p2_field_demo_a.py` (create), `tests/tools/test_demo_p2_field_world.py` (create), `docs/reports/P2-FIELD/T12.md`. Not allowed: `P2-FIELD.sh` (T01's; a needed change is Blocked), `p2_field_demo.py`, the fence test, any `packages/` file.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_field_world.py tests/tools/test_demo_p2_field_script.py packages/tl-core/tests/test_channels_inbound_fence.py | tee .gate/summary.txt
TL_DEMO_BACKENDS=sqlite CLAUSES="1 2 3" just demo P2-FIELD
```
Expected: `gate: PASS` (the fence runs to prove `dev/**` stays clean); `PASS clause 1`, `2` and `3`. Commits `P2-FIELD-T12: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T12.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? numbers and chat ids as above; D? `ensure_bound` is used by clauses 2 and 3 so each runs alone, default yes; D? the world reads the roster password through `P2_FIELD_PASSWORD` only.

## Escalation triggers
Stop and report *Blocked* if: a name above differs from the merged code; the app cannot be built in this process with the two fakes injected; the Sec-1 fence flags a file of this ticket; a clause needs `P2-FIELD.sh` to change; a check fails and the cause is the product, not the driver (report the clause, the check and the output: the supervisor routes it to the piece); two attempts at one failing check have not passed it.

## Blocked
(implementer writes here)

## Decision
D14, D19, D30 (STATE); r5: the fence scans `dev/**` (T12a); the roster password is read through `P2_FIELD_PASSWORD`; inbound message ids are unique per World.
