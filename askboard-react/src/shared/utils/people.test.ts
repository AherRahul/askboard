import { describe, expect, it } from 'vitest';
import { meetsPasswordRule } from './password';
import { fullName, initials } from './people';

describe('people', () => {
  it('makes initials from the first and last name', () => {
    expect(initials('Rahul', 'Aher')).toBe('RA');
    expect(initials(' asha ', 'rao')).toBe('AR');
    expect(initials('Maya', '')).toBe('M');
    expect(initials('', '')).toBe('?');
  });

  it('joins the full name', () => {
    expect(fullName({ first_name: 'Asha', last_name: 'Rao' })).toBe('Asha Rao');
    expect(fullName({ first_name: 'Asha', last_name: '' })).toBe('Asha');
  });
});

describe('password rule', () => {
  it('needs 12 characters and 3 of the 4 kinds', () => {
    expect(meetsPasswordRule('Correct-Horse-9')).toBe(true);
    expect(meetsPasswordRule('correcthorse9!')).toBe(true);
    expect(meetsPasswordRule('Short-9a')).toBe(false);
    expect(meetsPasswordRule('alllowercaseletters')).toBe(false);
  });
});
