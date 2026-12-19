# tl-testkit

Dev-only shared test helpers (P2-UX2-TH1, L-P2-I3-1). Never a runtime dependency: it is in the root `dev`
dependency group and in no package's `dependencies`, and `dev/release` does not ship it.

- A helper module that a test file in another directory imports lives here (`tl_testkit.<group>.<module>`), not
  beside the test that first needed it. Tests import it normally; no test or conftest adds another directory
  to `sys.path` (`dev/tests/test_no_cross_dir_sys_path.py` fails on that).
- Groups: `tui` (fake client, Textual pilot helpers), `materials` (ported acceptance scripts `acc_*`), `awp`,
  `forms`, `permits`, `qr`, `quality`, `requisitions`, `scaffold` (module worlds), `api` (HTTP harness),
  `mcp` (MCP harness), `auth`, `settings`, `webhooks`, `contract` (contract checks and scan-card harness),
  `accept` (worlds of acceptance scripts), `ext_demo` (loader of the ext_demo fixture module),
  `channels` (fake SMS and chat adapters, dev flag `TL_CHANNEL_FAKES=1`, registered under `throughline.channels`).
- Same-directory helpers stay beside their tests (`Path(__file__).parent` on `sys.path` is fine).
- Files that locate the repository do it from `Path(__file__).resolve().parents[5]` (group package depth).
- Keep the gate keys in mind: `packages/tl-testkit/src` is non-test code, so it is in every gate part's key.
