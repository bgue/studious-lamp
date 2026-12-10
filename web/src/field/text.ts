// Small pure text helpers of the field runtime (no DOM): shared by the shell, the Next bar and Send. Tested in tests/field-runtime.test.ts.

/** "1 issue", "3 issues". */
export const plural = (n: number, one: string, many = `${one}s`): string => `${n} ${n === 1 ? one : many}`;

/** A name that is safe in a file name: letters, digits, space, dot, dash and underscore only; spaces become dashes; never empty. */
export function safeName(title: string, fallback = 'field'): string {
  const s = title.normalize('NFKD').replace(/[^\w .-]/g, '').trim().replace(/\s+/g, '-').replace(/^[.-]+|[.-]+$/g, '').slice(0, 60);
  return s || fallback;
}

/** The date part of an ISO time ("2026-12-10"). */
export const dayOf = (iso: string): string => iso.slice(0, 10);
