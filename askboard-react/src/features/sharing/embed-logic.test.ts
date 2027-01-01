import { describe, expect, it } from 'vitest';
import {
  matchesSite,
  normalizeOrigin,
  readViewerToken,
  renewedToken,
  tokenExpiry,
  trustedParent,
  withViewerToken
} from './embed-logic';

const b64 = (value: object): string => btoa(JSON.stringify(value)).replace(/=+$/, '');
const TOKEN = `${b64({ alg: 'HS256' })}.${b64({ rows: { store_id: 42 }, exp: 1_900_000_000 })}.c2ln`;

describe('the viewer token in the address', () => {
  it('reads #viewer= and ignores anything that isn’t a JWT', () => {
    expect(readViewerToken(`#viewer=${TOKEN}`)).toBe(TOKEN);
    expect(readViewerToken(`#x=1&viewer=${TOKEN}`)).toBe(TOKEN);
    expect(readViewerToken('#viewer=nope')).toBeNull();
    expect(readViewerToken('')).toBeNull();
  });

  it('swaps in a renewed token', () => {
    expect(withViewerToken('#viewer=a.b.c&x=1', 'd.e.f')).toBe('#viewer=d.e.f&x=1');
  });

  it('reads exp without checking the signature', () => {
    expect(tokenExpiry(TOKEN)).toBe(1_900_000_000_000);
    expect(tokenExpiry('a.b.c')).toBeNull();
  });
});

describe('trusted sites', () => {
  it('writes origins one way', () => {
    expect(normalizeOrigin('HTTPS://WWW.Example.com:443/')).toBe('https://www.example.com');
    expect(normalizeOrigin('http://localhost:4100')).toBe('http://localhost:4100');
    expect(normalizeOrigin('https://example.com/page')).toBeNull();
  });

  it('matches wildcards on subdomains only', () => {
    expect(matchesSite('https://shop.example.org', 'https://*.example.org')).toBe(true);
    expect(matchesSite('https://example.org', 'https://*.example.org')).toBe(false);
    expect(matchesSite('https://evil-example.org', 'https://*.example.org')).toBe(false);
    expect(matchesSite('http://localhost:4100', 'http://localhost:4100')).toBe(true);
    expect(matchesSite('http://localhost:4200', 'http://localhost:4100')).toBe(false);
  });

  it('finds the parent from the ancestors, else the referrer, and only when trusted', () => {
    const sites = ['http://localhost:4100'];
    expect(trustedParent(['http://localhost:4100'], '', sites)).toBe('http://localhost:4100');
    expect(trustedParent([], 'http://localhost:4100/page.html?x=1', sites)).toBe('http://localhost:4100');
    expect(trustedParent(['http://localhost:4200'], '', sites)).toBeNull();
    expect(trustedParent([], '', sites)).toBeNull();
  });

  it('accepts a renewal only from a trusted site and in the right shape', () => {
    const sites = ['http://localhost:4100'];
    expect(renewedToken('http://localhost:4100', { type: 'dataviz:viewer', token: TOKEN }, sites)).toBe(TOKEN);
    expect(renewedToken('http://localhost:4200', { type: 'dataviz:viewer', token: TOKEN }, sites)).toBeNull();
    expect(renewedToken('http://localhost:4100', { type: 'other', token: TOKEN }, sites)).toBeNull();
    expect(renewedToken('http://localhost:4100', { type: 'dataviz:viewer', token: 'x' }, sites)).toBeNull();
  });
});
