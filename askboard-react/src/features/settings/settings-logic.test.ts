import { describe, expect, it } from 'vitest';
import {
  changedFields,
  hasChanges,
  openSections,
  searchSettings,
  sectionFor,
  SETTINGS_SECTIONS
} from './settings-logic';

describe('unsaved changes', () => {
  const saved = { timezone: 'UTC', week_start: 0, fiscal_start: 1, currency: 'USD', locale: 'en-US' };

  it('has none while the draft equals what was saved', () => {
    expect(hasChanges(saved, { ...saved })).toBe(false);
    expect(changedFields(saved, { ...saved })).toEqual({});
  });

  it('sends only the fields that changed', () => {
    const draft = { ...saved, currency: 'INR', week_start: 6 };
    expect(hasChanges(saved, draft)).toBe(true);
    expect(changedFields(saved, draft)).toEqual({ currency: 'INR', week_start: 6 });
  });

  it('has none again once a change is put back (Discard)', () => {
    expect(hasChanges(saved, { ...saved, currency: 'INR' })).toBe(true);
    expect(hasChanges(saved, { ...saved, currency: 'USD' })).toBe(false);
  });
});

describe('settings sections and search', () => {
  it('lists the ten sections, General first', () => {
    expect(SETTINGS_SECTIONS).toHaveLength(10);
    expect(SETTINGS_SECTIONS[0]).toMatchObject({ slug: 'general', title: 'General & regional' });
    expect(sectionFor('danger')?.title).toBe('Danger zone');
    expect(sectionFor('currencies')?.title).toBe('Currencies & exchange rates');
    expect(sectionFor('nope')).toBeUndefined();
  });

  it('has no billing or plan section: those addresses show "not available" (plan 12, 3.3)', () => {
    expect(sectionFor('billing')).toBeUndefined();
    expect(sectionFor('plan')).toBeUndefined();
  });

  it('finds a setting by any of its words, in any order', () => {
    expect(searchSettings('timezone').map((entry) => entry.anchor)).toEqual(['setting-timezone']);
    expect(searchSettings('week first').map((entry) => entry.anchor)).toEqual(['setting-week-start']);
    expect(searchSettings('  ')).toEqual([]);
    expect(searchSettings('regional').length).toBeGreaterThan(1);
  });
});

describe('the sections a member can open', () => {
  const holding =
    (...codes: string[]) =>
    (code: string): boolean =>
      codes.includes(code);

  it('opens every section to a member with a settings right', () => {
    expect(openSections(holding('organization.read'))).toEqual(SETTINGS_SECTIONS);
    expect(openSections(holding('organization.manage'))).toEqual(SETTINGS_SECTIONS);
  });

  it('opens only AI connectors to a member who may connect AI clients (their own keys live there)', () => {
    expect(openSections(holding('mcp.execute')).map((section) => section.slug)).toEqual(['mcp']);
    expect(openSections(holding('mcp.manage')).map((section) => section.slug)).toEqual(['mcp']);
  });

  it('opens Team chat to a chat manager, and both sections to a member holding both rights', () => {
    expect(openSections(holding('chat.manage')).map((section) => section.slug)).toEqual(['chat']);
    expect(openSections(holding('chat.manage', 'mcp.execute')).map((section) => section.slug)).toEqual(['mcp', 'chat']);
  });

  it('opens nothing to a member with none of these rights', () => {
    expect(openSections(holding('charts.read', 'insight_ai.use'))).toEqual([]);
  });
});
