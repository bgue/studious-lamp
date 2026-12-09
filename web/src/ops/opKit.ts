// Small helpers the newer operator families share (issue.*, flythrough.*, film.*, the store managers, fourd.*): outcome makers, a
// parameter-schema builder and the shape of a lazy `load`. Pure; no DOM.

import type { OpOutcome, OpParamsSchema, OpSchema } from './types';

export type Facts = Record<string, number | boolean | string>;
type FailCode = 'busy' | 'failed' | 'bad_params' | 'poll_refused' | 'no_model' | 'cancelled' | 'limit' | 'not_allowed';

/** A successful outcome: `facts` go to the ledger and the replay digest, `value` is the result the caller reads (the facts when absent). */
export const ok = (summary: string | undefined, facts: Facts, value: unknown = facts): OpOutcome => ({ ok: true, value, ...(summary ? { summary } : {}), facts });
export const fail = (message: string, code: FailCode = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
export const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));
export const plural = (n: number, word: string): string => `${n} ${word}${n === 1 ? '' : 's'}`;

/** An object schema with no other keys allowed. */
export const params = (properties: Record<string, OpSchema>, required: string[] = []): OpParamsSchema => ({ type: 'object', properties, ...(required.length ? { required } : {}), additionalProperties: false });

export const isOutcome = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x && typeof (x as { ok: unknown }).ok === 'boolean';
