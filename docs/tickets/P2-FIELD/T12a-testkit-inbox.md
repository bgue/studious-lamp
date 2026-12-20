# P2-FIELD-T12a: the testkit door to `receive`: `tl_testkit.channels.inbox`

Status: ready (r5 2026-12-20; S4, S6b merged, every name below read from the merged tree)
Tier: haiku
Kind: ticket
Review: full (it wires the one trust boundary of the slice, README D2 and Sec-1, for a dev-only caller)
Labels: dev, tests
Depends on: S4 (`receive`, `ReceiveEnv`), S6b (`handle_halt`, `handle_confirm`, `handle_decline`) both merged.
Branch: `p2/field-t12a-testkit-inbox`
Worktree: `/home/user/wt/field-t12a`

## Why this ticket exists (r5)
The S4 fence (`packages/tl-core/tests/test_channels_inbound_fence.py`, Sec-1) scans `packages/*/src` and `dev/**` and allows only `tl_core/channels/` and `packages/tl-testkit/`. The demo world (T12) lives in `dev/demos/` and must text the fakes through `receive`, so it cannot import `tl_core.channels.inbound` (the import is an offence). The sanctioned caller is `tl_testkit`. This ticket gives the world one door there; the fence file is NOT edited (an edit that widens the Sec-1 allow-list is the owner's or the orchestrator's call, OPEN Q14).

## Haiku-ability check (`01-tiers.md` section 6), r5
1 files to read: `tl_core/channels/inbound/env.py`, `inbound/__init__.py`, `tl_core/channels/stopwork/__init__.py`, `tl_testkit/channels/fake_sms.py` (`request_for_message`), `fake_chat.py` (`request_for_press`), this ticket (6): yes. 2 every interface exists: yes. 3 a test file is listed and described below: yes. 4 about 70 lines of code, 90 of test, 2 files: yes. 5 no row of the core table (no new access path, no parser; a thin wrapper over the merged door): yes. 6 no schema, dependency or interface change in core (one new module in the dev-only testkit): yes. 7 a reviewer verifies from the diff and the gate: yes.

## Goal
`packages/tl-testkit/src/tl_testkit/channels/inbox.py` offers four functions so a demo driver can text the fakes and read the answer without importing `tl_core.channels.inbound` itself. It adds no behaviour: every function is a call to the merged code.

## Interfaces (all read from the merged tree; do not rename)
```python
# tl_core.channels.inbound (S4):  receive(env: ReceiveEnv, adapter_name: str, request: ChannelRequest) -> Received
#   ReceiveEnv(open_uow, notice, runner, opt_out, opt_in, halt=None, confirm=None, decline=None)   (frozen dataclass)
#   Received: StrEnum (the answer word, e.g. killed)
# tl_core.channels.stopwork (S6b): handle_halt, handle_confirm, handle_decline   (fit ReceiveEnv.halt, .confirm, .decline)
# tl_core.channels.notify.send: NoticeEnv(adapters, clock, sleep=time.sleep, zone_of=..., tries=3)
# tl_mod_channel.optout: apply_opt_out(uow, binding_id, reason, by) , apply_opt_in(uow, binding_id, by)
# tl_api.commands: TableCommandRunner()      (the runner S6b's confirm uses)
# tl_core.channels.types: Address(kind: "phone_e164" | "chat_user_id", value: str), ChannelRequest
# FakeSms.request_for_message(sender: Address, text, *, provider_message_id=None, ...) -> ChannelRequest
# FakeChat.request_for_message(...) same shape; FakeChat.request_for_press(sender: Address, ref: str, action_id: str) -> ChannelRequest
```
To write:
```python
def receive_env(open_uow: UowFactory, notice: NoticeEnv, *, stopwork: bool = True) -> ReceiveEnv
#   ReceiveEnv(open_uow=open_uow, notice=notice, runner=TableCommandRunner(), opt_out=apply_opt_out, opt_in=apply_opt_in,
#              halt/confirm/decline = the three stopwork handlers when stopwork else None)
def deliver(env: ReceiveEnv, adapter_name: str, request: ChannelRequest) -> Received      # receive(env, adapter_name, request)
def message_request(fake: FakeSms | FakeChat, sender: str, text: str, *, provider_message_id: str | None = None) -> ChannelRequest
#   the Address kind comes from the fake: FakeSms "phone_e164", FakeChat "chat_user_id"
def press_request(fake: FakeChat, sender: str, ref: str, action_id: str) -> ChannelRequest
```
Module docstring says: dev only, the one caller of `receive` outside core, and that the fence (`test_channels_inbound_fence.py`) allows `packages/tl-testkit/`. `UowFactory` is `tl_core.webhooks.base.UowFactory`.

## Steps
1. Read `packages/tl-core/tests/test_channels_inbound_world.py` (`Inbox.env`, `Inbox.request`, `Inbox.press`): the functions are those, minus the lab.
2. Write `inbox.py`. Import `receive` and `ReceiveEnv` from `tl_core.channels.inbound`; handlers from `tl_core.channels.stopwork`.
3. Write the test; run the acceptance.

## Context (read these, nothing else)
`packages/tl-core/src/tl_core/channels/inbound/env.py`, `packages/tl-core/src/tl_core/channels/inbound/__init__.py`, `packages/tl-core/src/tl_core/channels/stopwork/__init__.py`, `packages/tl-core/tests/test_channels_inbound_world.py` (1 to 140), `packages/tl-testkit/src/tl_testkit/channels/fake_chat.py` (`request_for_press`).

## Allowed paths
`packages/tl-testkit/src/tl_testkit/channels/inbox.py` (create), `tests/tools/test_testkit_inbox.py` (create), `docs/reports/P2-FIELD/T12a.md`. Not allowed: the fence test, any `tl_core` file, `pyproject.toml`.

## Tests to add (`tests/tools/test_testkit_inbox.py`, no ledger, no network)
`receive_env` with `stopwork=True` has the three handlers set and `runner` a `TableCommandRunner`; with `stopwork=False` the three are `None`; `opt_out` is `apply_opt_out` and `opt_in` is `apply_opt_in`. `message_request(FakeSms(), "+14165550101", "STOP")` is parsed by the same fake's `parse_inbound` to a message whose text is `STOP` and whose sender is that number; for `FakeChat` the sender kind is the chat user id; a given `provider_message_id` is repeated as given (a redelivery); `press_request` parses to an interaction with that action id and message ref. `deliver` passes its three arguments to `receive` unchanged and returns its answer (monkeypatch `tl_testkit.channels.inbox.receive`). A source scan: `inbox.py` imports nothing from `dev`, `tl_web`, `tl_api.routes`, `tl_cli` or `tl_mcp` (`tl_api.commands` only).

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_testkit_inbox.py packages/tl-core/tests/test_channels_inbound_fence.py packages/tl-core/tests/test_channels_contract.py tests/tools/test_no_sqlite_imports.py | tee .gate/summary.txt
```
Expected: `gate: PASS` (the fence and contract files are run to prove the new file is allowed: it sits under `packages/tl-testkit/`, and no `packages/*/src` file imports it). Commits `P2-FIELD-T12a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T12a.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? `receive_env` takes the `NoticeEnv` as built by the caller (the demo world builds it with its clock and sleep); default yes.

## Escalation triggers
Stop and report *Blocked* if: a name above differs from the merged code; the fence test fails on the new file; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D2, D25, D30 (STATE); Q14 (the fence stays as it is).
