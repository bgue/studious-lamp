// Nearest names for "did you mean": edit distance and a ranked match. Pure; shared by the script diagnostics and the field registries.

/** Edit distance (Levenshtein) of two short words. */
export function editDistance(a: string, b: string): number {
  if (a === b) return 0;
  const m = a.length;
  const n = b.length;
  if (m === 0) return n;
  if (n === 0) return m;
  let prev = Array.from({ length: n + 1 }, (_, j) => j);
  for (let i = 1; i <= m; i++) {
    const cur = [i];
    for (let j = 1; j <= n; j++) {
      cur[j] = Math.min(prev[j]! + 1, cur[j - 1]! + 1, prev[j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    prev = cur;
  }
  return prev[n]!;
}

/** The candidates closest to `word`, best first: a prefix or a small edit distance. Case-insensitive. */
export function nearest(word: string, candidates: Iterable<string>, max = 3): string[] {
  const w = word.toLowerCase();
  const scored: Array<{ c: string; s: number }> = [];
  for (const c of candidates) {
    const l = c.toLowerCase();
    let s: number;
    if (l === w) s = 0;
    else if (w.length >= 2 && (l.startsWith(w) || w.startsWith(l))) s = 0.5;
    else if (w.length >= 3 && l.slice(0, 3) === w.slice(0, 3)) s = 1;
    else {
      // dotted paths: compare the last segment as well, so `alphamax` finds `xray.alphaMax`
      const d = editDistance(w, l);
      const last = l.includes('.') ? editDistance(w, l.slice(l.lastIndexOf('.') + 1)) : d;
      s = Math.min(d, last + 0.25);
    }
    const limit = w.length <= 3 ? 1 : Math.max(2, Math.floor(w.length / 3) + 1);
    if (s <= limit) scored.push({ c, s });
  }
  scored.sort((a, b) => a.s - b.s || a.c.length - b.c.length || (a.c < b.c ? -1 : 1));
  return scored.slice(0, max).map((x) => x.c);
}
