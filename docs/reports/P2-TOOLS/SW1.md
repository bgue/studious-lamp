# P2-TOOLS-SW1: who may write which settings layer (owner D5)
Deviations: project layer is platform-admin-only (no project-admin notion; `may_administer_project` is the one widening point, pinned); tests, demos (`settings_admin.py`, P0-I8*.sh, S3.py) and the runbook now use admin accounts; no `ui.people_source` key on this base (tests use `ui.tui.keymap`).
Rule: `tl_core/settings/permission.py`: company and lock = platform admin; project = `may_administer_project`; user = the person; agents never. One 403 text for every key and project.
Gated: API set/reset/lock/revert/import, `ChangeSetting` and proposal accept, embedded client, CLI (no session on a dev file = owner). New `GET /settings/writable`; the screen shows other layers read-only.
Tests: `test_setting_layer_writers.py`, tui `test_settings_writers.py`, cli `test_cli_config_writers.py` (incl. unset/prod TL_ENV refusal), core cases in `test_change_setting.py`.
Mutation: sentinel killed; company open, project open, embedded ungated, lock ungated, agent allowed (+1 test), dev_tokens_allowed dropped (+1 test): all killed.
Demo run: `dev/demos/P0-I8-A.sh` (see the commit). `just check` and `gate-pg tests/settings`: orchestrator at merge.
Gate: see the TL92 summary; resume `just gate` per package path, incl. packages/tl-cli/tests.
