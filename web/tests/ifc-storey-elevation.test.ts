// A storey without an Elevation attribute takes its height from its placement (the Z translation of the world matrix, in metres).
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { beforeAll, describe, expect, it } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { createIfcApi, extractIfc } from '../src/model/ifcRaw';

const here = dirname(fileURLToPath(import.meta.url));
let api: IfcAPI;
beforeAll(async () => { api = await createIfcApi({ url: resolve(here, '..', 'node_modules/web-ifc/web-ifc-node.wasm') }); }, 60000);

/** Length unit `unit` (a millimetre file or a metre file); storeys placed at (x, y, z) in file units, no Elevation. */
function ifc(unit: 'MILLI' | 'NONE', storeys: Array<[string, number, number, number]>): string {
  const lines = [
    "ISO-10303-21;", "HEADER;", "FILE_DESCRIPTION(('ViewDefinition[CoordinationView]'),'2;1');", "FILE_NAME('s.ifc','2026-01-01T00:00:00',(''),(''),'x','x','');", "FILE_SCHEMA(('IFC4'));", "ENDSEC;", "DATA;",
    "#1=IFCPROJECT('0aaaaaaaaaaaaaaaaaaaa1',$,'P',$,$,$,$,(#10),#5);",
    unit === 'MILLI' ? "#2=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);" : "#2=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);",
    "#3=IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.);", "#4=IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.);", "#5=IFCUNITASSIGNMENT((#2,#3,#4));",
    "#6=IFCCARTESIANPOINT((0.,0.,0.));", "#7=IFCDIRECTION((0.,0.,1.));", "#8=IFCDIRECTION((1.,0.,0.));", "#9=IFCAXIS2PLACEMENT3D(#6,#7,#8);",
    "#10=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#9,$);",
    "#12=IFCSITE('0aaaaaaaaaaaaaaaaaaaa2',$,'Site',$,$,$,$,$,$,$,$,$,$,$);", "#13=IFCBUILDING('0aaaaaaaaaaaaaaaaaaaa3',$,'B',$,$,$,$,$,$,$,$,$);",
    "#14=IFCRELAGGREGATES('0aaaaaaaaaaaaaaaaaaaa4',$,$,$,#1,(#12));", "#15=IFCRELAGGREGATES('0aaaaaaaaaaaaaaaaaaaa5',$,$,$,#12,(#13));",
  ];
  const ids: string[] = [];
  storeys.forEach(([name, x, y, z], k) => {
    const b = 100 + k * 10;
    lines.push(`#${b}=IFCCARTESIANPOINT((${x}.,${y}.,${z}.));`, `#${b + 1}=IFCAXIS2PLACEMENT3D(#${b},#7,#8);`, `#${b + 2}=IFCLOCALPLACEMENT($,#${b + 1});`,
      `#${b + 3}=IFCBUILDINGSTOREY('0aaaaaaaaaaaaaaaaaa${String(k).padStart(4, '0')}',$,'${name}',$,$,#${b + 2},$,$,.ELEMENT.,$);`);
    ids.push(`#${b + 3}`);
  });
  const u = unit === 'MILLI' ? 1000 : 1;
  lines.push(
    "#11=IFCGEOMETRICREPRESENTATIONSUBCONTEXT('Body','Model',*,*,*,*,#10,$,.MODEL_VIEW.,$);",
    `#60=IFCRECTANGLEPROFILEDEF(.AREA.,$,$,${4 * u}.,${0.2 * u}.);`, "#61=IFCAXIS2PLACEMENT3D(#6,#7,#8);", `#62=IFCEXTRUDEDAREASOLID(#60,#61,#7,${2.8 * u}.);`,
    "#63=IFCSHAPEREPRESENTATION(#11,'Body','SweptSolid',(#62));", "#64=IFCPRODUCTDEFINITIONSHAPE($,$,(#63));",
    "#65=IFCWALL('0aaaaaaaaaaaaaaaaaaaa7',$,'W',$,$,$,#64,$,$);", `#66=IFCRELCONTAINEDINSPATIALSTRUCTURE('0aaaaaaaaaaaaaaaaaaaa8',$,$,$,(#65),${ids[0]});`,
  );
  lines.push(`#90=IFCRELAGGREGATES('0aaaaaaaaaaaaaaaaaaaa6',$,$,$,#13,(${ids.join(',')}));`, "ENDSEC;", "END-ISO-10303-21;");
  return lines.join('\n');
}

describe('storey elevation from the placement', () => {
  const read = (text: string) => extractIfc(api, new TextEncoder().encode(text), 's.ifc');
  it('is the Z translation in metres (a storey also offset in Y and X)', async () => {
    const raw = await read(ifc('NONE', [['L0', 0, 0, 0], ['L1', 7, 40, 3.5]]));
    expect(raw.storeys.map((s) => s.elevation)).toEqual([0, 3.5]);
  });
  it('scales millimetres', async () => {
    const raw = await read(ifc('MILLI', [['L0', 0, 0, 0], ['L1', 7000, 40000, 3500]]));
    expect(raw.storeys.map((s) => s.elevation)).toEqual([0, 3.5]);
  });
});
