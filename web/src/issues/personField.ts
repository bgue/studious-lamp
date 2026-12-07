// Which property names say a person, and which say a secret. One small shared helper for what an exported page may show:
//   - `isPersonKey`: a key such as "Assigned to", "Inspector", "Created by", "E-mail" holds a person's name or contact; the HTML export
//     leaves its value out unless the export opted in to people (OverheadData.people).
//   - `isSecretKey`: a key such as "API key", "Token", "Password" never leaves the viewer, opt-in or not.
//   - `looksLikeEmail`: a value that is an e-mail address counts as a person's detail whatever its key.
// The template's own rule (`isPrivateProp`: private: true, or kind person) stays the first rule; these words catch the properties that came
// without a template (imported lists). Matching is on the key with case, spaces and punctuation taken away, so "Created_By" = "created by".
// Tested in tests/issues-person-field.test.ts.

import { PERSON_SYNONYMS } from './importMap';

/** Words (letters and digits only, lower case) that, inside a key, name a person or a way to reach one. */
export const PERSON_WORDS: readonly string[] = [
  ...PERSON_SYNONYMS,
  'assigned', 'assignee', 'author', 'owner', 'reviewer', 'reviewedby', 'approver', 'approvedby', 'inspector', 'inspectedby', 'checkedby',
  'createdby', 'modifiedby', 'changedby', 'updatedby', 'signedby', 'signedoffby', 'closedby', 'resolvedby', 'contact', 'email', 'mail',
  'phone', 'telephone', 'mobile', 'cellphone', 'supervisor', 'foreman', 'person', 'reporter',
].map((w) => w.replace(/[^a-z0-9]/g, ''));

/** Words that name a credential. */
export const SECRET_WORDS: readonly string[] = ['token', 'apikey', 'secret', 'password', 'passwd', 'passcode', 'credential', 'bearer', 'privatekey', 'accesskey', 'secretkey', 'authkey', 'sessionid', 'cookie'];

const squash = (s: string): string => s.toLowerCase().replace(/[^a-z0-9]/g, '');

/** Does this property key (a bare name, or `Set.Prop`) name a person? */
export function isPersonKey(key: string): boolean {
  // "authority" and "authorised" are not a person
  const k = squash(key).replace(/authori/g, '');
  if (!k) return false;
  if (k === 'tel') return true;
  return PERSON_WORDS.some((w) => w && k.includes(w));
}

/** Does this property key name a token, key or password? */
export function isSecretKey(key: string): boolean {
  const k = squash(key);
  return !!k && SECRET_WORDS.some((w) => k.includes(w));
}

/** An e-mail address on its own, or one inside a text. */
export function looksLikeEmail(value: string): boolean {
  return /[^\s@]+@[^\s@]+\.[^\s@]+/.test(value);
}

/**
 * May this property go to an exported page? `isPrivate` is the template's rule for `set` and `prop`; `people` is the export's opt-in.
 * A secret never goes; a person's key and an e-mail value go only with `people`.
 */
export function mayShowProp(set: string, prop: string, value: unknown, people: boolean, isPrivate: (set: string, prop: string) => boolean): boolean {
  if (isPrivate(set, prop)) return false;
  if (isSecretKey(prop) || isSecretKey(set)) return false;
  if (!people && (isPersonKey(prop) || (typeof value === 'string' && looksLikeEmail(value)))) return false;
  return true;
}
