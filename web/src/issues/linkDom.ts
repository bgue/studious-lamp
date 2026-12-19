// Links of an issue in the DOM (format 2). A link becomes an `<a>` only after its URL is parsed again and its scheme is checked
// (importLinks.safeHref); the label is set with textContent; it opens in a new tab with `rel="noopener noreferrer"` and no referrer.
// Nothing here fetches anything: no prefetch, no favicon, no preview. Used by the Properties panel; the field page runtime builds the same
// element in src/field/ (it cannot import the panel).

import { el } from '../ui/dom';
import type { FieldTopic, IssueLink } from './fieldTypes';
import { labelOfLink, resolveIssueLink, safeHref } from './importLinks';

/** An anchor for a url link, or null when the stored URL is not an allowed link (nothing is shown as a link then). */
export function linkAnchor(l: IssueLink, label?: string): HTMLAnchorElement | null {
  const href = safeHref(l.url);
  if (!href) return null;
  const a = document.createElement('a');
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  a.referrerPolicy = 'no-referrer';
  a.className = 'fi-link';
  a.textContent = label ?? labelOfLink(l);
  return a;
}

export interface LinksDeps {
  topics(): readonly FieldTopic[];
  /** Select and frame an issue. */
  openIssue(guid: string): void;
}

/** The Links list of one issue: a row for each link (kind, then the link or the issue), and the "Not in the import" note. */
export function linksSection(t: FieldTopic, deps: LinksDeps): HTMLElement | null {
  const f = t.field;
  if (!f?.links?.length && !f?.notInSource) return null;
  const root = el('div', 'fi-links', { 'data-links': t.guid });
  root.appendChild(el('div', 'is-h', undefined, 'Links'));
  if (f.notInSource) root.appendChild(el('div', 'is-meta', { 'data-not-in-source': f.notInSource }, `Not in the import of ${f.notInSource}`));
  for (const l of f.links ?? []) {
    const row = el('div', 'fi-link-row', { 'data-link-kind': l.kind });
    row.appendChild(el('span', 'fi-link-kind', undefined, l.kind));
    row.appendChild(document.createTextNode(' '));
    if (l.issue) {
      const target = resolveIssueLink(l, deps.topics());
      if (target) {
        const b = el('button', 'fi-btn fi-link', { type: 'button', 'data-act': 'link-open-issue', 'data-target': target.guid }, labelOfLink(l, target));
        b.addEventListener('click', () => deps.openIssue(target.guid));
        row.appendChild(b);
      } else {
        row.appendChild(el('span', 'fi-link-missing', { 'data-act': 'link-missing', title: `${l.issue.source}:${l.issue.externalId}` }, labelOfLink(l)));
        row.appendChild(el('span', 'is-meta', undefined, ' not imported yet'));
      }
    } else {
      const a = linkAnchor(l);
      if (a) row.appendChild(a);
      else row.appendChild(el('span', 'is-meta', undefined, 'a link this viewer does not open'));
    }
    root.appendChild(row);
  }
  return root;
}
