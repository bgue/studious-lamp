# P2-TOOLS-SW1 report: who may write which settings layer (owner D5)

Deviations: (1) project layer is platform-admin-only: the code has no project-admin notion, so
`may_administer_project` is the one function a later rule widens, pinned by a test (coordinator ruling,
option 4; no role or word added). (2) Existing settings tests that write company/project layers now run
as an admin account (new `make_admin`, `World.add_person`): a dev token alone is never admin. (3) No
`ui.people_source` key exists on this base; tests use `ui.tui.keymap`.
Rule: `tl_core/settings/permission.py`. Company layer and lock/unlock: platform admin (active person
account with `admin`); project: `may_administer_project`; user: the person themself; agents never (API
still answers `agent_must_propose` first). One 403 `forbidden`, text "you may not change settings at this
layer", same for every key and project, so a hidden project answers like a missing one.
Write paths gated: API set/reset/lock/revert/import, `ChangeSetting` command (also proposal accept: the
accepter is checked, the proposal stays pending), embedded client, CLI set/reset/lock/revert/import and
`tl awp roc` (no session on a dev file = the file's owner, as `admin_gate`). The propose dry run skips the
check (`check_writer=False`); MCP only proposes. New read `GET /settings/writable`, `writable_layers` on
ApiClient/embedded/ClientInterface; the screen shows other layers read-only from that answer.
Tests: `test_setting_layer_writers.py` (readers x layers, command route, writable), tui `test_settings_writers.py`,
cli `test_cli_config_writers.py`, core cases in `tests/settings/test_change_setting.py`.
Mutation: sentinel (user layer open) killed; 5/5 targeted killed (company open, project open, embedded
ungated, lock ungated; agent-allowed survived, +1 test: agent at its own user layer).
`just check`: denied to me by the permission classifier; ruff check/format and `uv run pyright` are clean.
Gate: see summary below. Resume: branch p2/tools-sw1-scopes, rerun `just gate` per package path.
