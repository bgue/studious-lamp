// A unit prefix applies to the base unit (IFC IfcSIUnit): MILLI SQUARE_METRE is a square millimetre (1e-6 m2), MILLI CUBIC_METRE a cubic
// millimetre (1e-9 m3). The 24-property record (model/ifcRaw.ts) and the full property index (fullprops/read.ts) must agree.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { beforeAll, describe, expect, it } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { createIfcApi, extractIfc } from '../src/model/ifcRaw';
import { propsByGuid, readProps } from '../src/fullprops/read';
import { fxIfc } from './ifcsave-helpers';

const wasm = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'node_modules/web-ifc/web-ifc-node.wasm');
const text = readFileSync(fxIfc('props-mm.ifc'), 'utf8')
  .replace("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)", "IFCSIUNIT(*,.AREAUNIT.,.MILLI.,.SQUARE_METRE.)")
  .replace("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)", "IFCSIUNIT(*,.VOLUMEUNIT.,.MILLI.,.CUBIC_METRE.)")
  .replace("'NetSideArea',$,$,12.34567891,$", "'NetSideArea',$,$,12345678.91,$")
  .replace("'NetVolume',$,$,0.987654321,$", "'NetVolume',$,$,987654321.,$");
const bytes = new TextEncoder().encode(text);

let api: IfcAPI;
beforeAll(async () => { api = await createIfcApi({ url: wasm }); }, 60000);

describe('unit prefixes of areas and volumes', () => {
  it('the full index reads mm2 and mm3 as m2 and m3', () => {
    expect(text).toContain('.MILLI.,.SQUARE_METRE.');
    const p = propsByGuid(readProps(bytes, 'p.ifc'), '2O2Fr$t4X7Zf8NOew3FLOH')!;
    expect(p['Qto_WallBaseQuantities.NetSideArea']!.value as number).toBeCloseTo(12.34567891, 6);
    expect(p['Qto_WallBaseQuantities.NetVolume']!.value as number).toBeCloseTo(0.987654321, 6);
  });
  it('the record (the browser reader) agrees: a slab with GrossArea in mm2', async () => {
    const slab = readFileSync(fxIfc('ports-ifc4.ifc'), 'utf8')
      .replace('IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)', 'IFCSIUNIT(*,.AREAUNIT.,.MILLI.,.SQUARE_METRE.)')
      .replace("IFCQUANTITYAREA('GrossArea',$,$,30.,$)", "IFCQUANTITYAREA('GrossArea',$,$,30000000.,$)");
    expect(slab).toContain('.MILLI.,.SQUARE_METRE.');
    expect(slab).toContain('30000000.');
    const b = new TextEncoder().encode(slab);
    const raw = await extractIfc(api, b, 's.ifc');
    const el = raw.elements.find((e) => e.globalId === '1X4EbekO5Eov278ak5JAAs')!;
    expect(el.props?.['BaseQuantities.GrossArea']).toBe(30);
    expect(propsByGuid(readProps(b, 's.ifc'), '1X4EbekO5Eov278ak5JAAs')!['BaseQuantities.GrossArea']!.value).toBe(30);
  });
});
