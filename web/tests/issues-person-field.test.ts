// Which property names say a person or a secret (issues/personField.ts): the rule behind what an exported page may show.
import { describe, expect, it } from 'vitest';
import { isPersonKey, isSecretKey, looksLikeEmail, mayShowProp } from '../src/issues/personField';

describe('person keys', () => {
  it.each(['Assignee', 'assigned to', 'Assigned_To', 'Author', 'Owner', 'Reviewer', 'Inspector', 'Created by', 'CreatedBy', 'Modified By', 'Contact', 'Contact name', 'E-mail', 'Email address', 'Phone', 'Telephone', 'Tel', 'Mobile', 'Raised by', 'Responsible', 'Foreman', 'Field.Inspector', 'Zuständig'.replace('ä', 'ae')])('%s names a person', (k) => {
    expect(isPersonKey(k)).toBe(true);
  });
  it.each(['Specialty', 'Crew', 'Area', 'Trade code', 'Priority', 'Due', 'Authority level', 'Authorised work', 'Level', 'Cost', ''])('%s does not', (k) => {
    expect(isPersonKey(k)).toBe(false);
  });
});

describe('secret keys', () => {
  it.each(['Token', 'API key', 'api_key', 'Password', 'Client secret', 'Access Key', 'Bearer', 'Credentials', 'Session ID'])('%s is a secret', (k) => expect(isSecretKey(k)).toBe(true));
  it.each(['Specialty', 'Keyword', 'Author', 'Area'])('%s is not', (k) => expect(isSecretKey(k)).toBe(false));
});

describe('e-mail values', () => {
  it('finds an address on its own or in a text', () => {
    expect(looksLikeEmail('jane@example.com')).toBe(true);
    expect(looksLikeEmail('ask jane@example.com today')).toBe(true);
    expect(looksLikeEmail('level 2 @ gate')).toBe(false);
    expect(looksLikeEmail('Electrical')).toBe(false);
  });
});

describe('mayShowProp', () => {
  const none = (): boolean => false;
  it('keeps an ordinary property, with or without people', () => {
    expect(mayShowProp('Field', 'Specialty', 'Electrical', false, none)).toBe(true);
    expect(mayShowProp('Field', 'Specialty', 'Electrical', true, none)).toBe(true);
  });
  it('leaves a person key and an e-mail value out unless people is on', () => {
    expect(mayShowProp('Field', 'Inspector', 'A. Name', false, none)).toBe(false);
    expect(mayShowProp('Field', 'Inspector', 'A. Name', true, none)).toBe(true);
    expect(mayShowProp('Field', 'Note', 'mail me: a@b.co', false, none)).toBe(false);
    expect(mayShowProp('Field', 'Note', 'mail me: a@b.co', true, none)).toBe(true);
  });
  it('never shows what the template marks private, or a secret, whatever people says', () => {
    expect(mayShowProp('Field', 'Crew', 'x', true, (s, p) => s === 'Field' && p === 'Crew')).toBe(false);
    expect(mayShowProp('Field', 'API key', 'abc', true, none)).toBe(false);
    expect(mayShowProp('Tokens', 'Value', 'abc', true, none)).toBe(false);
  });
});
