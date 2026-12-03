// Entry of the agent bridge client, loaded by src/plugins/agent.ts only when the page carries <meta name="xray-agent">. Wires the
// transport, the dispatcher, the chip and the canvas take-over, and exposes window.__xrayAgent for smoke tests.

import type { ViewerApp } from '../app';
import { BRIDGE_PROTOCOL } from '../mcp/protocol';
import type { HelloMessage, RunState } from '../mcp/protocol';
import { BridgeClient, bridgeOrigin, releaseFromMeta, takeToken } from './client';
import { createChip } from './chip';
import { AgentDispatcher } from './dispatcher';
import { createDeps, currentModelNames, currentModelSetId } from './host';

export interface AgentState {
  connected: boolean;
  replaced: boolean;
  /** 'idle' before any run. */
  run: RunState | 'idle';
  runId: string | null;
  line: number | null;
  t: number;
  duration: number;
  say: string;
  allowScreenshots: boolean;
  allowDestructive: boolean;
  pending: number;
  tookOver: boolean;
}

export interface AgentHandle {
  state(): AgentState;
  allowScreenshots(on?: boolean): boolean;
  allowDestructive(on?: boolean): boolean;
  /** The loaded model changed. */
  onModel(): void;
}

declare global {
  interface Window {
    __xrayAgent?: { state(): AgentState; allowScreenshots(on?: boolean): boolean; allowDestructive(on?: boolean): boolean };
  }
}

let started: AgentHandle | null = null;

export function startAgentBridge(app: ViewerApp): AgentHandle | null {
  if (started) return started;
  if (!takeToken()) return null; // reads the token and removes the meta element first

  let allow = false;
  let allowDestroy = false;
  const chip = createChip({
    onStop: () => dispatcher.takeOver(),
    onToggleScreenshots: (on) => {
      allow = on;
    },
    onToggleDestructive: (on) => {
      allowDestroy = on;
    },
  });
  const dispatcher: AgentDispatcher = new AgentDispatcher(
    createDeps(app, {
      showSay: (t) => {
        chip.setSay(t);
        chip.showCaption(t);
      },
      hideSay: () => chip.hideCaption(),
      screenshotsAllowed: () => allow,
      destructiveAllowed: () => allowDestroy,
      onChange: () => chip.setSay(dispatcher.say),
    }),
  );

  const client = new BridgeClient({
    origin: bridgeOrigin(),
    handler: dispatcher,
    hello: (): HelloMessage => ({ protocol: BRIDGE_PROTOCOL, release: releaseFromMeta(), modelSetId: currentModelSetId(app), models: currentModelNames(app) }),
    onConnected: (on) => {
      chip.setConnected(on);
      if (!on) chip.hideCaption();
    },
    onReplaced: () => {
      dispatcher.takeOver();
      chip.setConnected(false);
    },
  });

  // Take over: a pointer press or the wheel on the canvas while an agent run plays or a call waits.
  const grab = (): void => {
    if (dispatcher.busyForTakeOver()) dispatcher.takeOver();
  };
  app.canvas.addEventListener('pointerdown', grab, true);
  app.canvas.addEventListener('wheel', grab, { capture: true, passive: true });

  const handle: AgentHandle = {
    state: () => {
      const r = dispatcher.runSnapshot();
      return {
        connected: client.isConnected,
        replaced: client.isReplaced,
        run: r ? r.state : 'idle',
        runId: r ? r.runId : null,
        line: r ? r.line : null,
        t: r ? r.t : 0,
        duration: r ? r.duration : 0,
        say: dispatcher.say,
        allowScreenshots: allow,
        allowDestructive: allowDestroy,
        pending: dispatcher.pendingCount(),
        tookOver: dispatcher.tookOver,
      };
    },
    allowScreenshots: (on) => {
      if (on !== undefined) {
        allow = on;
        chip.setAllowScreenshots(on);
      }
      return allow;
    },
    allowDestructive: (on) => {
      if (on !== undefined) {
        allowDestroy = on;
        chip.setAllowDestructive(on);
      }
      return allowDestroy;
    },
    onModel: () => {
      dispatcher.onModelChanged();
      void client.sendHello();
    },
  };
  window.__xrayAgent = { state: handle.state, allowScreenshots: handle.allowScreenshots, allowDestructive: handle.allowDestructive };
  started = handle;
  void client.start();
  return handle;
}
