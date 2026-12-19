# P2-FIELD-T11: `tl channel bindings` and `tl channel status`: the read group of the channel module

Status: ready (r4 2026-12-19; S2a, S2b merged; independent of S3, whose tables exist since S2a)
Tier: haiku
Kind: ticket
Review: full (a CLI over `channel.view`, the confidentiality walk row `::report` is its control)
Labels: cli, module channel
Depends on: S2b merged (`views.own_bindings`, `views.all_bindings`). S5 adds `tl channel relay` to the group this ticket creates, so T11 merges before S5 is dispatched.
Branch: `p2/field-t11-tl-channel-reads`
Worktree: `/home/user/wt/field-t11`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files to read: `tl_mod_route/cli.py` (the model), `tl_mod_channel/{views,module,names}.py`, `handlers/common.py` (`is_admin`, `setting`), `tl_core/channels/limits.py` (`cap_state`), `channel_support.py`, this ticket (7, but `names.py` and `limits.py` are excerpted below): yes. 2 every interface is in the tree: yes. 3 tests listed: yes. 4 about 170 lines of code and 170 of test, 3 files: yes. 5 no builder-table row: reads only, behind the existing word; no command, no word: yes. 6 no schema, dependency or interface change (the one line in `module.py` is the hook the spec allows): yes. 7 yes.

## Goal
The group `tl channel` exists (hook `cli_groups` of module `channel`) with two reads: `tl channel bindings` (the caller's own bindings; `--all` for an admin) and `tl channel status` (an admin's counts for the company: bindings by state, notices of the month by class and state, units of the month against the volume cap and the spend against the spend cap). Neither prints an address, a code, a hash, a binding's account name for another person under `bindings` without `--all`, or a record key or id.

## Brief references (pasted; README D15 and the confidentiality table row "Binding reads, `tl report channel`")
`channel.view` is the read word, level controller; the read views answer only an admin or the binding's own account. The address is never in a read: kind and a masked tail only. Counts never name a record: `ch_notice` holds record ids and keys (D4), and the status never selects them. The README named a `tl report channel`; the report hook has no actor to check `channel.view` against, so the counts are this ticket's `status` instead (r4 decision D27); the walk row keeps the name `::report`.

## Interfaces (in the tree)
```python
# tl_mod_channel.views
def own_bindings(conn, account: str) -> list[BindingView]
def all_bindings(conn, actor: str) -> list[BindingView]        # raises ForbiddenError unless admin
# BindingView fields: id, key?, account, adapter, address_kind, tail, state, consent, relay_opt_in (read views.py lines 25 to 62)
# tl_mod_channel.handlers.common
def is_admin(conn, holder, scope=COMPANY) -> bool ; def setting(conn, key) -> Any ; holder_for_actor (tl_core.auth.module_roles)
# tl_core.channels.limits: cap_state(...) , allows(...) (read the signatures; T08)
# tables (names.py): ch_notice(notice_id, binding_id, record_id, record_key, template_id, class, kind, state, units, created_at), ch_meter(project, month, kind, units, usd_micro)
# settings: channel.volume.monthly_cap_units (2000), channel.spend.monthly_cap_usd (100), alert_percent (80)
```
The group follows `tl_mod_route/cli.py`: `channel_app = typer.Typer(no_args_is_help=True)`; the hook line in `module.py` is `cli_groups=("tl_mod_channel.cli:channel_app",)` (the ref is the module's own package, so it loads).

## Output (fixed; every line at most 120 characters)
`tl channel bindings [--all] [--actor A]`: `bindings: <n>` then one line per binding `<adapter>  <kind word>  …<tail>  <state>  <consent>  relay <on|off>` (own) or `<account>  ` first (with `--all`); `-` for an empty tail; nothing else. `--all` by a non-admin is `error: forbidden: ...` (the view's refusal text), exit 1.
`tl channel status [--actor A]` (admin only, same refusal): `bindings: active <n>  notices_only <n>  pending <n>  ended <n>`; `notices this month: <n>`, then one line per class and state present `  <class> <state> <n>`; `units this month: <u> of <cap>` per kind plus `spend this month: <usd> of <cap>`; with the month taken from the injected clock of the service (`services().clock()`), so a test can fix it. Money prints as dollars with two decimals from `usd_micro`.

## Context (read these, nothing else)
`packages/tl-modules/route/src/tl_mod_route/cli.py` (1 to 60 and one command), `packages/tl-modules/channel/src/tl_mod_channel/{views.py,module.py,names.py}` (module.py: the `ModuleSpec(...)` call only), `handlers/common.py` (lines 40 to 150), `packages/tl-modules/channel/tests/channel_support.py` (the harness the channel tests use), `packages/tl-modules/route/tests/` (grep a CLI test for `CliRunner` use), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-modules/channel/src/tl_mod_channel/cli.py` (create), `packages/tl-modules/channel/src/tl_mod_channel/report.py` (create; the SQL counts as plain functions of a connection), `packages/tl-modules/channel/src/tl_mod_channel/module.py` (the one `cli_groups` line), `packages/tl-modules/channel/tests/test_cli_reads.py` (create), `docs/reports/P2-FIELD/T11.md`, `packages/tl-modules/channel/tests/test_module_spec.py` and `packages/tl-modules/channel/tests/test_views.py` (added by the coordinator's ruling 13: only their two no-CLI-group asserts change, to expect `cli_groups=("tl_mod_channel.cli:channel_app",)`). If a pin test counts the module's hooks or groups (`tests/services/test_module_hooks*.py`), update the one row and list it in the report. Not allowed: any command, view or word file, `tl_cli`.

## Tests to add (`test_cli_reads.py`, the channel harness, fakes and clock injected, CliRunner on a throw-away SQLite ledger)
Own `bindings`: two bindings of `rgarcia`, one of `lchen`: `rgarcia` sees two lines and no `lchen` line; an ended one shows `ended`; an empty list prints `bindings: 0`. `--all` as admin lists all with the account first; as a worker it is refused (exit 1, text fixed). `status` as admin on a ledger with `ch_notice` and `ch_meter` rows inserted by the test: the counts, the units against the cap (cap changed through the settings in one case), the spend line, the month of the injected clock; a worker is refused. Scan: no output line holds an address, a code, a hash (`address_hash`), a binding id, a record id or a record key (a ULID regex and a `PI-` key regex over every case), and `status` never reads `record_id` or `record_key` (the SQL text is checked to name neither column). A binding with a purged address prints `-` for the tail. Hook: `module_specs()` for `channel` lists the group and `tl channel --help` shows both verbs.

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-modules/channel/tests tests/services/test_module_hooks.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T11: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T11.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? `status` is admin only, default yes; D? the month key `YYYY-MM` as `ch_meter` stores it (read `meter.py` of S3 if the branch is visible; otherwise the format of the S2a table doc `ops.yaml`).

## Escalation triggers
Stop and report *Blocked* if: the hook ref is refused by `tl_core.modules`; `ch_meter.month` has no documented format; a count needs a column a table does not have; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D15 (plan); D27 (r4: `tl channel status` stands for `tl report channel`).
