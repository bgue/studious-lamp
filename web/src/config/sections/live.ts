// Live bindings. A feature that owns live state (in a plugin, a controller or a service) binds it here once; the adapter then
// reads and writes through it. Adapters never import the plugin, so the Node tools can load every section.
// Unbound (a Node run, or a viewer that has not bound it): `collect` answers the defaults and `apply` does nothing.

export interface LiveBinding<T> {
  collect(): T;
  apply(value: T): void;
}

export interface LiveSlot<T> {
  /** Bind the feature. Returns a function that unbinds it (only if it is still the bound one). */
  bind(b: LiveBinding<T>): () => void;
  get(): LiveBinding<T> | null;
}

export function liveSlot<T>(): LiveSlot<T> {
  let cur: LiveBinding<T> | null = null;
  return {
    bind(b) { cur = b; return () => { if (cur === b) cur = null; }; },
    get: () => cur,
  };
}
