// The one sha256 of the code base lives in src/ledger/sha256.ts (plain JavaScript, no DOM, no node:crypto, same answer in the browser and in
// Node). This file keeps the names the configuration core has always used.

import { sha256HexSync } from '../ledger/sha256';

/** Lower-case hex sha256 of the UTF-8 bytes of a string. */
export const sha256Hex = (text: string): string => sha256HexSync(text);

/** sha256 of bytes, as 32 bytes. */
export function sha256Bytes(data: Uint8Array): Uint8Array {
  const hex = sha256HexSync(data);
  return Uint8Array.from({ length: 32 }, (_, i) => parseInt(hex.slice(i * 2, i * 2 + 2), 16));
}
