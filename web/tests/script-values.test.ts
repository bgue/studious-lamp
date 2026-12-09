// Pure helpers of src/anim/script/values.ts for lists and records.
import { describe, expect, it } from 'vitest';
import { FnError, LIST_LIMITS, callList, checkLimits, jsonOfVal, placeOf, renderJson, resultVal, showVal, sameVal, sortList, valOf, type Val } from '../src/anim/script/values';

const rec = (o: Record<string, Val>): Val => new Map(Object.entries(o));

describe('values: conversion', () => {
  it('valOf and jsonOfVal round-trip JSON', () => {
    const j = { a: [1, 'x', true], b: { c: 2 } };
    expect(jsonOfVal(valOf(j))).toEqual(j);
  });
  it('shows lists and records as text', () => {
    expect(showVal([1, 'two', [3]])).toBe('[1, two, [3]]');
    expect(showVal(rec({ status: 'Closed', n: 2 }))).toBe('{status: Closed, n: 2}');
  });
  it('a marked operator result renders as renderJson does', () => {
    const j = { id: 'a', tags: ['x', 'y'] };
    expect(showVal(resultVal(j))).toBe(renderJson(j));
  });
  it('compares values by content, texts without regard to case', () => {
    expect(sameVal([1, 'A'], [1, 'a'])).toBe(true);
    expect(sameVal(rec({ a: 1 }), rec({ a: 2 }))).toBe(false);
  });
});

describe('values: places and limits', () => {
  it('counts from 1 and from the end', () => {
    expect(placeOf(1, 3)).toBe(0);
    expect(placeOf(-1, 3)).toBe(2);
    expect(placeOf(4, 3)).toBeNull();
    expect(placeOf(0, 3)).toBeNull();
  });
  it('refuses a list that is too long or too deep', () => {
    expect(() => checkLimits(Array.from({ length: LIST_LIMITS.items + 1 }, () => 1))).toThrow(FnError);
    let v: Val = [];
    for (let i = 0; i < LIST_LIMITS.depth + 1; i++) v = [v];
    expect(() => checkLimits(v)).toThrow(/nested at most 16/);
  });
});

describe('values: sort and functions', () => {
  it('sorts texts naturally, numbers as numbers, records by a field', () => {
    expect(sortList(['b', 'a10', 'a2'], {})).toEqual(['a2', 'a10', 'b']);
    expect(sortList([10, 9, 100], { numeric: true, descending: true })).toEqual([100, 10, 9]);
    const rows = [rec({ n: 'b' }), rec({ n: 'a' })];
    expect(sortList(rows, { by: 'n' }).map((r) => (r as Map<string, Val>).get('n'))).toEqual(['a', 'b']);
  });
  it('says so when a sort by an unknown field or a non-number is asked', () => {
    expect(() => sortList([rec({ n: 1 })], { by: 'm' })).toThrow(/m/);
    expect(() => sortList(['x'], { numeric: true })).toThrow(/not a number/);
  });
  it('list functions', () => {
    expect(callList('unique', [[1, 1, 'a', 'A']])).toEqual([1, 'a']);
    expect(callList('reverse', [[1, 2, 3]])).toEqual([3, 2, 1]);
    expect(callList('join', [[1, 2], '-'])).toBe('1-2');
    expect(callList('split', ['a,b', ','])).toEqual(['a', 'b']);
    expect(callList('sum', [[1, 2, 3]])).toBe(6);
    expect(jsonOfVal(callList('fromJson', ['{"a": [1]}']))).toEqual({ a: [1] });
    expect(callList('json', [rec({ a: 1 })])).toBe('{"a":1}');
  });
});
