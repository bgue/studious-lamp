// Helpers shared by the schedule readers other than XER (mspdi.ts, csv.ts, ifcSchedule.ts): grouped warnings, ISO local dates,
// and a few small utilities. Pure.

/** Groups the warnings by kind: the first message of a kind, with how many more there were. */
export class Issues {
  private seen = new Map<string, { count: number; first: string }>();
  add(kind: string, message: string): void {
    const e = this.seen.get(kind);
    if (e) e.count++;
    else this.seen.set(kind, { count: 1, first: message });
  }
  list(): string[] {
    return [...this.seen.values()].map((e) => (e.count > 1 ? `${e.first} (and ${e.count - 1} more)` : e.first));
  }
}

/** Removes keys whose value is undefined, so optional fields are absent rather than undefined. */
export function clean<T extends object>(o: T): T {
  const r = o as Record<string, unknown>;
  for (const k of Object.keys(r)) if (r[k] === undefined) delete r[k];
  return o;
}

const ISO = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?)?\s*(?:Z|[+-]\d{2}:?\d{2})?$/;

/** '2027-03-14T08:00:00' / '2027-03-14 08:00' / '2027-03-14' -> '2027-03-14T08:00' (a date alone gets `defaultTime`); undefined when unreadable or impossible. */
export function isoLocal(s: string | undefined, defaultTime = '00:00'): string | undefined {
  if (!s) return undefined;
  const m = ISO.exec(s.trim());
  if (!m) return undefined;
  const hh = m[4] === undefined ? Number(defaultTime.slice(0, 2)) : Number(m[4]);
  const mm = m[5] === undefined ? Number(defaultTime.slice(3, 5)) : Number(m[5]);
  const y = Number(m[1]); const mo = Number(m[2]); const d = Number(m[3]);
  if (hh > 23 || mm > 59) return undefined;
  const c = new Date(Date.UTC(y, mo - 1, d));
  if (c.getUTCMonth() !== mo - 1 || c.getUTCDate() !== d) return undefined;
  return `${m[1]}-${m[2]}-${m[3]}T${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
}

/** ISO 8601 duration ('PT16H', 'P2DT4H30M', '-PT8H', 'PT64H0M0S') in hours; days count 24 h here (callers that mean work days scale themselves). */
export function isoDurationToHours(s: string | undefined): number | undefined {
  if (!s) return undefined;
  const m = /^(-)?P(?:(\d+(?:\.\d+)?)W)?(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$/.exec(s.trim());
  if (!m) return undefined;
  const h = Number(m[2] ?? 0) * 168 + Number(m[3] ?? 0) * 24 + Number(m[4] ?? 0) + Number(m[5] ?? 0) / 60 + Number(m[6] ?? 0) / 3600;
  return m[1] ? -h : h;
}
