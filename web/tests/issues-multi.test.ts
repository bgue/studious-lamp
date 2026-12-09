// The Properties summary of several selected issues (src/issues/multiSummary.ts), and its header line. The DOM is covered by smoke-issue-split.
import { describe, expect, it } from 'vitest';
import { summarize } from '../src/issues/multiSummary';
import { propsHeader } from '../src/ui/propsPanel';
import type { BcfTopic } from '../src/bcf/model';

const t = (o: Partial<BcfTopic>): BcfTopic => ({ guid: 'g', title: 'T', topicType: 'Issue', topicStatus: 'Open', ...o }) as BcfTopic;

describe('summarize', () => {
  it('gives the one value the issues share, and null with the values counted when they differ', () => {
    const rows = summarize([t({ priority: 'High', assignedTo: 'ann' }), t({ priority: 'High', topicStatus: 'Closed' }), t({ priority: 'High', topicStatus: 'Closed', topicType: 'Clash' })]);
    const by = Object.fromEntries(rows.map((r) => [r.key, r]));
    expect(by['priority']).toMatchObject({ common: 'High', values: [{ value: 'High', count: 3 }] });
    expect(by['status']).toMatchObject({ common: null, values: [{ value: 'Closed', count: 2 }, { value: 'Open', count: 1 }] });
    expect(by['type']!.common).toBeNull();
    expect(by['assignee']).toMatchObject({ common: null, values: [{ value: '', count: 2 }, { value: 'ann', count: 1 }] });
  });
  it('an empty value shared by all is common (shown as none)', () => {
    expect(summarize([t({}), t({})]).find((r) => r.key === 'assignee')).toMatchObject({ common: '' });
  });
});

describe('propsHeader with several issues', () => {
  it('says how many', () => {
    const i = { shown: 'issue' as const, hasIssue: true, hasElements: true, issueNumber: null, issueCount: 4, elementName: '', more: 0 };
    expect(propsHeader(i)).toEqual({ label: '4 issues', toggle: 'Show element' });
    expect(propsHeader({ ...i, issueCount: 1, issueNumber: 3 })?.label).toBe('Issue #3');
  });
});
