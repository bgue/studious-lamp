// Tiny DOM helpers of the field runtime. Text goes in with textContent only, never innerHTML.

export const $ = <T extends HTMLElement = HTMLElement>(id: string): T | null => document.getElementById(id) as T | null;

export interface ElOpts {
  id?: string;
  cls?: string;
  text?: string;
  attrs?: Record<string, string>;
  on?: Record<string, (e: Event) => void>;
}

export function el<K extends keyof HTMLElementTagNameMap>(tag: K, o: ElOpts = {}, kids: Array<Node | string> = []): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (o.id) e.id = o.id;
  if (o.cls) e.className = o.cls;
  if (o.text !== undefined) e.textContent = o.text;
  if (o.attrs) for (const k of Object.keys(o.attrs)) e.setAttribute(k, o.attrs[k]!);
  if (o.on) for (const k of Object.keys(o.on)) e.addEventListener(k, o.on[k]!);
  for (const k of kids) e.append(k);
  return e;
}

export function button(id: string, text: string, label: string | null, on: () => void, cls = ''): HTMLButtonElement {
  const b = el('button', { id, cls, text, attrs: { type: 'button', ...(label ? { 'aria-label': label } : {}) } });
  b.addEventListener('click', on);
  return b;
}

/** A node that can leave its place and come back to it: a comment marks the place. */
export class Movable {
  private readonly mark: Comment;
  constructor(readonly node: HTMLElement) {
    this.mark = document.createComment('xf');
    node.before(this.mark);
  }
  to(parent: Element, before: Node | null = null): void {
    if (before) parent.insertBefore(this.node, before);
    else parent.append(this.node);
  }
  home(): void {
    this.mark.after(this.node);
  }
}

/** A matchMedia that works without one (old engines): `matches` is false, no event. */
export function media(q: string, on: () => void): { matches(): boolean } {
  if (!window.matchMedia) return { matches: () => false };
  const m = window.matchMedia(q);
  if (m.addEventListener) m.addEventListener('change', on);
  else if (m.addListener) m.addListener(on);
  return { matches: () => m.matches };
}
