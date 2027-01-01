import { describe, expect, it } from 'vitest';
import {
  BAD_DOMAIN,
  cleanDomain,
  domainProblem,
  domainsText,
  DUPLICATE_DOMAIN,
  fieldsFromServer,
  hasSecurityChanges,
  parseDomains,
  securityChanges,
  securityDraftFrom,
  securityProblems,
  TOO_MANY_DOMAINS
} from './security-logic';

const row = (key: string, value: string | null) => ({ key, value, is_secret: false, is_set: false, is_default: true });

const rows = [
  row('two_step_required', 'false'),
  row('allowed_invite_domains', '[]'),
  row('require_email_verification', 'true'),
  row('min_password_length', '12'),
  row('idle_timeout_minutes', '10080'),
  row('query_timeout_seconds', '30')
];

describe('the draft', () => {
  it('starts from the settings and the policy, with the defaults when nothing is stored', () => {
    expect(securityDraftFrom(rows, { required: false })).toEqual({
      required: false,
      domains: [],
      requireEmail: true,
      minPassword: '12',
      idleMinutes: '10080'
    });
    expect(securityDraftFrom([], { required: true })).toEqual({
      required: true,
      domains: [],
      requireEmail: true,
      minPassword: '12',
      idleMinutes: '10080'
    });
    const stored = securityDraftFrom(
      [row('allowed_invite_domains', '["acme-retail.com"]'), row('require_email_verification', 'false')],
      { required: false }
    );
    expect(stored.domains).toEqual(['acme-retail.com']);
    expect(stored.requireEmail).toBe(false);
  });

  it('sends only what changed, the switch on its own', () => {
    const saved = securityDraftFrom(rows, { required: false });
    expect(hasSecurityChanges(saved, { ...saved })).toBe(false);
    const draft = { ...saved, domains: ['acme-retail.com'], minPassword: ' 16 ', required: true };
    expect(securityChanges(saved, draft)).toEqual({
      settings: [
        { key: 'allowed_invite_domains', value: '["acme-retail.com"]' },
        { key: 'min_password_length', value: '16' }
      ],
      required: true
    });
    expect(securityChanges(saved, { ...saved, requireEmail: false, idleMinutes: '30' })).toEqual({
      settings: [
        { key: 'require_email_verification', value: 'false' },
        { key: 'idle_timeout_minutes', value: '30' }
      ]
    });
  });

  it('checks the number ranges like the server', () => {
    const saved = securityDraftFrom(rows, { required: false });
    expect(securityProblems(saved)).toEqual({});
    expect(securityProblems({ ...saved, minPassword: '8', idleMinutes: '50000' })).toEqual({
      minPassword: 'Use a value from 12 to 128.',
      idleMinutes: 'Use a value from 5 to 43,200.'
    });
    expect(securityProblems({ ...saved, minPassword: '12.5', idleMinutes: '' })).toEqual({
      minPassword: 'Enter a whole number.',
      idleMinutes: 'Enter a whole number.'
    });
  });

  it('maps the server field errors by setting key', () => {
    expect(fieldsFromServer({ allowed_invite_domains: BAD_DOMAIN, other: 'x' })).toEqual({ domains: BAD_DOMAIN });
  });
});

describe('allowed invite domains', () => {
  it('cleans what people type', () => {
    expect(cleanDomain(' @Acme-Retail.com ')).toBe('acme-retail.com');
  });

  it('accepts domains and refuses the rest', () => {
    expect(domainProblem('acme-retail.com', [])).toBeUndefined();
    expect(domainProblem('mail.partner.co.uk', [])).toBeUndefined();
    expect(domainProblem('acme', [])).toBe(BAD_DOMAIN);
    expect(domainProblem('acme..com', [])).toBe(BAD_DOMAIN);
    expect(domainProblem('-acme.com', [])).toBe(BAD_DOMAIN);
    expect(domainProblem('jane@acme.com', [])).toBe(BAD_DOMAIN);
    expect(domainProblem('acme.com', ['acme.com'])).toBe(DUPLICATE_DOMAIN);
    expect(
      domainProblem(
        'new.com',
        Array.from({ length: 50 }, (_, n) => `d${n}.com`)
      )
    ).toBe(TOO_MANY_DOMAINS);
  });

  it('reads and writes the comma-separated list', () => {
    expect(domainsText(['acme-retail.com', 'partner.com'])).toBe('acme-retail.com, partner.com');
    expect(parseDomains('acme-retail.com, @Partner.com\nthird.io')).toEqual({
      domains: ['acme-retail.com', 'partner.com', 'third.io']
    });
    expect(parseDomains(' , ')).toEqual({ domains: [] });
    expect(parseDomains('acme.com, nope')).toEqual({ domains: ['acme.com'], problem: BAD_DOMAIN });
    expect(parseDomains('acme.com acme.com')).toEqual({ domains: ['acme.com'], problem: DUPLICATE_DOMAIN });
  });
});
