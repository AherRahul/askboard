import { describe, expect, it } from 'vitest';
import {
  cronToForm,
  daysOf,
  DEFAULT_FORM,
  formatRun,
  formToCron,
  hasTime,
  IScheduleForm,
  nextLine,
  REPEAT_OPTIONS,
  timeZones,
  zoneLabel
} from './schedule-logic';

const form = (patch: Partial<IScheduleForm>): IScheduleForm => ({ ...DEFAULT_FORM, ...patch });

describe('the Repeats options', () => {
  it('are listed shortest interval first, with a hyphen in Mon-Fri', () => {
    expect(REPEAT_OPTIONS.map((o) => o.label)).toEqual([
      'Every few minutes',
      'Hourly',
      'Daily',
      'Weekdays (Mon-Fri)',
      'Weekly',
      'Monthly',
      'Custom (cron)'
    ]);
  });

  it('hide the Time field when the schedule runs within the hour', () => {
    expect(hasTime('minutes')).toBe(false);
    expect(hasTime('hourly')).toBe(false);
    expect(hasTime('custom')).toBe(false);
    expect(hasTime('daily')).toBe(true);
    expect(hasTime('monthly')).toBe(true);
  });
});

describe('formToCron', () => {
  it('writes each Repeats option as a cron', () => {
    expect(formToCron(form({ repeat: 'minutes', interval: 15 }))).toBe('*/15 * * * *');
    expect(formToCron(form({ repeat: 'hourly', minute: 30 }))).toBe('30 * * * *');
    expect(formToCron(form({ repeat: 'daily', time: '09:00' }))).toBe('0 9 * * *');
    expect(formToCron(form({ repeat: 'weekdays', time: '08:30' }))).toBe('30 8 * * 1-5');
    expect(formToCron(form({ repeat: 'weekly', time: '18:05', days: [5, 1, 3] }))).toBe('5 18 * * 1,3,5');
    expect(formToCron(form({ repeat: 'monthly', time: '07:00', dayOfMonth: 15 }))).toBe('0 7 15 * *');
    expect(formToCron(form({ repeat: 'monthly', time: '23:59', dayOfMonth: 'last' }))).toBe('59 23 L * *');
  });

  it('keeps Sunday as 0 and never writes a weekly schedule with no day', () => {
    expect(formToCron(form({ repeat: 'weekly', days: [0, 6] }))).toBe('0 9 * * 0,6');
    expect(formToCron(form({ repeat: 'weekly', days: [] }))).toBe('0 9 * * 1');
  });

  it('sends Custom as typed, trimmed (a cron or a phrase the server reads)', () => {
    expect(formToCron(form({ repeat: 'custom', custom: '  every monday at 8:30 ' }))).toBe('every monday at 8:30');
  });

  it('falls back to 09:00 for a time it cannot read', () => {
    expect(formToCron(form({ repeat: 'daily', time: '' }))).toBe('0 9 * * *');
  });
});

describe('cronToForm', () => {
  it('opens a saved cron on the option that writes it', () => {
    expect(cronToForm('*/10 * * * *')).toMatchObject({ repeat: 'minutes', interval: 10 });
    expect(cronToForm('45 * * * *')).toMatchObject({ repeat: 'hourly', minute: 45 });
    expect(cronToForm('0 9 * * *')).toMatchObject({ repeat: 'daily', time: '09:00' });
    expect(cronToForm('30 8 * * 1-5')).toMatchObject({ repeat: 'weekdays', time: '08:30' });
    expect(cronToForm('30 8 * * 1,2,3,4,5')).toMatchObject({ repeat: 'weekdays' });
    expect(cronToForm('0 9 * * 1,3,5')).toMatchObject({ repeat: 'weekly', days: [1, 3, 5] });
    expect(cronToForm('0 9 * * 7')).toMatchObject({ repeat: 'weekly', days: [0] });
    expect(cronToForm('0 6 1 * *')).toMatchObject({ repeat: 'monthly', dayOfMonth: 1, time: '06:00' });
    expect(cronToForm('0 6 L * *')).toMatchObject({ repeat: 'monthly', dayOfMonth: 'last' });
  });

  it('round-trips every option', () => {
    for (const cron of [
      '*/5 * * * *',
      '0 * * * *',
      '15 14 * * *',
      '0 7 * * 1-5',
      '0 9 * * 0,6',
      '30 6 28 * *',
      '0 0 L * *'
    ]) {
      expect(formToCron(cronToForm(cron))).toBe(cron);
    }
  });

  it('opens anything the controls cannot show as Custom, with the cron typed in', () => {
    for (const cron of [
      '*/7 * * * *',
      '7 * * * *',
      '0 9 1,15 * *',
      '0 9 30 * *',
      '0 9 * 1 *',
      '0 9-17 * * *',
      '0 9 1 * 1'
    ]) {
      expect(cronToForm(cron)).toMatchObject({ repeat: 'custom', custom: cron });
    }
    expect(cronToForm('every monday at 8:30')).toMatchObject({ repeat: 'custom', custom: 'every monday at 8:30' });
    expect(cronToForm('')).toMatchObject({ repeat: 'custom', custom: '' });
  });
});

describe('daysOf', () => {
  it('reads lists and ranges, with 7 as Sunday', () => {
    expect(daysOf('1-5')).toEqual([1, 2, 3, 4, 5]);
    expect(daysOf('5,1,7')).toEqual([0, 1, 5]);
    expect(daysOf('0-6')).toEqual([0, 1, 2, 3, 4, 5, 6]);
  });

  it('refuses steps, names and backwards ranges', () => {
    expect(daysOf('*/2')).toBeNull();
    expect(daysOf('MON')).toBeNull();
    expect(daysOf('5-1')).toBeNull();
    expect(daysOf('8')).toBeNull();
  });
});

describe('time zones', () => {
  it('show an underscore as a space', () => {
    expect(zoneLabel('America/New_York')).toBe('America/New York');
    expect(zoneLabel('America/Argentina/Buenos_Aires')).toBe('America/Argentina/Buenos Aires');
  });

  it('list every zone once, sorted, including a zone in use the browser names differently', () => {
    const zones = timeZones(['Asia/Calcutta', 'UTC']);
    expect(zones).toContain('UTC');
    expect(zones).toContain('Asia/Calcutta');
    expect(new Set(zones).size).toBe(zones.length);
    expect([...zones].sort((a, b) => a.localeCompare(b))).toEqual(zones);
  });
});

describe('the preview box', () => {
  // Whether a comma follows the weekday ("Tue, 22 Dec" in Node, "Tue 22 Dec" in Chrome) depends on the CLDR
  // version, so these allow either.
  it('shows each run on the schedule zone’s clock, in the given locale', () => {
    expect(formatRun('2026-12-22T09:00:00+05:30', 'Asia/Kolkata', 'en-GB')).toMatch(/^Tue,? 22 Dec, 09:00$/);
    // The same instant read in New York is the evening before.
    expect(formatRun('2026-12-22T09:00:00+05:30', 'America/New_York', 'en-GB')).toMatch(/^Mon,? 21 Dec, 22:30$/);
  });

  it('joins the next runs with a middle dot', () => {
    const runs = ['2027-01-04T08:30:00+05:30', '2027-01-05T08:30:00+05:30', '2027-01-06T08:30:00+05:30'];
    expect(nextLine(runs, 'Asia/Kolkata', 'en-GB')).toMatch(
      /^Next: Mon,? 4 Jan, 08:30 · Tue,? 5 Jan, 08:30 · Wed,? 6 Jan, 08:30$/
    );
  });

  it('leaves a value it cannot read as it is, and survives an unknown zone', () => {
    expect(formatRun('soon', 'UTC', 'en-GB')).toBe('soon');
    expect(formatRun('2026-12-22T09:00:00Z', 'Nowhere/Land', 'en-GB')).toMatch(/22 Dec/);
  });
});
