import { describe, expect, it } from 'vitest';
import { isAppPath, parseHost } from './hosts';

describe('parseHost', () => {
  it('tells the three kinds of host apart', () => {
    expect(parseHost('localhost')).toEqual({ kind: 'site', slug: null });
    expect(parseHost('app.localhost')).toEqual({ kind: 'root', slug: null });
    expect(parseHost('acme-marketing-2.localhost')).toEqual({ kind: 'workspace', slug: 'acme-marketing-2' });
    expect(parseHost('Bluebird-Traders.LOCALHOST')).toEqual({ kind: 'workspace', slug: 'bluebird-traders' });
  });

  it('refuses nested or malformed labels', () => {
    expect(parseHost('a.b.localhost').kind).toBe('site');
    expect(parseHost('-bad.localhost').kind).toBe('site');
  });
});

describe('isAppPath', () => {
  it('allows only same-host paths inside the app', () => {
    expect(isAppPath('/app')).toBe(true);
    expect(isAppPath('/app/settings/general')).toBe(true);
    expect(isAppPath('/app?x=1')).toBe(true);
    expect(isAppPath('/apple')).toBe(false);
    expect(isAppPath('//evil.example/app')).toBe(false);
    expect(isAppPath('/app//evil.example')).toBe(false);
    expect(isAppPath('https://evil.example/app')).toBe(false);
    expect(isAppPath(null)).toBe(false);
  });
});
