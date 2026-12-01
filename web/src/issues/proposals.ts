// Agent issue proposals (docs/design/agent-mcp.md section 6). A proposal is a BCF topic that the agent asked for and the user has not
// accepted: it is held here, never in `project.topics`, so BCF export, exportZip and saved IFC cannot include it. Accept moves it into
// the project (label `agent`, status `Draft`); Discard drops it. Caps, dedupe and validation are pure and live in this file; the
// viewer side (capture, adopt, ledger) comes in through `ProposalHost`. No DOM. Tested in tests/proposals-*.test.ts.

import type { AgentIssues } from '../agent/issuesPort';
import type { BridgeError, IssueListArgs, IssueListResult, IssueProposeArgs, IssueProposeResult, IssueSummary } from '../mcp/protocol';
import { PROPOSAL_LIMITS } from '../mcp/protocol';
import type { BcfTopic } from '../bcf/model';

export const TITLE_MAX = 200;
export const PRIORITIES = ['Low', 'Normal', 'High', 'Critical'] as const;
/** Rolling window of the per-call cap. */
export const WINDOW_MS = 60_000;
/** The constant that marks agent effects in the ledger (never a client or model name). */
export const VIA = 'agent';

/** A staged proposal. `globalIds` is the requested element set (the dedupe key's second part). */
export interface Proposal {
  id: string;
  topic: BcfTopic;
  globalIds: string[];
  /** Epoch milliseconds. */
  proposedAt: number;
}

export interface ValidArgs {
  title: string;
  description?: string;
  type?: string;
  priority?: string;
  globalIds: string[];
}

const bad = (message: string): BridgeError => ({ code: 'bad_args', message });
export const isError = (x: unknown): x is BridgeError => typeof x === 'object' && x !== null && typeof (x as BridgeError).code === 'string' && !('proposalId' in x);

/** Trimmed, case-folded title plus the sorted, de-duplicated GlobalId set. */
export function dedupeKey(title: string, globalIds: readonly string[]): string {
  return `${title.trim().toLowerCase()}\u0000${[...new Set(globalIds)].sort().join(',')}`;
}

/** Validate and normalise the arguments. `known` says whether a GlobalId exists in the loaded model. */
export function validateArgs(args: IssueProposeArgs, known: (g: string) => boolean): ValidArgs | BridgeError {
  const a = (args ?? {}) as unknown as Record<string, unknown>;
  const title = typeof a['title'] === 'string' ? a['title'].trim() : '';
  if (!title) return bad('title is required and must not be empty');
  if (title.length > TITLE_MAX) return bad(`title is ${title.length} characters; the limit is ${TITLE_MAX}`);
  const out: ValidArgs = { title, globalIds: [] };
  if (a['description'] !== undefined) {
    if (typeof a['description'] !== 'string') return bad('description must be a string');
    if (a['description'].trim()) out.description = a['description'].trim();
  }
  if (a['type'] !== undefined) {
    if (typeof a['type'] !== 'string') return bad('type must be a string');
    if (a['type'].trim()) out.type = a['type'].trim();
  }
  if (a['priority'] !== undefined) {
    if (typeof a['priority'] !== 'string' || !(PRIORITIES as readonly string[]).includes(a['priority'])) return bad(`priority must be one of ${PRIORITIES.join(', ')}`);
    out.priority = a['priority'];
  }
  if (a['globalIds'] !== undefined) {
    if (!Array.isArray(a['globalIds']) || a['globalIds'].some((g) => typeof g !== 'string' || !g)) return bad('globalIds must be an array of non-empty strings');
    out.globalIds = [...new Set(a['globalIds'] as string[])];
    const unknown = out.globalIds.filter((g) => !known(g));
    if (unknown.length) {
      const shown = unknown.slice(0, 5).join(', ');
      return bad(`${unknown.length} GlobalId${unknown.length === 1 ? ' is' : 's are'} not in the loaded model: ${shown}${unknown.length > 5 ? ', ...' : ''}`);
    }
  }
  return out;
}

/** The pending proposals and the rolling window of the per-call cap. No model or viewer knowledge. */
export class ProposalStore {
  private items: Proposal[] = [];
  private stamps: number[] = [];
  private readonly listeners = new Set<() => void>();

  onChange(cb: () => void): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }
  private emit(): void {
    for (const l of this.listeners) l();
  }

  /** All pending proposals (every model); `visible` narrows to the loaded one. */
  all(): Proposal[] {
    return [...this.items];
  }
  get(id: string): Proposal | undefined {
    return this.items.find((p) => p.id === id);
  }
  findDuplicate(key: string, visible: (p: Proposal) => boolean = () => true): Proposal | undefined {
    return this.items.find((p) => visible(p) && dedupeKey(p.topic.title, p.globalIds) === key);
  }

  /** null when a proposal is allowed now, else the `limit` error. `pending` is the count for the loaded model. */
  checkCaps(now: number, pending: number): BridgeError | null {
    this.stamps = this.stamps.filter((t) => now - t < WINDOW_MS);
    if (this.stamps.length >= PROPOSAL_LIMITS.perCall) {
      const wait = Math.max(1, Math.ceil((WINDOW_MS - (now - this.stamps[0]!)) / 1000));
      return { code: 'limit', message: `At most ${PROPOSAL_LIMITS.perCall} proposals per minute: try again in about ${wait} s, or propose fewer, better issues.` };
    }
    if (pending >= PROPOSAL_LIMITS.pending) {
      return { code: 'limit', message: `${pending} proposals are waiting for the user (the limit is ${PROPOSAL_LIMITS.pending}). Wait for them to accept or discard some.` };
    }
    return null;
  }

  add(p: Proposal): void {
    this.items.push(p);
    this.stamps.push(p.proposedAt);
    this.emit();
  }
  /** Put saved proposals back (after a reload). Ids that are here already are left alone; the rate window is not touched. */
  adopt(list: readonly Proposal[]): number {
    let n = 0;
    for (const p of list) {
      if (!p || typeof p.id !== 'string' || !p.topic || !Array.isArray(p.topic.viewpoints) || this.get(p.id)) continue;
      this.items.push({ id: p.id, topic: p.topic, globalIds: Array.isArray(p.globalIds) ? p.globalIds.filter((g) => typeof g === 'string') : [], proposedAt: Number(p.proposedAt) || 0 });
      n++;
    }
    if (n) this.emit();
    return n;
  }
  remove(id: string): Proposal | undefined {
    const i = this.items.findIndex((p) => p.id === id);
    if (i < 0) return undefined;
    const [p] = this.items.splice(i, 1);
    this.emit();
    return p;
  }
}

/** What the viewer side provides. */
export interface ProposalHost {
  hasModel(): boolean;
  hasGlobalId(g: string): boolean;
  /** Capture the current view as a staged topic (label `agent`, status `Draft`), not in the project. */
  capture(a: ValidArgs): BcfTopic;
  /** Is a proposal of the loaded model (listed, counted, deduped)? */
  inScope(t: BcfTopic): boolean;
  /** Put an accepted topic into the project. */
  adopt(t: BcfTopic): void;
  /** The existing ledger recording of issues (`data.via` is added here). */
  record(kind: 'issue.create' | 'issue.update', t: BcfTopic, what: Record<string, unknown>): void;
  /** The topics of the loaded model, for `list`. */
  topics(): BcfTopic[];
  now(): number;
}

const summaryOf = (t: BcfTopic, elements: number, kind: IssueSummary['kind']): IssueSummary => ({
  id: t.guid,
  title: t.title,
  status: t.topicStatus,
  ...(t.priority ? { priority: t.priority } : {}),
  labels: [...t.labels],
  elements,
  kind,
});

/** Elements a topic is about: the selection of its first viewpoint. */
const elementCount = (t: BcfTopic): number => (t.viewpoints[0]?.data?.selection?.length ?? 0);

/** The AgentIssues implementation, plus accept and discard for the Issues tab. */
export class ProposalService implements AgentIssues {
  constructor(readonly store: ProposalStore, private readonly host: ProposalHost) {}

  /** Pending proposals of the loaded model, oldest first. */
  pending(): Proposal[] {
    return this.store.all().filter((p) => this.host.inScope(p.topic));
  }

  async propose(args: IssueProposeArgs): Promise<IssueProposeResult | BridgeError> {
    if (!this.host.hasModel()) return { code: 'no_model', message: 'No model is loaded in the viewer.' };
    const v = validateArgs(args, (g) => this.host.hasGlobalId(g));
    if (isError(v)) return v;
    const visible = (p: Proposal): boolean => this.host.inScope(p.topic);
    const dup = this.store.findDuplicate(dedupeKey(v.title, v.globalIds), visible);
    if (dup) return { proposalId: dup.id, deduped: true, pending: this.pending().length };
    const now = this.host.now();
    const cap = this.store.checkCaps(now, this.pending().length);
    if (cap) return cap;
    let topic: BcfTopic;
    try {
      topic = this.host.capture(v);
    } catch (e) {
      return { code: 'internal', message: e instanceof Error ? e.message : String(e) };
    }
    this.store.add({ id: topic.guid, topic, globalIds: v.globalIds, proposedAt: now });
    this.host.record('issue.create', topic, { via: VIA, proposal: true });
    return { proposalId: topic.guid, deduped: false, pending: this.pending().length };
  }

  list(args: IssueListArgs = {}): IssueListResult {
    const rows: IssueSummary[] = this.host.topics().map((t) => summaryOf(t, elementCount(t), 'topic'));
    if (args.includeProposals !== false) for (const p of this.pending()) rows.push(summaryOf(p.topic, p.globalIds.length, 'proposal'));
    const limit = typeof args.limit === 'number' && args.limit >= 1 ? Math.floor(args.limit) : rows.length;
    return { issues: rows.slice(0, limit), truncated: rows.length > limit };
  }

  /** Make a proposal a normal topic. Returns its guid, or null for an unknown id. */
  accept(id: string): string | null {
    const p = this.store.remove(id);
    if (!p) return null;
    const t = p.topic;
    t.topicStatus = 'Draft';
    if (!t.labels.includes('agent')) t.labels.push('agent');
    this.host.adopt(t);
    this.host.record('issue.update', t, { change: 'accept', via: VIA });
    return t.guid;
  }

  discard(id: string): boolean {
    const p = this.store.remove(id);
    if (!p) return false;
    this.host.record('issue.update', p.topic, { change: 'discard', via: VIA });
    return true;
  }

  acceptAll(): number {
    return this.pending().filter((p) => this.accept(p.id)).length;
  }
  discardAll(): number {
    return this.pending().filter((p) => this.discard(p.id)).length;
  }
}
