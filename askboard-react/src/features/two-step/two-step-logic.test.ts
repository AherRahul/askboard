import { describe, expect, it } from 'vitest';
import { ApiError } from '../../shared/api/client';
import {
  challengeFrom,
  cleanAnyCode,
  cleanCode,
  cleanRecoveryCode,
  codesLeftText,
  isFullCode,
  lastActiveText,
  membersWithTwoStepText,
  recoveryCodesFile,
  recoveryCodesFileName,
  setupIntro,
  usedRecoveryCodeText
} from './two-step-logic';

describe('the challenge in a sign-in error', () => {
  it('reads "type the code"', () => {
    const error = new ApiError(401, 'two_step_required', 'Type the code from your authenticator app.', {
      challenge_token: 'abc',
      expires_at: '2026-12-23T10:00:00Z'
    });
    expect(challengeFrom(error)).toEqual({
      kind: 'code',
      token: 'abc',
      message: 'Type the code from your authenticator app.'
    });
  });

  it('reads "set it up first", with the workspace and why', () => {
    const error = new ApiError(
      401,
      'two_step_setup_required',
      'Wren Labs asks everyone to use two-step sign-in. Set it up to continue.',
      {
        challenge_token: 'xyz',
        reason: 'required',
        workspace: 'Wren Labs'
      }
    );
    expect(challengeFrom(error)).toMatchObject({
      kind: 'setup',
      token: 'xyz',
      reason: 'required',
      workspace: 'Wren Labs'
    });
    const reset = new ApiError(401, 'two_step_setup_required', 'An admin reset your two-step sign-in.', {
      challenge_token: 'r',
      reason: 'reset'
    });
    expect(challengeFrom(reset)).toMatchObject({ kind: 'setup', reason: 'reset' });
  });

  it('ignores every other error', () => {
    expect(challengeFrom(new ApiError(401, 'invalid_credentials', 'Invalid email or password'))).toBeNull();
    expect(challengeFrom(new ApiError(401, 'two_step_required', 'No token'))).toBeNull();
    expect(challengeFrom(new ApiError(400, 'two_step_required', 'Wrong status', { challenge_token: 'a' }))).toBeNull();
    expect(challengeFrom(new Error('network'))).toBeNull();
  });

  it('words the forced setup by its reason', () => {
    expect(setupIntro({ reason: 'required', workspace: 'Wren Labs' })).toBe(
      'Wren Labs asks everyone to use two-step sign-in. Scan this code with your authenticator app, then type the code it shows.'
    );
    expect(setupIntro({ reason: 'reset' })).toMatch(/^An admin reset your two-step sign-in\./);
  });
});

describe('what people type', () => {
  it('keeps six digits of a code', () => {
    expect(cleanCode('123 456')).toBe('123456');
    expect(cleanCode('123-4567')).toBe('123456');
    expect(cleanCode('12a')).toBe('12');
    expect(isFullCode('123 456')).toBe(true);
    expect(isFullCode('12345')).toBe(false);
  });

  it('spells recovery codes the way the server stores them', () => {
    expect(cleanRecoveryCode('K7QM 2XVP')).toBe('k7qm-2xvp');
    expect(cleanRecoveryCode('k7qm2xvp')).toBe('k7qm-2xvp');
    expect(cleanRecoveryCode(' short ')).toBe('short');
  });

  it('takes either kind when turning it off', () => {
    expect(cleanAnyCode('123 456')).toBe('123456');
    expect(cleanAnyCode('K7QM-2XVP')).toBe('k7qm-2xvp');
  });
});

describe('wording', () => {
  it('counts recovery codes', () => {
    expect(codesLeftText(9)).toBe('9 recovery codes left.');
    expect(codesLeftText(1)).toBe('1 recovery code left.');
    expect(usedRecoveryCodeText(9)).toBe('You used a recovery code. 9 left. Make new codes in User Settings.');
  });

  it('counts members with two-step on (3.18)', () => {
    expect(membersWithTwoStepText(0, 1)).toBe('0 of 1 member uses two-step sign-in.');
    expect(membersWithTwoStepText(0, 2)).toBe('0 of 2 members use two-step sign-in.');
  });

  it('says when a device was last active', () => {
    const now = new Date('2026-12-23T12:00:00Z');
    expect(lastActiveText('2026-12-23T11:59:30Z', now)).toBe('Active now');
    expect(lastActiveText('2026-12-23T11:55:00Z', now)).toBe('Active 5 minutes ago');
    expect(lastActiveText('2026-12-23T09:00:00Z', now)).toBe('Active 3 hours ago');
    expect(lastActiveText('2026-12-22T09:00:00Z', now)).toBe('Active yesterday');
  });
});

describe('the recovery codes file', () => {
  it('names the account and lists one code per line', () => {
    const text = recoveryCodesFile(
      ['aaaa-bbbb', 'cccc-dddd'],
      'admin@wren.example',
      'Askboard',
      new Date('2026-12-23T08:00:00Z')
    );
    expect(text.split('\n')).toEqual([
      'Askboard recovery codes',
      'Account: admin@wren.example',
      'Made: 2026-12-23',
      '',
      'Use each code once, in place of a code from your authenticator app.',
      'Making new codes stops these from working.',
      '',
      'aaaa-bbbb',
      'cccc-dddd',
      ''
    ]);
    expect(recoveryCodesFileName('Askboard')).toBe('askboard-recovery-codes.txt');
  });
});
