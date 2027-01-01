import { describe, expect, it } from 'vitest';
import {
  formatWhen,
  keysChanges,
  keysProblems,
  masterKeyCard,
  providerOptions,
  rotatedMessage,
  statusCard
} from './keys-logic';

const SAVED = { provider: 'application', rotation_days: '90', key_id: 'org-14-primary' };

describe('the settings form', () => {
  it('lists every provider but lets only Application Key be picked', () => {
    const options = providerOptions();
    expect(options).toHaveLength(5);
    expect(options[0]).toEqual({ value: 'application', label: 'Application Key', disabled: false });
    expect(options.slice(1).every((option) => option.disabled)).toBe(true);
    expect(options[1].label).toBe('AWS KMS - Not available in this build');
  });

  it("checks the server's ranges", () => {
    expect(keysProblems(SAVED)).toEqual({});
    expect(keysProblems({ ...SAVED, rotation_days: '0' })).toEqual({ rotation_days: 'Use a value from 1 to 3,650.' });
    expect(keysProblems({ ...SAVED, rotation_days: 'soon' })).toEqual({ rotation_days: 'Enter a whole number.' });
    expect(keysProblems({ ...SAVED, key_id: '   ' })).toEqual({ key_id: 'Use 1 to 120 characters.' });
    expect(keysProblems({ ...SAVED, key_id: 'k'.repeat(121) })).toEqual({ key_id: 'Use 1 to 120 characters.' });
  });

  it('sends only what changed', () => {
    expect(keysChanges(SAVED, SAVED)).toEqual({});
    expect(keysChanges(SAVED, { ...SAVED, rotation_days: '030', key_id: ' plover-main ' })).toEqual({
      rotation_days: 30,
      key_id: 'plover-main'
    });
  });
});

describe('the status cards', () => {
  it('names each status', () => {
    expect(statusCard('healthy')).toEqual({ value: 'Healthy', tone: 'plain' });
    expect(statusCard('rotation_due')).toEqual({ value: 'Rotation due', tone: 'warn' });
    expect(statusCard('degraded')).toEqual({ value: 'Needs attention', tone: 'bad' });
    expect(masterKeyCard(false)).toEqual({ value: 'Missing', tone: 'bad' });
  });

  it('shows "-" before the first rotation', () => {
    expect(formatWhen(null)).toBe('-');
    expect(formatWhen('2026-12-21T16:22:20Z')).toContain('2026');
  });

  it('counts the re-encrypted connections', () => {
    expect(rotatedMessage(1)).toBe('Key rotated. 1 connection re-encrypted.');
    expect(rotatedMessage(4)).toBe('Key rotated. 4 connections re-encrypted.');
  });
});
