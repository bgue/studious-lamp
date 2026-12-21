// The text escapes for markup. They differ on purpose, so each keeps its own name; none of them is a substitute for another.
//   escText  `&` `<` `>`            character data in XML or HTML (not safe in an attribute value).
//   escAttr  `&` `<` `>` `"`        character data or a double-quoted attribute value.
//   escXml   escAttr, after dropping the control characters XML 1.0 cannot hold.
// (src/bcf/xml.ts keeps its own `esc`, which also drops lone surrogates.) Pure.

export const escText = (s: string): string => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export const escAttr = (s: string): string => escText(s).replace(/"/g, '&quot;');

export const escXml = (s: string): string =>
  // eslint-disable-next-line no-control-regex
  escAttr(s.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F￾￿]/g, ''));
