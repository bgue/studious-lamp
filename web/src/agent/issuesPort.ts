// The seam between the agent bridge (src/agent, src/plugins/agent.ts) and the issue proposals (src/issues/proposals.ts,
// src/plugins/issues.ts). The issues side registers an implementation; the bridge calls it for issue_propose and issue_list.
// docs/design/agent-mcp.md section 6.
import type { IssueListArgs, IssueListResult, IssueProposeArgs, IssueProposeResult, BridgeError } from '../mcp/protocol';

export interface AgentIssues {
  /** Stage a proposal from the current view. Returns a BridgeError for caps (`limit`), bad input (`bad_args`) or no model (`no_model`). */
  propose(args: IssueProposeArgs): Promise<IssueProposeResult | BridgeError>;
  list(args: IssueListArgs): IssueListResult;
}

let impl: AgentIssues | null = null;

export function setAgentIssues(x: AgentIssues | null): void {
  impl = x;
}

export function getAgentIssues(): AgentIssues | null {
  return impl;
}

export function isBridgeError(x: unknown): x is BridgeError {
  return typeof x === 'object' && x !== null && typeof (x as BridgeError).code === 'string' && typeof (x as BridgeError).message === 'string' && !('proposalId' in x);
}
