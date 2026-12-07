// What the photos plugin offers other features (the `photos` service of the viewer, `window.__xrayPhotos`): the operators, the report, the
// exported pages and the tests reach the photos through it. Types only.

import type { IssuePhoto, PhotoShape } from './model';
import type { PhotoService } from './service';
import type { PhotoUi } from './ui';

export interface PhotoInfo {
  id: string;
  caption: string;
  takenAt: string;
  width: number;
  height: number;
  /** Number of marks in the vector layer. */
  marks: number;
  /** The photo's own position, when it has one. */
  lat?: number;
  lon?: number;
}

export interface PhotosApi {
  readonly service: PhotoService;
  readonly ui: PhotoUi;
  list(topicGuid: string): PhotoInfo[];
  /** Add one picture file's bytes (processed as any photo: upright, 2048 px, no EXIF) to an issue. */
  add(topicGuid: string, bytes: Uint8Array, o?: { caption?: string; markup?: PhotoShape[]; takenAt?: string }): Promise<IssuePhoto>;
  /** Delete one photo; resolves the function that brings it back, or null when there is no such photo. */
  remove(topicGuid: string, id: string): Promise<(() => Promise<void>) | null>;
  /** The first photo's thumbnail of an issue as an object URL, or null. */
  thumb(topicGuid: string): Promise<string | null>;
  /** The flattened pictures of an issue as JPEG bytes at most `maxSide` px, with captions (the report and the exported pages). */
  pictures(topicGuid: string, maxSide: number): Promise<Array<{ id: string; caption: string; takenAt: string; lat?: number; lon?: number; jpeg: Uint8Array; width: number; height: number }>>;
  /** Photos and bytes held, and the browser's storage estimate. */
  usage(): Promise<{ count: number; bytes: number; origin: { usage: number; quota: number } | null }>;
}
