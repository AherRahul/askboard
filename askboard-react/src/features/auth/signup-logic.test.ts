import { describe, expect, it } from 'vitest';
import { DEFAULT_COUNTRY, searchCountries, toE164 } from './countries';
import { ADDRESS_HELP, ADDRESS_TAKEN, addressPreview, formatCountdown, resendLabel, secondsUntil, signupFieldName } from './signup-logic';

describe('addressPreview', () => {
  it('shows the hint before anything is typed', () => {
    expect(addressPreview('', null)).toEqual({ kind: 'hint', text: ADDRESS_HELP });
    expect(addressPreview('   ', { address: 'x.localhost:5173', available: true })).toEqual({ kind: 'hint', text: ADDRESS_HELP });
  });

  it('keeps the hint while the first answer is on its way', () => {
    expect(addressPreview('Acme', null)).toEqual({ kind: 'hint', text: ADDRESS_HELP });
  });

  it('shows the address the team signs in at', () => {
    expect(addressPreview('acme marketing 2', { address: 'acme-marketing-2.localhost:5173', available: true })).toEqual({
      kind: 'address',
      lead: 'Team sign-in address: ',
      address: 'acme-marketing-2.localhost:5173'
    });
  });

  it('says when the name is taken or unusable', () => {
    expect(addressPreview('acme', { address: 'acme.localhost:5173', available: false })).toEqual({ kind: 'problem', text: ADDRESS_TAKEN });
    expect(addressPreview('!!', null, 'Use at least one letter or number.')).toEqual({ kind: 'problem', text: 'Use at least one letter or number.' });
  });
});

describe('code timers', () => {
  it('formats the countdown as m:ss', () => {
    expect(formatCountdown(600)).toBe('10:00');
    expect(formatCountdown(593)).toBe('9:53');
    expect(formatCountdown(5)).toBe('0:05');
    expect(formatCountdown(-3)).toBe('0:00');
  });

  it('counts whole seconds to a time, never below zero', () => {
    const now = Date.parse('2026-12-22T10:00:00Z');
    expect(secondsUntil('2026-12-22T10:00:53Z', now)).toBe(53);
    expect(secondsUntil('2026-12-22T10:00:52.200Z', now)).toBe(53);
    expect(secondsUntil('2026-12-22T09:59:00Z', now)).toBe(0);
  });

  it('labels Resend with the wait, then without', () => {
    expect(resendLabel(53)).toBe('Resend code (53s)');
    expect(resendLabel(0)).toBe('Resend code');
  });
});

describe('sign-up fields and numbers', () => {
  it("maps the server's field names to the form's", () => {
    expect(signupFieldName('user.email')).toBe('email');
    expect(signupFieldName('user.mobile_number')).toBe('mobile_number');
    expect(signupFieldName('organization.name')).toBe('workspace');
  });

  it('defaults to India and builds E.164 numbers', () => {
    expect(DEFAULT_COUNTRY).toMatchObject({ code: 'in', dial: '91' });
    expect(toE164(DEFAULT_COUNTRY, '98765 43210')).toBe('+919876543210');
    expect(toE164(DEFAULT_COUNTRY, '098765-43210')).toBe('+919876543210');
    expect(toE164(DEFAULT_COUNTRY, '  ')).toBe('');
  });

  it('finds countries by name, code or calling code', () => {
    expect(searchCountries('kingdom').map((country) => country.code)).toEqual(['gb']);
    expect(searchCountries('+44').map((country) => country.code)).toContain('gb');
    expect(searchCountries('in').length).toBeGreaterThan(1);
  });
});
