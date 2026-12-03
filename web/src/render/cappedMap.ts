/** Map with a size cap: when it is full, the oldest half (insertion order) is dropped before the next entry is added. */
export class CappedMap<K, V> {
  private readonly map = new Map<K, V>();
  constructor(readonly cap: number) {}

  get size(): number {
    return this.map.size;
  }

  get(key: K): V | undefined {
    return this.map.get(key);
  }

  has(key: K): boolean {
    return this.map.has(key);
  }

  set(key: K, value: V): void {
    if (!this.map.has(key) && this.map.size >= this.cap) {
      let drop = this.map.size >> 1;
      for (const k of this.map.keys()) {
        if (drop-- <= 0) break;
        this.map.delete(k);
      }
    }
    this.map.set(key, value);
  }

  clear(): void {
    this.map.clear();
  }
}

/** One finite number for an unordered pair of non-negative integer ids below 2^26 (min * 2^26 + max, exact in a double). */
export function pairKeyNum(a: number, b: number): number {
  return a < b ? a * 67108864 + b : b * 67108864 + a;
}
