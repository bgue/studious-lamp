// The sentences of the dialog for a failure of the issue choice: plain words, no operator text.

/** The sentence for a failure of the issue choice: the message of a SubsetError in plain words, or a generic line. */
export function subsetTopicsMessage(e: unknown): string {
  const m = e instanceof Error ? e.message.trim() : '';
  if (!m) return 'These issues could not be chosen.';
  const miss = /No issue or element matches "([^"]*)"/.exec(m);
  if (miss) return `There is no issue or element "${miss[1]}".`;
  return m.replace(/^near: /, '').replace(/^radius: /, 'The radius: ');
}

/** "There is no issue #999 (the list has #1 to #20)." for a near issue number that no issue has. */
export function nearIssueError(n: number, numbers: readonly number[]): string {
  const ns = numbers.filter((x) => x > 0);
  if (!ns.length) return `There is no issue #${n} (no issue has a pin number).`;
  return `There is no issue #${n} (the list has #${Math.min(...ns)} to #${Math.max(...ns)}).`;
}
