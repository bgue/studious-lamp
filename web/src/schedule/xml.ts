// A small XML reader for the schedule importers (Microsoft Project XML). Pure and synchronous, so the viewer and node (the
// CLI, vitest) read a file the same way; DOMParser is not needed and not available in node. It reads elements, attributes,
// text, CDATA, character and the five predefined entities; comments, processing instructions and a DOCTYPE are skipped, and
// entity declarations are never expanded (no DTD attacks). Names lose their namespace prefix. Throws on a file that is not XML.

export interface XmlNode {
  name: string;
  attrs: Record<string, string>;
  children: XmlNode[];
  /** The text directly inside the element (children's text not included), trimmed. */
  text: string;
}

const ENTITIES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };

export function decodeEntities(s: string): string {
  if (s.indexOf('&') < 0) return s;
  return s.replace(/&(#x[0-9a-fA-F]+|#\d+|[a-zA-Z]+);/g, (m, e: string) => {
    if (e[0] === '#') {
      const cp = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return Number.isFinite(cp) && cp > 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : m;
    }
    return ENTITIES[e] ?? m;
  });
}

const localName = (n: string): string => { const i = n.indexOf(':'); return i >= 0 ? n.slice(i + 1) : n; };

export function parseXml(input: string): XmlNode {
  const s = input.replace(/^﻿/, '');
  const n = s.length;
  const root: XmlNode = { name: '#document', attrs: {}, children: [], text: '' };
  const stack: XmlNode[] = [root];
  const texts = new Map<XmlNode, string[]>();
  const addText = (t: string): void => { if (t) { const top = stack[stack.length - 1]!; (texts.get(top) ?? texts.set(top, []).get(top)!).push(t); } };
  let i = 0;
  while (i < n) {
    const lt = s.indexOf('<', i);
    if (lt < 0) { addText(decodeEntities(s.slice(i))); break; }
    if (lt > i) addText(decodeEntities(s.slice(i, lt)));
    if (s.startsWith('<!--', lt)) { const e = s.indexOf('-->', lt + 4); if (e < 0) throw new Error('not an XML file: a comment is not closed'); i = e + 3; continue; }
    if (s.startsWith('<![CDATA[', lt)) { const e = s.indexOf(']]>', lt + 9); if (e < 0) throw new Error('not an XML file: a CDATA section is not closed'); addText(s.slice(lt + 9, e)); i = e + 3; continue; }
    if (s.startsWith('<?', lt)) { const e = s.indexOf('?>', lt + 2); if (e < 0) throw new Error('not an XML file: a processing instruction is not closed'); i = e + 2; continue; }
    if (s.startsWith('<!', lt)) { // DOCTYPE, with an optional [ internal subset ] that is skipped
      let j = lt + 2; let depth = 0;
      for (; j < n; j++) { const c = s[j]; if (c === '[') depth++; else if (c === ']') depth--; else if (c === '>' && depth <= 0) break; }
      i = j + 1; continue;
    }
    if (s[lt + 1] === '/') {
      const e = s.indexOf('>', lt);
      if (e < 0) throw new Error('not an XML file: a closing tag is not finished');
      const name = localName(s.slice(lt + 2, e).trim());
      const top = stack[stack.length - 1]!;
      if (stack.length < 2 || top.name !== name) throw new Error(`not an XML file: </${name}> does not match the open <${top.name}>`);
      stack.pop();
      i = e + 1; continue;
    }
    // an opening tag: find its end outside quoted attribute values
    let j = lt + 1; let q = '';
    for (; j < n; j++) { const c = s[j]!; if (q) { if (c === q) q = ''; } else if (c === '"' || c === "'") q = c; else if (c === '>') break; }
    if (j >= n) throw new Error('not an XML file: a tag is not finished');
    let body = s.slice(lt + 1, j);
    const self = body.endsWith('/');
    if (self) body = body.slice(0, -1);
    const m = /^([^\s/>]+)/.exec(body);
    if (!m) throw new Error('not an XML file: a tag has no name');
    const node: XmlNode = { name: localName(m[1]!), attrs: {}, children: [], text: '' };
    const rest = body.slice(m[0].length);
    const re = /([^\s=]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;
    for (let a = re.exec(rest); a; a = re.exec(rest)) node.attrs[localName(a[1]!)] = decodeEntities(a[2] ?? a[3] ?? '');
    stack[stack.length - 1]!.children.push(node);
    if (!self) stack.push(node);
    i = j + 1;
  }
  if (stack.length > 1) throw new Error(`not an XML file: <${stack[stack.length - 1]!.name}> is not closed`);
  for (const [node, parts] of texts) node.text = parts.join('').trim();
  const top = root.children[0];
  if (!top) throw new Error('not an XML file: it has no root element');
  return top;
}

export const child = (n: XmlNode, name: string): XmlNode | undefined => n.children.find((c) => c.name === name);
export const childrenOf = (n: XmlNode, name: string): XmlNode[] => n.children.filter((c) => c.name === name);
export const textOf = (n: XmlNode | undefined, name: string): string => (n ? child(n, name)?.text ?? '' : '');
