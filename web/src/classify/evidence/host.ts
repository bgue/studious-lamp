// The registry of the evidence host: the object that answers "who said what" for the By element card and the conflicts report. The classify
// service registers itself here when a model is set; elementWalk.ts re-exports it for the card. This module has no dependencies, so the
// service and the plugins can both reach it.)
import type { EvidenceHost } from '../evidenceTypes';

let current: EvidenceHost | null = null;

/** Register the host, or null to remove it. Returns the one that was registered before. */
export function setEvidenceHost(h: EvidenceHost | null): EvidenceHost | null {
  const prev = current;
  current = h;
  return prev;
}

export const getEvidenceHost = (): EvidenceHost | null => current;
