// Which panel the Properties tab of the right sidebar shows: the properties of the selected element, or the details of the
// selected issue. Pure logic (no DOM), so it is unit tested (tests/props-panel.test.ts); plugins/rightSidebar.ts builds the panel
// and plugins/issues.ts supplies the issue.
//
// Rules:
//   * no issue selected: the element properties, exactly as before.
//   * an issue is picked on purpose (a pin, a list row, Nearby, a new issue, `issues.*` operators): the issue shows.
//   * the elements of the issue's viewpoint get selected along with it: that selection (it arrives within ABSORB_MS) does not
//     count as a new choice.
//   * a different element is selected afterwards: the element shows again.
//   * when both are set the header offers "Show element" / "Show issue".

export type PropsPanel = 'issue' | 'element';

/** After an issue is picked, a change of the element selection inside this time is the issue's own (its viewpoint selects). */
export const ABSORB_MS = 1200;

export interface PropsPanelInput {
  /** The choice made last (a pick, an element selection or the toggle). */
  mode: PropsPanel;
  /** An issue is selected. */
  hasIssue: boolean;
}

/** The panel to show. Without a selected issue the element properties show whatever the mode is. */
export function pickPropsPanel(i: PropsPanelInput): PropsPanel {
  return i.hasIssue && i.mode === 'issue' ? 'issue' : 'element';
}

export class PropsPanelSwitch {
  mode: PropsPanel = 'element';
  private sig = '';
  private absorbUntil = 0;

  /** An issue was picked on purpose: show it. */
  issuePicked(now: number): void {
    this.mode = 'issue';
    this.absorbUntil = now + ABSORB_MS;
  }

  /** The issue selection was cleared (or the issue is gone): the element properties show again. */
  issueGone(): void {
    this.mode = 'element';
  }

  /**
   * The element selection, as a string that changes when it does. Returns true when this switched to the element panel (a
   * new, non-empty selection after the issue was shown). The first call only records the selection.
   */
  elements(sig: string, now: number): boolean {
    if (sig === this.sig) return false;
    const was = this.sig;
    this.sig = sig;
    if (this.mode !== 'issue' || sig === '') return false;
    if (now < this.absorbUntil) return false;
    this.mode = 'element';
    return was !== sig;
  }

  /** The header button: the other panel. Returns the panel shown after. */
  toggle(i: { hasIssue: boolean; hasElements: boolean }): PropsPanel {
    const now = pickPropsPanel({ mode: this.mode, hasIssue: i.hasIssue });
    if (now === 'issue') {
      if (i.hasElements) this.mode = 'element';
    } else if (i.hasIssue) this.mode = 'issue';
    return pickPropsPanel({ mode: this.mode, hasIssue: i.hasIssue });
  }

  shown(hasIssue: boolean): PropsPanel {
    return pickPropsPanel({ mode: this.mode, hasIssue });
  }
}

export interface PropsHeaderInput {
  shown: PropsPanel;
  hasIssue: boolean;
  hasElements: boolean;
  /** The pin number of the issue. */
  issueNumber: number | null;
  /** Several issues are selected: how many. */
  issueCount?: number;
  /** First selected element: name or class. */
  elementName: string;
  /** Selected elements beyond the first. */
  more: number;
}

export interface PropsHeader {
  /** "Issue #12" or "Element Basic Wall". */
  label: string;
  /** "Show element", "Show issue", or null when there is no other panel to go to. */
  toggle: string | null;
}

/** The header line over the Properties tab, or null when there is nothing to tell apart (no issue is selected). */
export function propsHeader(i: PropsHeaderInput): PropsHeader | null {
  if (!i.hasIssue) return null;
  if (i.shown === 'issue' && (i.issueCount ?? 0) > 1) return { label: `${i.issueCount} issues`, toggle: i.hasElements ? 'Show element' : null };
  if (i.shown === 'issue') return { label: i.issueNumber !== null ? `Issue #${i.issueNumber}` : 'Issue', toggle: i.hasElements ? 'Show element' : null };
  const el = i.hasElements ? `Element ${i.elementName}${i.more > 0 ? ` +${i.more}` : ''}`.trim() : 'No element selected';
  return { label: el, toggle: 'Show issue' };
}

/** The legacy id of the old Issue tab and the tab it became. */
export const LEGACY_TABS: Readonly<Record<string, string>> = { issue: 'properties' };

/** A stored or requested tab id: an old one maps to the tab that replaced it. */
export function migrateTabId(id: string): string {
  return Object.prototype.hasOwnProperty.call(LEGACY_TABS, id) ? LEGACY_TABS[id]! : id;
}

/** What the plugin that owns the issues gives the Properties tab (src/plugins/issues.ts sets it; the Properties tab asks). */
export interface PropsIssueSource {
  /** The selected issue (guid, pin number), or null. */
  current(): { guid: string; number: number | null; count?: number } | null;
  /** Build the issue details into `host`. `active()` says whether they are on screen (the panel draws only then). */
  mount(host: HTMLElement, active: () => boolean): { render(): void; dispose(): void };
  /** Runs `cb` when the issue selection or an issue changes. Returns an unsubscribe function. */
  onChange(cb: () => void): () => void;
  /** Counts the issues picked on purpose. */
  pickSeq(): number;
}

let source: PropsIssueSource | null = null;
const sourceListeners = new Set<() => void>();

export function setPropsIssueSource(s: PropsIssueSource | null): void {
  source = s;
  for (const cb of [...sourceListeners]) cb();
}
export function getPropsIssueSource(): PropsIssueSource | null {
  return source;
}
/** Runs `cb` when the source is set (the Properties tab may be built before the issues plugin installs). */
export function onPropsIssueSource(cb: () => void): () => void {
  sourceListeners.add(cb);
  return () => sourceListeners.delete(cb);
}
