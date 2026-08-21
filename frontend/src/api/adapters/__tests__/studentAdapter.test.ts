import { describe, it, expect } from 'vitest';
import {
  optionalString,
  optionalNumber,
  optionalBoolean,
  optionalStringArray,
} from '../utils';

describe('Adapter Null-Coercion Utility Primitives', () => {
  it('coerces optional strings safely', () => {
    expect(optionalString({ name: 'hello' }, 'name')).toBe('hello');
    expect(optionalString({ name: null }, 'name')).toBeUndefined();
    expect(optionalString({}, 'name')).toBeUndefined();
  });

  it('coerces optional numbers safely', () => {
    expect(optionalNumber({ score: 85.5 }, 'score')).toBe(85.5);
    expect(optionalNumber({ score: '75' }, 'score')).toBe(75);
    expect(optionalNumber({ score: null }, 'score')).toBeUndefined();
  });

  it('coerces optional booleans safely', () => {
    expect(optionalBoolean({ active: true }, 'active')).toBe(true);
    expect(optionalBoolean({ active: false }, 'active')).toBe(false);
    expect(optionalBoolean({ active: null }, 'active')).toBeUndefined();
  });

  it('coerces optional string arrays safely', () => {
    expect(optionalStringArray({ tags: ['a', 'b'] }, 'tags')).toEqual(['a', 'b']);
    expect(optionalStringArray({ tags: null }, 'tags')).toEqual([]);
    expect(optionalStringArray({}, 'tags')).toEqual([]);
  });
});
