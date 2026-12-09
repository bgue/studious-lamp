// Which panel the Properties tab shows (src/ui/propsPanel.ts): the element or the selected issue, the header, and the old tab id.
import { describe, expect, it } from 'vitest';
import { ABSORB_MS, LEGACY_TABS, PropsPanelSwitch, migrateTabId, pickPropsPanel, propsHeader } from '../src/ui/propsPanel';
import { parseDockState } from '../src/ui/rightSidebar';

describe('pickPropsPanel', () => {
  it('shows the element when no issue is selected, whatever the mode', () => {
    expect(pickPropsPanel({ mode: 'issue', hasIssue: false })).toBe('element');
    expect(pickPropsPanel({ mode: 'element', hasIssue: false })).toBe('element');
  });
  it('shows the issue only when one is selected and the mode says so', () => {
    expect(pickPropsPanel({ mode: 'issue', hasIssue: true })).toBe('issue');
    expect(pickPropsPanel({ mode: 'element', hasIssue: true })).toBe('element');
  });
});

describe('PropsPanelSwitch', () => {
  it('starts on the element properties', () => {
    expect(new PropsPanelSwitch().shown(false)).toBe('element');
    expect(new PropsPanelSwitch().shown(true)).toBe('element'); // an issue selected by a load alone does not take over
  });

  it('an issue picked on purpose shows; a new element selection brings the element back; a new pick brings the issue back', () => {
    const s = new PropsPanelSwitch();
    s.elements('1:5', 0);
    s.issuePicked(100);
    expect(s.shown(true)).toBe('issue');
    expect(s.elements('1:9', 100 + ABSORB_MS + 1)).toBe(true);
    expect(s.shown(true)).toBe('element');
    s.issuePicked(5000);
    expect(s.shown(true)).toBe('issue');
  });

  it('the selection that the issue viewpoint makes is its own and does not switch', () => {
    const s = new PropsPanelSwitch();
    s.issuePicked(1000);
    expect(s.elements('3:1,2,3', 1000 + ABSORB_MS - 1)).toBe(false);
    expect(s.shown(true)).toBe('issue');
    // the same selection later is not a change either
    expect(s.elements('3:1,2,3', 9000)).toBe(false);
    expect(s.shown(true)).toBe('issue');
  });

  it('clearing the element selection does not switch; clearing the issue does', () => {
    const s = new PropsPanelSwitch();
    s.issuePicked(0);
    expect(s.elements('', 10_000)).toBe(false);
    expect(s.shown(true)).toBe('issue');
    s.issueGone();
    expect(s.shown(false)).toBe('element');
    expect(s.mode).toBe('element');
  });

  it('the toggle goes to the other panel when both are set, and to the issue when only it is', () => {
    const s = new PropsPanelSwitch();
    s.issuePicked(0);
    expect(s.toggle({ hasIssue: true, hasElements: true })).toBe('element');
    expect(s.toggle({ hasIssue: true, hasElements: true })).toBe('issue');
    // no element selected: nothing to go to from the issue
    expect(s.toggle({ hasIssue: true, hasElements: false })).toBe('issue');
    const t = new PropsPanelSwitch();
    expect(t.toggle({ hasIssue: true, hasElements: false })).toBe('issue');
    // no issue: nothing changes
    expect(new PropsPanelSwitch().toggle({ hasIssue: false, hasElements: true })).toBe('element');
  });
});

describe('propsHeader', () => {
  const base = { hasIssue: true, hasElements: true, issueNumber: 12, elementName: 'Basic Wall (IfcWall)', more: 0 };
  it('has no header without an issue (the element properties look as before)', () => {
    expect(propsHeader({ ...base, hasIssue: false, shown: 'element' })).toBeNull();
  });
  it('names the issue and offers the element when one is selected', () => {
    expect(propsHeader({ ...base, shown: 'issue' })).toEqual({ label: 'Issue #12', toggle: 'Show element' });
    expect(propsHeader({ ...base, shown: 'issue', hasElements: false })).toEqual({ label: 'Issue #12', toggle: null });
  });
  it('names the element and offers the issue', () => {
    expect(propsHeader({ ...base, shown: 'element', more: 2 })).toEqual({ label: 'Element Basic Wall (IfcWall) +2', toggle: 'Show issue' });
    expect(propsHeader({ ...base, shown: 'element', hasElements: false })?.label).toBe('No element selected');
  });
});

describe('the old Issue tab id', () => {
  it('maps to Properties; other ids stay', () => {
    expect(LEGACY_TABS).toEqual({ issue: 'properties' });
    expect(migrateTabId('issue')).toBe('properties');
    expect(migrateTabId('4d')).toBe('4d');
    expect(migrateTabId('constructor')).toBe('constructor');
  });
  it('a stored layout on the Issue tab opens on Properties', () => {
    expect(parseDockState(JSON.stringify({ collapsed: false, tab: 'issue' }), false)).toEqual({ collapsed: false, tab: 'properties' });
    expect(parseDockState(JSON.stringify({ collapsed: true, tab: '4d' }), false)).toEqual({ collapsed: true, tab: '4d' });
  });
});
