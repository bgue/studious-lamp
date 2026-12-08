# Agent control (xray-mcp)

An AI agent (Claude Code, Claude Desktop, any MCP client) can drive the viewer while you watch: the camera glides, a caption says what the agent is doing, and issues it proposes wait for your Accept. Design: `docs/design/agent-mcp.md`. Contract between server and viewer: `src/mcp/protocol.ts`. Server code: `src/mcp/server/`, launcher `tools/xray-mcp.mjs`.

## Start it

`xray-mcp` is a stdio MCP server. The client starts it; it serves the viewer at `http://127.0.0.1:7811/` and opens that page in your default browser. Keep the page open: the agent's calls go to it. With no page attached, every tool answers `not_connected`.

```
node tools/xray-mcp.mjs [--port 7811] [--viewer FILE] [--no-open]
```

`--viewer` defaults to `web/dist-single/xray-viewer.html` (built with `npm run bundle` if missing), then the repo's `xray-viewer.html`. The TypeScript is bundled for Node on first use and rebuilt when `src/mcp` changes. There are no runtime dependencies.

### Client configuration

Claude Code (`.mcp.json` in the project, or `claude mcp add xray -- node /path/to/web/tools/xray-mcp.mjs`) and Claude Desktop (`claude_desktop_config.json`) take the same entry:

```json
{
  "mcpServers": {
    "xray": {
      "command": "node",
      "args": ["/path/to/web/tools/xray-mcp.mjs"]
    }
  }
}
```

Use the absolute path to `tools/xray-mcp.mjs`. Add `"--no-open"` to `args` if you open the page yourself.

## What the agent can do

Nine tools. Everything visual and timed is an xrayanim script (`script_run`); a few typed tools read data and write records.

| Tool | Does |
| --- | --- |
| `model_info`, `query`, `issue_list` | Read the model set, find elements by criteria, list issues and pending proposals. |
| `script_check`, `script_run`, `script_status`, `script_stop` | Compile, play, poll and stop an xrayanim script. `script_run` fails with `busy` if something is already playing. Each diagnostic of `script_check` has `line`, `col`, `severity`, `message` (with the hint), `code` and `trace` (phase, grammar rule path, found, expected, excerpt; see animation-script-errors.md); a `compile_error` of `script_run` carries the same list in `diagnostics`. |
| `issue_propose` | Stage an issue (label `agent`, status `Draft`) for you to Accept or Discard in the Issues tab. Never exported before it is accepted. |
| `op_list`, `op_run` | List the viewer's operators (the command palette's registry) and run one. `read` runs free; `view` and `write` need `say`; `export` and `destructive` are refused (`consent_required`) unless you turn on "Allow destructive operators" on the agent chip (off by default for every session). Files cannot be given. |
| `screenshot` | A PNG of the view. Refused (`consent_required`) unless you turn on "Allow screenshots" on the agent chip; off by default for every session. |

`script_run`, `script_stop`, `issue_propose` and `screenshot` need a `say` line, shown as a caption before the action. Errors reach the agent as tool errors, `<code>: <message>` (for example `busy`, `user_took_over`, `timeout`). Resources: `xray://docs/script-grammar`, `xray://docs/script-guide`, `xray://docs/query`, `xray://model/summary`.

## You stay in control

Pointer-down or the wheel on the canvas, or Stop on the agent chip, ends the agent's run and the agent hears `user_took_over`.

## Safety

The server binds `127.0.0.1` only and checks `Host` and `Origin` on every request (DNS rebinding); it sets no CORS headers. A random 128-bit token is injected into the page it serves as `<meta name="xray-agent">` and is required (as a bearer token) on every other path. It is never in the URL, in a log line or in anything the agent sees; the URL printed on stderr has no token. A page opened from a file, a pack or a share link has no tag and never connects.
