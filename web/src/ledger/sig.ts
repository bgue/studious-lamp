// The element signature of the decision store (classify/decisionSig.ts) as the short string of a ledger line, and back.
//   a:<hash>|p:<hash or ->|s:<storey name>@<elevation or ->|g:<11 numbers separated by commas, optional>
// The storey name is percent-encoded for the separators. Pure.

import type { ElementSignature } from '../classify/decisionSig';
import { SIGNATURE_VERSION } from '../classify/decisionSig';

const enc = (s: string): string => s.replace(/[|%@]/g, (c) => `%${c.charCodeAt(0).toString(16).padStart(2, '0')}`);
const dec = (s: string): string => s.replace(/%([0-9a-f]{2})/g, (_m, h: string) => String.fromCharCode(parseInt(h, 16)));

export function encodeSig(s: ElementSignature): string {
  const parts = [`a:${s.a}`, `p:${s.p ?? '-'}`, `s:${s.st ? `${enc(s.st.name)}@${s.st.elevation}` : '-'}`];
  if (s.g) parts.push(`g:${s.g.join(',')}`);
  return parts.join('|');
}

export function decodeSig(text: string | undefined): ElementSignature | undefined {
  if (!text) return undefined;
  const f = new Map<string, string>();
  for (const part of text.split('|')) { const i = part.indexOf(':'); if (i > 0) f.set(part.slice(0, i), part.slice(i + 1)); }
  const a = f.get('a');
  if (!a) return undefined;
  const p = f.get('p');
  const st = f.get('s');
  let storey: ElementSignature['st'] = null;
  if (st && st !== '-') { const at = st.lastIndexOf('@'); storey = { name: dec(st.slice(0, at)), elevation: Number(st.slice(at + 1)) }; }
  const sig: ElementSignature = { v: SIGNATURE_VERSION, a, p: p === undefined || p === '-' ? null : p, st: storey };
  const g = f.get('g');
  if (g) sig.g = g.split(',').map(Number);
  return sig;
}
