# P2-MOD2 S3 — the fragment resolver, the open packet and the signed-token module

Status: ready (dispatched r2; edited for plan check F11, F15, F20, Q7)
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: none (the viewer-open route and the byte route are S4's)
Branch: `p2/mod2-s3-resolver-packet`
Approver: the repository owner, gate 7 of ADR-0033 ("the bearer route `/viewer-bytes/` and its signing key"): the token module is half of that gate; one APPROVALS line before this piece MERGES (the same line may cover S4). The human PR approval, because the resolver is a confidentiality path (04-gates §2), is the owner too, by the same `95` line (F20). The orchestrator raises `95`.

## Goal
Three functions and no route. (1) `resolve_fragment` takes a fragment string as one reader and answers either what it names, or the one refusal: unparseable, unknown, hidden, retired, not in this project, a stored drawing (D3) and a pane-less case all look the same. (2) `build_open_packet` turns what was resolved into the open packet of the bridge (canonical fragment, label of at most 120 characters, 1 to 20 sources, capabilities, `ttl_seconds`) that validates against the kit schema. (3) `bytes_token` issues and verifies the HMAC token of ADR-0033 decision 4. Hidden and missing answer identically, byte for byte.

## Brief references (pasted, abridged)
ADR-0033 decision 2 (VIEW): "The server parses [the fragment], resolves the document, revision and scope under the reader's class filter, and answers an **open packet**: the canonical fragment, a plain label (at most 120 characters), for a model up to 20 source URLs (signed or external), the capability list and `ttl_seconds`. A stored drawing does not use the frame: the server answers the PDF page `/web/p/{project}/files/{file_id}/view?page=&box=`." Decision 1: refusals use one text, `REFUSAL_TEXT = "That location is not available."` (`tl_core/locators/fragment.py`); a fragment holds at most 200 element ids; element ids are opaque, format-checked, never mapped to records.
Decision 4 (stored mode): "The file is a file of a document revision in our store; the record holds no URL. The viewer fetches it only from `GET /viewer-bytes/{token}`, outside `/web`, so the session cookie is never sent. A token is issued only inside an open packet, after the class filter; it is an HMAC-SHA-256 over `{file id, project, account, expiry, random id}` under a key derived from the web secret with its own label. Scope: one file per token, GET and HEAD, byte ranges allowed. TTL: `viewer.bytes_ttl_seconds`, default 300, bounds 60 to 900. At redemption the server checks signature and expiry and runs the class filter again as the issuing account. Every failure is one 404 with one body. Limits: 20 sources per packet. Logged: at issue the actor, project, model record, file id, expiry and token id (a hash); never the token." External mode: "The record holds one `https` locator and no bytes. Our server never fetches, proxies, caches, signs or checks it; the open packet hands the locator to the viewer. A packet may mix both modes; each source says `signed` or `external`."
Bridge (`docs/reference/viewer-contract/bridge.md`, "What a packet is"): the open packet holds the canonical fragment; a plain label of at most 120 characters; 1 to 20 sources, each `{url, mode: signed|external}`; `capabilities` (closed list: `navigate`, or empty); `ttl_seconds` (60 to 900), required when a source is signed. "The viewer never builds one; the page never edits one."

## Design fixed by the supervisor (change only by *Blocked*)
- **Where.** `resolve.py` and `packet.py` in `packages/tl-modules/models/src/tl_mod_models/` (the resolver reads Models rows through `views.py`, which already filters: a hidden row is `None`); `bytes_token.py` in `packages/tl-core/src/tl_core/viewer/` (generic: files and accounts, no Models import).
- **`resolve_fragment(conn, project, text, *, viewer) -> Resolved | None`** (the first argument may become a `UnitOfWork`, because `list_files` takes one; report the built signature). `None` is the one refusal for every case; the caller shows `REFUSAL_TEXT`. Steps: `parse_fragment` (any `FragmentError` is `None`); a drawing fragment is `None` for a stored document (D3: stored drawings open through the PDF link of S5) and resolves for an external one; read the model through `get_model` (hidden is `None`), the revision (a pinned one must exist and belong to this model; a floating one takes the current revision), the scope when named (`get_scope`; it must belong to the model); the project of the model's document or record must equal `project`; a retired model or scope is `None`. `Resolved` is a frozen dataclass: `kind`, `model` (the row), `revision_id`, `scope` or None, `fragment` (canonical, `print_fragment`), `label` (built from the model and scope titles: plain text, control characters stripped, cut at 120), `stored_files` (file ids and sizes of the revision's files, empty for external), `locators` (the external addresses to hand over). Element ids pass through as the canonical text only; nothing maps them to records.
- **`build_open_packet(resolved, *, sign, capabilities, ttl_seconds) -> dict`.** `sign` is a callable `(file_id: str) -> str` that returns a full URL; S4 passes the one that issues a token and builds `https://<public base>/viewer-bytes/<token>`. The packet is the JSON object of the bridge: `fragment`, `label`, `sources` (signed first, in file order, then external), `capabilities` (a sorted list from the closed set), `ttl_seconds` (present when a source is signed; 60 to 900 checked here). More than 20 sources, none at all, or an empty file list for a stored model raises `PacketError` (the caller maps it to the refusal). No record id, no account, no title beyond the label, no count appears in the packet.
- **`bytes_token`.** `derive_key(web_secret: bytes) -> bytes` = HMAC-SHA-256(web_secret, b"tl-viewer-bytes-v1") (its own label; the secret is a parameter and this module never reads the environment: S4 supplies it). `issue_token(key, *, file_id, project, account, issued_at, ttl_seconds, random_id=None) -> str` returns `v1.<base64url payload>.<base64url mac>` (no padding; payload canonical JSON; a 16-byte random id). `verify_token(key, token, *, now) -> Claims | None` returns the claims or `None` for every failure (bad shape, bad mac by `hmac.compare_digest`, expired, wrong version, oversize, bad base64): no exception text, no distinction, the same cost class. `token_id(token) -> str` is the first 16 hex characters of its SHA-256 (the only thing logged). `Claims` is frozen: `file_id`, `project`, `account`, `expires_at`, `random_id`. TTL bounds 60 to 900 are checked at issue (`ValueError`); the default 300 lives in the setting S4 adds.
- **Files (F11).** The stored files of a revision come from `tl_core.files.queries.list_files(uow, scope, record_id, *, slot=None, current_only=False)`: it returns `[]` for a record the viewer cannot read (hidden is missing) and takes a `UnitOfWork`, so the resolver is given one (or builds the read one the way the other read functions of the module obtain theirs; say which in the report). Call it with the project as `scope`, the revision's record id and `current_only=True`; file ids and sizes only. Never a raw `cur_files` read. If the revision's files cannot be tied to the record the fragment pins through this function, STOP (*Blocked*): adding another read is a different piece.
- **The refusal text for the web (F15).** `resolve.py` re-exports `REFUSAL_TEXT` in the import-as form (`from tl_core.locators.fragment import REFUSAL_TEXT as REFUSAL_TEXT`) so `tl_web` imports it from `tl_mod_models.resolve` and the allowlist of `packages/tl-web/tests/test_web_imports.py` gets no new entry. `bytes_token.py` lives under `tl_core.viewer`, which that allowlist already has.

## What to build
`resolve.py`, `packet.py`, `bytes_token.py`, tests, the report. No route, no setting, no `tl_web` or `tl_api` file, no `schema/**`.

## Context (read these, nothing else)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` lines 36 to 71 (decision 1) and 114 to 148 (decision 4)
- `docs/reference/viewer-contract/bridge-messages.schema.json` (the `open` shape) and `docs/reference/viewer-contract/samples/signed.json`, `external.json`
- `packages/tl-core/src/tl_core/locators/fragment.py` (`parse_fragment`, `print_fragment`, `ModelFragment`, `DrawingFragment`, `REFUSAL_TEXT`)
- `packages/tl-modules/models/src/tl_mod_models/views.py`, `rules.py`, `notice.py`, `names.py`
- `packages/tl-modules/models/tests/conftest.py` (the Models world fixtures; the shared one is `tl_testkit.models.world`)
- `packages/tl-core/src/tl_core/files/queries.py` (`list_files`, `FileInfo`); how the documents module ties a revision to a record id (find it; name it in the report)

## Allowed paths
- `packages/tl-modules/models/src/tl_mod_models/{resolve.py,packet.py}` (create)
- `packages/tl-core/src/tl_core/viewer/bytes_token.py` (create)
- `packages/tl-modules/models/tests/test_resolve.py`, `test_packet.py`, `packages/tl-core/tests/viewer/test_bytes_token.py` (create)
- `docs/reports/P2-MOD2/S3.md` (create)
Not allowed: `views.py`, `service.py`, `module.py`, `confidentiality.py`, `pane.py`, `origin.py`, any route or client, `schema/**`, `pyproject.toml`, `uv.lock`, `tl_web`, `tl_api`.

## Tests to add
- Resolve, as five readers (user, controller, agent, admin, system) over a world with a stored model on a public document, one on a restricted document, an external model, a scope, a retired model: the restricted model resolves for the readers who may read it and is `None` for the others.
- Twin tests: a hidden model, a never-existing model id, a malformed fragment, a model of another project, a retired model, a scope of another model, a stored drawing and a pinned revision that does not exist all return `None`, and the function leaves nothing else to tell them apart (equal return values; no exception type or message differs; compare `repr`).
- The fragment text is never echoed: no refusal path puts input text in an exception.
- Packet: validates against the kit schema (`jsonschema` is importable in tl-core tests; the models module tests may need the file read by path: the test finds `docs/reference/viewer-contract/` from the repository root); 1 source, 20 sources pass, 21 raises `PacketError`; a stored model with no files raises; mixed signed and external; `ttl_seconds` required when signed and absent when none is; capabilities sorted and from the closed set; label at most 120 with control characters stripped; the packet holds no key other than the schema's.
- Token: round trip; expiry exactly at the boundary (valid at `expires_at - 1`, invalid at `expires_at`); a changed file id, project, account, expiry or random id fails; a token made with another key fails; truncated, oversize, wrong version, bad base64 and empty all give `None`; TTL 59 and 901 raise at issue; two tokens for one file differ; `token_id` is stable and is not a prefix of the token; the tests never print a token (assert no log record from the module names one: use `caplog`).
- Constant-time: `verify_token` uses `hmac.compare_digest` (assert by inspection of the call in a test that patches it and sees it called).
- Import pin: `bytes_token.py` imports no `os`, no environment and no `tl_models`/`tl_mod_*`.

## Mutation cap
Sentinel (make `resolve_fragment` skip the model's class filter: the restricted-model test fails) plus at most 5 targeted mutants, 3 lines: (1) `verify_token` ignores expiry; (2) `verify_token` ignores the file id binding (the claim is not part of the MAC); (3) the packet allows 21 sources; (4) a hidden model returns a distinct value from a missing one (for example `None` against a sentinel); (5) a retired model resolves.

## Gate
`just check`, then once each: `just gate packages/tl-modules/models packages/tl-core/tests/viewer` and `just gate-pg packages/tl-modules/models/tests/test_resolve.py`. Run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD2/S3.md`; first line deviations or none. Name the signatures as built (S4 and S5 read them: `resolve_fragment`, `Resolved`, `build_open_packet`, `derive_key`, `issue_token`, `verify_token`, `token_id`, `Claims`, `PacketError`), how you obtained a `UnitOfWork` for `list_files` and which record id you passed, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: `list_files` cannot list a revision's files through the viewer filter; the resolver needs a `confidentiality.py` or `views.py` change; the kit schema and the ADR disagree on a packet field (the ADR is right; say which); a stored model's file ids cannot be tied to the document revision the fragment pins; two failed gates.

## Blocked
(builder writes here)

## Decision
r2 supervisor: D3 (a stored drawing is refused by `viewer/open`) stands, reversible, tested by the twin test. The key is a parameter here; S4 takes it from `app.state`, where the web mount puts `derive_key(load_secret())` once (Q7, README seam "The signing key"); this module never reads the environment.
