// The model name as a person reads it, for titles and file names. The loaded model is named `file:<name>` (plus ` +N more` for several files);
// a title or a file name wants "<name>" without the `file:` prefix and the extension. Pure. Tested in tests/issues-overhead-real.test.ts.

/** `file:dental_clinic.ifc` -> `dental_clinic`; `file:a.ifc +2 more` -> `a +2 more`; `a.ifc, b.ifc` -> `a, b`. A name with neither prefix nor extension is unchanged. */
export function displayModelName(name: string): string {
  return name
    .split(',')
    .map((part) => {
      let s = part.trim().replace(/^file:\s*/i, '');
      const more = /\s+\+\d+\s+more$/i.exec(s);
      const tail = more ? more[0] : '';
      if (more) s = s.slice(0, more.index);
      return `${s.replace(/\.[a-z0-9]{1,5}$/i, '')}${tail}`;
    })
    .join(', ');
}
