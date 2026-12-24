// The compass of a phone: degrees from north that the top of the screen points to. The live map page has the same reading in its own script.

export interface HeadingEvent { alpha?: number | null; absolute?: boolean; webkitCompassHeading?: number; webkitCompassAccuracy?: number }
/** Null when the event does not know north. iPhones give the heading; others an angle that counts the other way, and only an absolute one knows north. */
export function headingOf(e: HeadingEvent, screenAngle = 0): number | null {
  const h = typeof e.webkitCompassHeading === 'number' ? e.webkitCompassHeading : e.absolute === true && typeof e.alpha === 'number' ? 360 - e.alpha : NaN;
  return Number.isFinite(h) && !(typeof e.webkitCompassAccuracy === 'number' && e.webkitCompassAccuracy < 0) ? (((h + screenAngle) % 360) + 360) % 360 : null;
}
export const screenAngle = (): number => screen.orientation?.angle ?? (window as { orientation?: number }).orientation ?? 0;

/**
 * Listen; call it from a tap, because an iPhone asks first (newer Chromium has the question too). It listens also after a no: then an iPhone is silent, and
 * a phone that says no but gives a direction all the same is found out. `answer`: what the phone said, null when it has no such question.
 */
export async function listenHeading(on: (h: number, how: 'heading' | 'absolute', accuracy: number | null) => void): Promise<{ answer: string | null; stop(): void }> {
  const D = (window as { DeviceOrientationEvent?: { requestPermission?: () => Promise<string> } }).DeviceOrientationEvent;
  if (!D) throw new Error('This browser has no compass.');
  let answer: string | null = null;
  if (typeof D.requestPermission === 'function') { try { answer = await D.requestPermission(); } catch (e) { answer = `not asked: ${e instanceof Error ? e.message : 'error'}`; } }
  const f = (e: Event): void => {
    const o = e as Event & HeadingEvent, h = headingOf(o, screenAngle());
    if (h !== null) on(h, typeof o.webkitCompassHeading === 'number' ? 'heading' : 'absolute', typeof o.webkitCompassAccuracy === 'number' ? o.webkitCompassAccuracy : null);
  };
  window.addEventListener('deviceorientationabsolute', f, true);
  window.addEventListener('deviceorientation', f, true);
  return { answer, stop: () => { window.removeEventListener('deviceorientationabsolute', f, true); window.removeEventListener('deviceorientation', f, true); } };
}
