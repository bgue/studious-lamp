# Agent control over MCP (xray-mcp)

Status: accepted for increment 1, 2026-12-01. Contract: `web/src/mcp/protocol.ts` (shared by the server and the viewer).

An AI agent drives the viewer through an MCP server and the user watches it happen in the viewer: the camera glides, captions
say what the agent is doing, issues it proposes wait for the user's Accept. Scripts (the xrayanim language) do everything
visual and timed; a few typed tools read data and write records.

## 1. Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Transport | `xray-mcp` (Node, stdio MCP) serves the single-file viewer itself at `http://127.0.0.1:7811/` and opens it in the default browser. The page talks back over plain HTTP on the same origin: one long-lived `fetch` NDJSON stream down, POSTs up. | Same origin: exact Host/Origin checks, no `file://` origin `null`. Zero new dependencies (`node:http`; no `ws`). |
| Playwright | Tests only. | A separate profile: the user would not be watching their own viewer. |
| Attach to an already open tab | Later (same protocol, cross-origin, pasted token). | Increment 1 accepts that the served origin has its own storage (scripts, BCF author, ledger). |
| Pairing | The server mints a 128-bit token and injects it as `<meta name="xray-agent">` into the page it serves. The viewer reads it once and removes the element. Never in the URL, never sent through the model. | Share links copy the whole query (`src/views/model.ts` `viewShareUrl`); a code typed through the chat lands in the chat log and 6 digits can be guessed. |
| API style | Script-first for showing; typed tools for reading and for records; and a general runner for the rest, `op_list` and `op_run`, generated from the operator registry (`operators.md`). **Reversed:** this row said "no raw action runner". The reason was that actions carry no safe/destructive flag; operators carry an `effect` (read, view, write, export, destructive), so the runner can gate by it. `read` runs free, `view` and `write` need `say` and are paced like `script_run`, `export` and `destructive` are refused with `consent_required` unless the user turns on "Allow destructive operators" on the agent chip for this session (default off, not persisted, like screenshots). Files cannot be given over MCP; parameters and results go through the ledger scrubbing. The nine typed tools are unchanged. | The language already has limits, diagnostics and visible playback but no return values and no issue statement; the typed tools stay the safest way to show and to propose. The runner covers what no tool does, without a tool per feature. |
| Agent issues | Staged proposals, label `agent`, status `Draft`, Accept/Discard in the Issues tab, out of every export until accepted. Caps in the viewer. | No flood, no unreviewed BCF out of the door. |
| Screenshots | A tool, refused unless the user turns on "Allow screenshots" on the agent chip for this session (default off). | The picture goes to the model provider. |
| Phones, XR, LAN | Out of scope. | A phone cannot reach the desktop's loopback; a LAN bind is the exposure we refuse. |
| Headless mode | Yes, through the `xray` CLI (`xray ops list`, `xray run <op>`), not through this server. **Reversed:** this row said "No". The MCP server still needs the user's open viewer (it is for watching); an agent that has a shell and no viewer runs the same operators with `xray`, which refuses viewer-only operators (`needs_viewer`). | One registry serves both. The CLI has no caption and no take-over, so nothing is paced there; `destructive` needs `--yes`. |

## 2. Server (`web/tools/xray-mcp.mjs`, `web/src/mcp/server/*`)

- `xray-mcp [--port 7811] [--viewer FILE] [--no-open]`. Viewer default: `web/dist-single/xray-viewer.html` (built with `npm run bundle` if missing), then the repo's root `xray-viewer.html`.
- Bundled for Node like the other CLIs (vite ssr on first use, rebuilt when sources are newer). No runtime dependencies.
- MCP over stdio: JSON-RPC 2.0, one message per line. `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/read`. Logs go to stderr only.
- Tools: the nine of `protocol.ts` plus the gateway `op_list` and `op_run`, with JSON Schemas. `op_list` returns the manifests of the operators with the `mcp` surface (id, label, group, description, parameter schema, effect, needs, undo) and, for one that cannot run now, `refused` with the reason. `op_run` returns `{ ok, summary, value }` or `{ ok: false, error }`; an operator failure (`bad_params`, `needs_viewer`, `no_model`, `poll_refused`, `unknown_op`, ...) is an MCP tool error `<code>: <message>`. `tools/call` forwards to the viewer; errors come back as MCP tool results with `isError: true` and the text `<code>: <message>`. `screenshot` returns an MCP image content block.
- Resources: `xray://docs/script-grammar` (docs-features/animation-script-grammar.md), `xray://docs/script-guide`, `xray://docs/query` (docs-features/sets-query.md), `xray://model/summary` (forwards `model_info`).
- HTTP: bind `127.0.0.1` only. Every request: `Host` must equal `127.0.0.1:<port>` (DNS rebinding), and `Origin`, when present, must equal `http://127.0.0.1:<port>`. No CORS headers. Every path but `GET /` needs `Authorization: Bearer <token>`; compare in constant time. `GET /` serves the viewer with the meta tag injected into `<head>` and `Cache-Control: no-store`.
- One viewer stream at a time; a newer one gets the calls and the older gets `{"type":"replaced"}` and is closed. Ping every 15 s.
- Calls wait at most 30 s for the viewer (`timeout`). No viewer attached: `not_connected` at once, with a hint that the browser page must be open.

## 3. Wire protocol

`POST /agent/hello` (HelloMessage) on attach and after every reload; `GET /agent/stream` (NDJSON StreamMessage lines);
`POST /agent/result` (ResultMessage). Types and constants: `protocol.ts`. Unknown tools or malformed args: `bad_args`.

## 4. Viewer bridge (`web/src/agent/*`, `web/src/plugins/agent.ts`)

- Loaded only when the page carries the meta tag: the plugin checks for it at start-up and dynamically imports the client. A packed or offline page has no tag, so it never loads the client. The client removes the tag before anything else can serialise the document.
- Reconnects with back-off while the server runs; stops on `replaced`.
- **Agent chip** (top-right, all widths): "Agent connected · Stop", an "Allow screenshots" toggle, an "Allow destructive operators" toggle (export and destructive operators; both off after every reload), and the current `say` line. Stop ends the agent's run (no restore) and fails pending calls with `user_took_over`.
- **Narration:** every mutating tool carries `say` (so does `op_run` for every operator that is not `read`); it shows as a caption (the existing caption overlay of the score player, `src/anim/hud`) for at least 1.5 s, and the write waits 0.6 s after it appears.
- **Scripts:** compiled and run through `runScript` (`src/anim/script/runner.ts`) with `CompileOptions.limits = AGENT_SCRIPT_LIMITS`, never through `window.__xrayScript.run` (it overwrites the user's editor draft) and never stored. `leave: false` restores the view after the run (as today); `leave: true` keeps the end state. `script_run` answers with a run id as soon as playback starts; `script_status` reports state, line (from `RunHooks.onLine`) and time.
- **Take over:** while an agent run plays, pointer-down or wheel on the canvas, or Stop, stops it without restore; the run's state becomes `took_over` and pending calls fail with `user_took_over`.
- **Busy:** if the player is already playing (the user's script, a fly-through), `script_run` fails with `busy`; nothing is queued.
- **Model changes:** each call notes the model set id; if it changes before the effect, `model_changed`. Elements are addressed by GlobalId only.
- **model_info / query:** read the loaded model set; `query` uses the criteria compiler of `src/query`.
- **screenshot:** the BCF snapshot path at the requested width (≤ 1280), only with the chip's toggle on (`consent_required` otherwise). The toggle is not persisted.

## 5. Ledger

Agent effects are recorded with the existing kinds and `data.via: "agent"` (the constant, never a client or model name). A script
run by the agent is a `script.run` event if that kind exists, otherwise no new kind in increment 1 (noted as a gap). The privacy
check stays as is.

## 6. Issue proposals (`web/src/issues/proposals.ts`, Issues tab)

- `propose` captures the current viewpoint (and a snapshot image kept locally), title, description, priority, type, the GlobalIds. Author is never taken from the agent: it stays the user's configured author or "unknown"; the agent tool has no author field.
- Staged outside the project's topics until accepted: export, BCF zip and saved IFC never include pending proposals.
- Caps: 10 per call window (one tool call proposes one; the window is 10 proposals per 60 s), 25 pending; beyond that `limit`. Dedupe on title (trimmed, case-folded) plus the sorted GlobalId set: the existing pending id is returned with `deduped: true`.
- Issues tab: a filter "Proposed by agent (N)" listing proposals with Accept (becomes a normal topic with label `agent`, status `Draft`), Discard, and Accept all / Discard all. Selecting a proposal applies its viewpoint.
- Pending proposals persist per model in the same store as the issues (so a reload keeps them), marked as proposals.
- Ledger: accept and discard are recorded with `data.via: "agent"` on the proposal's own event; `issue.*` kinds as they exist.
- Wiring: the issues plugin registers `setAgentIssues({ propose, list })` (`src/agent/issuesPort.ts`); the bridge calls it.

## 7. Increment 1 and later

Increment 1: sections 2–6. Later: attach to an open tab; step mode (Next before each write); an undo checkpoint "before the agent
session" (the undo stack has no groups and keeps 100 entries); classify tools; `issue_update`; an activity-log tab; a `script.run`
ledger kind if missing.

Never: pairing state in the URL; an agent-supplied author; a LAN bind; the token in any saved, packed or shared output.
