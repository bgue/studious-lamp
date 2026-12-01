// Agent bridge plugin (docs/design/agent-mcp.md section 4). A page served by xray-mcp carries <meta name="xray-agent">; only then is
// the client (src/agent) imported. A normal, packed or offline page has no tag, so no agent code loads and nothing connects.
//
//   window.__xrayAgent = { state(), allowScreenshots(on) }   (only when the client runs; for smoke tests)

import type { AppPlugin } from '../app';
import { TOKEN_META_NAME } from '../mcp/protocol';
import type { AgentHandle } from '../agent';

let handle: AgentHandle | null = null;
/** A model installed before the client finished loading. */
let modelSeen = false;

export const agentPlugin: AppPlugin = {
  name: 'agent',

  install(app) {
    if (typeof document === 'undefined' || !document.querySelector(`meta[name="${TOKEN_META_NAME}"]`)) return;
    void import('../agent/index')
      .then((m) => {
        handle = m.startAgentBridge(app);
        if (modelSeen) handle?.onModel();
      })
      .catch((e) => console.warn('agent bridge: the client did not load', e instanceof Error ? e.message : String(e)));
  },

  onModel() {
    modelSeen = true;
    handle?.onModel();
  },
};
