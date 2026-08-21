import { describe, it, expect } from 'vitest';
import {
  optionalString,
  optionalNumber,
  optionalBoolean,
  optionalStringArray,
} from '../utils';

describe('Adapter Null-Coercion Utility Primitives', () => {
  it('coerces optional strings safely', () => {
    expect(optionalString('hello')).toBe('hello');
    expect(optionalString(null)).toBeUndefined();
    expect(optionalString(undefined)).toBeUndefined();
    expect(optionalString(123)).toBe('123');
  });

  it('coerces optional numbers safely', () => {
    expect(optionalNumber(85.5)).toBe(85.5);
    expect(optionalNumber('75')).toBe(75);
    expect(optionalNumber(null)).toBeUndefined();
    expect(optionalNumber(NaN)).toBeUndefined();
  });

  it('coerces optional booleans safely', () => {
    expect(optionalBoolean(true)).toBe(true);
    expect(optionalBoolean(false)).toBe(false);
    expect(optionalBoolean('true')).toBe(true);
    expect(optionalBoolean(null)).toBeUndefined();
  });

  it('coerces optional string arrays safely', () => {
    expect(optionalStringArray(['a', 'b'])).toEqual(['a', 'b']);
    expect(optionalStringArray(null)).toEqual([]);
    expect(optionalStringArray(undefined)).toEqual([]);
  });
});
