// What a page sends back and what the endpoint answers (docs/design/register-and-responses.md, sections 4 and 5). Pure: shared by the script in the page
// (page.ts), the endpoint and the commands (tools/xray/responses.mjs). Nothing here is in a page unless `xray responses add` put it there.

import type { UpdateEntry } from '../issues/updates';

export const RESPONSE_FORMAT = 'xray-response/1';
export const PICTURE_FORMAT = 'xray-response-picture/1';

export type SignoffMode = 'none' | 'initials' | 'initials+selfie';
export const SIGNOFFS: readonly SignoffMode[] = ['none', 'initials', 'initials+selfie'];
export const STATEMENT = 'I certify these updates are correct';

export const LIMITS = {
  /** The words of one send. */
  wordsBytes: 64 * 1024,
  /** One picture, as JPEG. */
  pictureBytes: 400 * 1024,
  /** Evidence pictures of one update. */
  photos: 6,
  updates: 500,
  initials: 8,
  evidenceSide: 1024,
  selfieSide: 480,
} as const;

export interface PictureRef { id: string; taken: string; sha256: string; bytes: number }
export type SentUpdate = UpdateEntry & { photos?: PictureRef[] };
export interface Signoff { initials: string; statement: string; selfie?: PictureRef }
export interface Response { format: typeof RESPONSE_FORMAT; id: string; release: string; sent: string; updates: SentUpdate[]; signoff?: Signoff }
export interface PictureMessage { format: typeof PICTURE_FORMAT; response: string; picture: string; data: string }

/** `refused`: the token is not good (always the same words). `invalid`: a good token, but the content is wrong. `later`: try again. */
export type Reply =
  | { ok: true; received: string; /** Pictures that have not come yet. */ missing: string[] }
  | { ok: false; code: 'refused' | 'invalid' | 'later'; message: string };

/** What the script in the page is told. */
export interface PageConfig { release: string; to: string; token: string; signoff: SignoffMode; selfieDays: number }

export const releaseId = (n: number): string => `R-${String(n).padStart(4, '0')}`;
export const RELEASE_RE = /^R-\d{4,8}$/;
export const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
