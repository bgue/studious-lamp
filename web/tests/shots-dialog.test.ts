// @vitest-environment node
// The fields the Edit shot and Take still forms show (src/shots/editDialog.ts); the dialog itself is driven by bench/smoke-shots.mjs.
import { describe, expect, it } from 'vitest';
import { formFields } from '../src/shots/editDialog';
import { shotRegistry } from '../src/shots/registry';

describe('shot dialog fields', () => {
  it('edit shows the name, the angles, the caption, the content text and the output, not the raw pose', () => {
    const f = formFields('edit');
    expect(f.slice(0, 6)).toEqual(['name', 'camera.azimuth', 'camera.elevation', 'camera.roll', 'camera.distance', 'camera.lens']);
    for (const p of ['caption.title', 'tags', 'notes', 'fourdDate', 'output.width', 'output.hud']) expect(f, p).toContain(p);
    for (const p of ['camera.position', 'camera.up', 'selection', 'visibility.ids']) expect(f, p).not.toContain(p);
  });
  it('still shows only the caption and the output', () => {
    expect(formFields('still').every((p) => p.startsWith('caption.') || p.startsWith('output.'))).toBe(true);
    expect(formFields('still')).toContain('output.format');
  });
  it('every shown field is in the registry', () => {
    for (const p of formFields('edit')) expect(shotRegistry.get(p), p).toBeDefined();
  });
});
