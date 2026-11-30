// Adapter: the `review` section: queue order of the review walk, whether a confirmation covers every element of the same
// signature, and how far the walk frames an element. Reviewer names are never part of a configuration: they stay a per-session,
// per-device choice (key store of the review log), so `reviewerNames` is refused with a message.
// Live: only `zoom` (the classifier's `reviewZoom` setting) is live; it goes through the classify binding (classify.ts).

import { DEFAULT_REVIEW_ZOOM, REVIEW_ZOOMS } from '../../classify/reviewZoom';
import { WALK_ORDERS } from '../../classify/reviewWalk';
import { type ConfigIssue, type ConfigSection, configRegistry, isPlainObject } from '../registry';
import { applyClassifyDraft, liveClassifyDraft } from './classify';
import { boolAt, enumAt, err, join, mapAt } from './check';

export interface ReviewConfig {
  order: string;
  /** One confirmation covers every element of the same signature (the `type` and `review` orders group them). */
  acceptSignature: boolean;
  zoom: string;
}

const defaults = (): ReviewConfig => ({ order: 'type', acceptSignature: true, zoom: DEFAULT_REVIEW_ZOOM });

export const reviewSection: ConfigSection<ReviewConfig> = {
  name: 'review',
  version: 1,
  defaults,
  validate(value, path): ConfigIssue[] {
    const out: ConfigIssue[] = [];
    if (isPlainObject(value) && 'reviewerNames' in value) out.push(err(join(path, 'reviewerNames'), 'reviewer names are not part of a configuration; they stay a per-device choice'));
    const rest = isPlainObject(value) ? Object.fromEntries(Object.entries(value).filter(([k]) => k !== 'reviewerNames')) : value;
    const s = mapAt(rest, path, ['order', 'acceptSignature', 'zoom'], out);
    if (!s) return out;
    enumAt(s, 'order', WALK_ORDERS, path, out);
    enumAt(s, 'zoom', REVIEW_ZOOMS, path, out);
    boolAt(s, 'acceptSignature', path, out);
    return out;
  },
  collect() {
    const d = liveClassifyDraft();
    return { ...defaults(), ...(d ? { zoom: d.reviewZoom } : {}) };
  },
  apply(value) {
    const d = liveClassifyDraft();
    if (d) applyClassifyDraft({ ...d, reviewZoom: value.zoom as typeof d.reviewZoom });
  },
  schema: {
    type: 'object',
    additionalProperties: false,
    properties: { order: { enum: [...WALK_ORDERS] }, acceptSignature: { type: 'boolean' }, zoom: { enum: [...REVIEW_ZOOMS] } },
  },
};

configRegistry.register(reviewSection);
