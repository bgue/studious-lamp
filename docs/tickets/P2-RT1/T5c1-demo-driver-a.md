# P2-RT1-T5c1 — `dev/demos/p2_rt1_demo.py`: the driver core and clauses 1 to 4

Status: ready (r6 2026-12-19; first half of T5c, cut by D40)
Tier: haiku
Kind: ticket
Review: full
Labels: dev, demo
Depends on: T5a, T5b, T0a to T4 merged (all are).
Branch: `p2/rt1-t5c1-demo-driver-a`
Worktree: `/home/user/wt/rt1-t5c1`
Next: T5c2 (clauses 5 to 8, `p2_rt1_demo_b.py`) is built on the `World` contract below; keep every name as written.

## Haiku-ability check (`01-tiers.md` section 6), r6
1 six files to read: yes (list below; the interfaces are pasted). 2 every interface is merged and pasted from the tree and the reports: yes. 3 the demo run of clauses 1 to 4 is the test: yes. 4 about 240 lines in one file (T5c as one file was 380 to 450: split at D40): yes. 5 no Sonnet-table row (it calls existing commands and reads): yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
`dev/demos/p2_rt1_demo.py <publish|create|offer|record|hold|confirm|credit|hidden>`: a `World`, the HTTP helpers, a dispatcher, and clauses 1 to 4 (`publish create offer record`). Modes 5 to 8 call `CLAUSES` of the sibling module `p2_rt1_demo_b.py` when it exists; when it does not, the driver prints `clauses 5 to 8 come with ticket P2-RT1-T5c2: p2_rt1_demo_b.py is not in the tree` to stderr and exits 2. Each mode prints `ok <what>` lines, then `RESULT <line>`; a miss prints `FAIL <what>` to stderr and exits 1 (the shell turns that into `DEMO FAILED`). Env (set by `dev/demos/P2-RT1.sh`): `TL_DB`, `TL_DEMO_URL`, `P2_RT1_PASSWORD`, `P2_RT1_WORKDIR`, `TL_OBJECT_ROOT`.

Model: `dev/demos/p2_mod3_demo.py`. Import, do not copy, as `p2_forms_web_demo.py` line 35 and its import line do: `sys.path.insert(0, str(Path(__file__).resolve().parent))` then `from p2_mod3_demo import Web, check, miss, ok  # noqa: E402`. (`Web`: cookie jar, `send`, `get` keeps the CSRF token of the last page, `post(path, fields)` sends `Origin` and `X-CSRF-Token`, no redirects followed; `check(cond, what)`, `miss(what)`, `ok(line)`.) The driver never imports `dev.seed`; it copies the constants it needs.

## The `World` contract (T5c2 imports it; do not rename)
```python
PROJECT = "P200"; SCOPE = "project:P200"; PACKAGE = "co.acme.routes@1.0.0"
ROUTE_ID = "concrete-pour"; WORK_ITEM = "Driver pour slab"      # the scope item clause 2 makes
class World:                       # TL_DB (open_backend(as_target(...)), as p2_mod3_demo.World), TL_DEMO_URL, P2_RT1_PASSWORD
    url: str; password: str
    def one(self, sql, **p): ...   # first row or miss;  rows(sql, **p) -> list;  scalar(sql, **p)
    def events(self) -> int        # SELECT COUNT(*) FROM events
    def api(self, who: str) -> "Api"     # JSON client, signed in as that demo person (cached per person)
    def web(self, who: str) -> Web       # browser, signed in, CSRF token read from the my-work page
    def work(self) -> "Work"       # Work(key, id, item_id, iwp_id): the traveler on WORK_ITEM; miss "run clause 2 (create) first"
    def close(self) -> None
class Api:
    def raw(self, method, path, body: bytes | None = None, ctype: str | None = None, **query) -> tuple[int, Any]
                                                               # any method, query string from **query, JSON body back (None when empty)
    def get(self, path, **query) -> tuple[int, Any]            # JSON body (None when empty)
    def command(self, name, **fields) -> tuple[int, Any]       # POST /commands/<name>, body {"scope": SCOPE, **fields}
    def ok(self, name, **fields) -> Any                        # command, status 200 else miss(f"{name}: {message}")
def refused(body: bytes | str, text: str) -> bool             # the status line "! <text>" is in the body
def ensure_iwp(world: World, item_id: str) -> str             # the IWP holding the item; makes one (below) when none
def assignment_key(world: World, traveler_id: str, step_key: str) -> str | None
def run_clause(name: str, table: dict[str, Callable[[World], str]]) -> None   # prints RESULT <line>; closes the World
CLAUSES: dict[str, Callable[[World], str]]                    # publish, create, offer, record; each returns its RESULT line
```
Main: `mode = sys.argv[1]`; unknown mode: usage line, exit 2; modes 5 to 8: `importlib.util.find_spec("p2_rt1_demo_b")` (None: message above, exit 2), else `run_clause(mode, module.CLAUSES)`. T5c2 does `from p2_rt1_demo import ...` (the file is the entry script, so Python loads it a second time as a module: keep everything under `if __name__ == "__main__":`).

## Interfaces (pasted from the tree and the reports)
JSON API (as `tl_api.client.auth.sign_in`): `POST /auth/sign-in` body `{"username", "password"}` answers `{"token", ...}`; then `Authorization: Bearer <token>`. Commands: `POST /commands/<Name>`, body = the command model without `actor`, with `scope`; answers `CommandResult {stream_id, key, version, events}`; a refusal is `{"error": <code>, "message": <text>}` (422 for a rule, 409 state, 403 word). The demo people all have password `P2_RT1_PASSWORD`; each is `user:<name>`. Reads (token of the reader): `GET /projects/P200/travelers` (`{rows, total}`; query `state`, `subject_key`, `limit`), `GET /projects/P200/travelers/<key>` (`{row: {id, key, subject_id, subject_key, route_package, route_id, route_version, state, steps_total, steps_confirmed}, steps: [{step_key, name, attempt, state, quantity, quantity_planned, unit, done_at, recorders, assignment_key, inspection_key, held_reason}], route_package, route_hash, version}`; step states `not_ready ready done confirmed held failed waived void`), `GET /projects/P200/assignments`, `GET /projects/P200/my-work?today=<YYYY-MM-DD>` (default: the server date), `GET /records/<id>/history`.
Commands used here (fields): `DraftSchemaPackage{content}`, `AnalyseSchemaPackage{package_id}`, `SubmitSchemaPackage{package_id}` (scope `company`; draft and analyse answer 200, the submit of a bad route answers 422 `invalid_schema_package`); `CreateScopeItem{commodity, description, qty, uom, est_hours}` (as `dev/seed/demo_project/route.py` `_create_items`: `"concrete"`, `qty "12"`, `uom "m3"`, `est_hours "8.0"`; answers the item id in `stream_id`); `CreateTraveler{subject_id, route_package, route_id, route_version}`; `CreateIwp{discipline: "PIP", title, planned_start: <date>, foreman: "user:lhartmann"}` then `AddIwpScope{iwp, items: [item id]}` (as `packages/tl-modules/route/tests/test_credit_source.py` `_package`); by `lhartmann` (awp and quality superuser, account role `user`, so the record, offer and accept words are his).
Fixed refusal texts (S1 `test_route_publish.py`; the text is in `message`): cycle (set `steps[formwork].after = ["cure"]`): `R003 routes.concrete-pour.v1.steps` and `the order of the steps of concrete-pour version 1 has a cycle`; unknown after (set `after = ["nope"]`): `step formwork comes after unknown nope`; unbuilt `labour` (`steps[1]["labour"] = {"crew": 4}`): `step rebar names labour, which is not published yet`; unbuilt `sign` (`steps[1]["sign"] = {"role": "controller"}`): `step rebar names sign, which is not published yet`; bad `when` (`steps[-1]["when"] = {"q": "psets.Site.Cold Weather", "is": True}`): `when must name a subject field or a psets.<pset>.<prop> value`. Make each variant from `schema/fixtures/packages/co.acme.routes@1.0.0.yaml` with `yaml.safe_load`, edit, set `version` to `1.0.1`, `1.0.2` ... (one new version per variant; the shipped one is already Published), `yaml.safe_dump(..., sort_keys=False)`. `ipetrov` (document controller) drafts, analyses and submits. Check the event count (`World.events()`) is the same before and after each refused submit.
Ledger (SQL is the same on both backends): `cur_core_record(id, key, type, scope, title, status, voided)`; `cur_route_traveler(id, subject_id, route_package, route_id, route_version, route_hash, inputs_json, steps_json, gate_inspections_json)` (`steps_json` list of `{key, included, reason, quantity_planned}`; `gate_inspections_json` maps step key to inspection id); `cur_assign_assignment(id, assignee_id)` joined `cur_core_record` on id (status `Accepted`) and `cur_assign_assignment_line(assignment_id, kind, traveler_id, step_key)`.
Web (path prefix `/web/p/P200`; form posts are urlencoded with a `csrf` field as well as the header): `GET /travelers/<key>/offer` page; `POST /travelers/<key>/offer` fields `assignee` (`user:pnair`), `window_start`, `window_end` (dates; use the server date and the day after, because `my-work` reads the server date), repeated `step`, answers 200 with header `hx-redirect: /web/p/P200/assignments/<assignment key>`; `POST /assignments/<key>/accept` (pnair), `.../done`; `GET /my-work` lists the signed-in person's lines; `POST /travelers/<key>/steps/<step_key>/record` fields `quantity` (only a step with a unit shows it), `assignment` (the assignment key), answers 200, body has `Step recorded`, header `hx-refresh: true`; a refusal body holds `! <text>`. Sign-in: `POST /web/sign-in` urlencoded `username`, `password`, header `Origin: <base>`, answers 303; then `GET /web/p/P200/my-work` for the CSRF meta.
QR (as `p2_forms_web_demo.py` lines 90 to 133): the issue needs the platform setting `api.public_base_url`: write a scratch copy of `schema/settings/platform.yaml` into `P2_RT1_WORKDIR` with that default set to `https://tl.demo.example` (`base_address_file(scratch)` of that file is the pattern; the `awk` block of `P2-MOD3.sh` lines 111 to 114 is the same edit), `os.environ["TL_SETTINGS_PLATFORM_FILE"] = str(scratch)` in the driver process, then `service.issue(uow, IssueScanCode(actor="user:lhartmann", source="demo", scope=SCOPE, target_id=<traveler id>))` inside `with cf.use_viewer(cf.viewer_for_actor(conn, "user:lhartmann"))` on `World.backend(False)`; `issued.code` is the plain code (print nothing of it). Card: `GET /web/q/<code>` as pnair: banner, the traveler key, an `Open record` link with `href="/web/p/P200/travelers/<key>"`.

## The four clauses
1 `publish`: the seeded package is Published (`SELECT status FROM cur_core_record WHERE key = :k` with `k = PACKAGE` gives `Published`; the registry test world reads the same record as `row.key == "co.acme.routes@1.0.0"`, `row.state == "Published"`; if the column differs, Blocked); the five variants above are each refused with the fixed text and write no event at submit. RESULT `package published; 5 bad routes refused, ledger unchanged`.
2 `create`: at least two seeded travelers (type `route.Traveler`, ordered by key); the second has no assignment line. As `lhartmann`: `CreateScopeItem` (`WORK_ITEM`) unless it exists, `ensure_iwp`, then `CreateTraveler` (once). For the third and the second seeded traveler: `cur_route_traveler` holds `route_package == PACKAGE`, `route_id`, `route_version 1`, a non-empty `route_hash`, 7 steps of which 6 included and `cold-weather-protection` excluded with a non-empty `reason`, and `gate_inspections_json` names `client-hold`; that inspection record exists (state `Planned`) and the JSON detail `steps[client-hold].inspection_key` is its key. RESULT `3 travelers; configuration and hold inspection recorded`.
3 `offer`: `lhartmann` (web) offers `formwork`, `rebar`, `embeds` of the working traveler to `user:pnair` (window today and tomorrow, server date); the redirect header names the assignment; `pnair` accepts (web); the assignment is `Accepted`; `GET /web/p/P200/my-work` as pnair names the three step names (`Formwork`, `Reinforcement`, `Embeds`) and the traveler key. RESULT `offered 3 steps; accepted; listed in my work`.
4 `record`: as `pnair`: formwork by the web form under the assignment; `embeds` the same way (a Done assignment needs every line recorded: `handle_mark_assignment_done`); rebar from the QR card (issue the code as above, `GET /web/q/<code>` shows the key and the `Open record` href, then the same record POST). JSON detail: formwork, rebar, embeds are `done`; `pour` is `not_ready` and `client-hold` is not `confirmed`. RESULT `3 steps recorded (web form and QR card); the pour is not ready`.
Each clause may be run twice in a row: look before you make (traveler, item, IWP, assignment), record a step only when its state is still `ready`.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`dev/demos/p2_mod3_demo.py` (abridged: `Web`, `check`, `miss`, `ok`, `World` init and `one`), `dev/demos/p2_forms_web_demo.py` (lines 30 to 36, 90 to 135), `dev/demos/P2-RT1.sh` (the header and `driver`), `dev/seed/demo_project/route.py` (constants, `_create_items`), `schema/fixtures/packages/co.acme.routes@1.0.0.yaml`, `docs/reports/P2-RT1/T2b.md` (abridged).

## Allowed paths
`dev/demos/p2_rt1_world.py` (create: `World`, `Api`, `Work`, `refused`, `ensure_iwp`, `assignment_key` and the HTTP helpers), `dev/demos/p2_rt1_demo.py` (create: dispatcher, `run_clause`, `CLAUSES`, clauses 1 to 4; imports from `p2_rt1_world`), `docs/reports/P2-RT1/T5c1.md`.

## Acceptance
```
just check
just gate tests/tools/test_demo_p2_rt1_script.py
CLAUSES="1 2 3 4" TL_DEMO_BACKENDS=sqlite just demo P2-RT1
uv run python dev/demos/p2_rt1_demo.py hold; echo "exit $?"
```
Expected: `PASS clause 1` to `PASS clause 4` and the line `P2-RT1 demo: all clauses passed on sqlite (1 2 3 4; ...)`; the last command prints the T5c2 message and `exit 2` (it is true only until T5c2 merges; say so in the report). `just check` clean. The Postgres run is the orchestrator's at DONE. Commits `P2-RT1-T5c1: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T5c1.md` (deviations first, at most 60 lines; at most 5 decisive output lines per command).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; the first command of a clause answers a status that the pasted text does not allow (give the status and message; do not work around it: a Draft of a version bump refused, the offer refusing today's window, `service.issue` refusing a missing base address, the card route answering 404 for a fresh code); a clause needs a route, word or field not named here; the file passes 260 lines; a file outside Allowed paths must change (the demo script included); two attempts at the same failing clause have not passed it.

## Blocked
(implementer writes here)

## Decision
D35, D40 (STATE.md).

## Decision (D43, orchestrator, 2026-12-19, on the implementer's block)
The first attempt wrote 484 lines in one file, never run. Option (b) with (c) accepted: the shared contract (`World`, `Api`, `Work`, `refused`, `ensure_iwp`, `assignment_key`, HTTP helpers) moves to `dev/demos/p2_rt1_world.py` (about 250 lines) and `dev/demos/p2_rt1_demo.py` keeps the dispatcher, `run_clause`, `CLAUSES` and clauses 1 to 4 (about 230 lines); each file stops at 300 lines. T5c2 imports from `p2_rt1_world`. `done` falls in clause 4 after the rebar line, as the implementer read it. This item is now a piece (`kind: piece`, builder) because the clauses must be run against a live demo server and debugged; the existing commit on the branch is the starting point. The time and the status pins stay as written above.
