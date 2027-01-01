import { describe, expect, it } from 'vitest';
import { canConfirm, dangerProblems, NAME_PROBLEM, REASON_PROBLEM } from './danger-logic';

describe('the danger zone confirmation', () => {
  const name = 'Plover Labs';

  it('needs the exact name, case and all', () => {
    expect(dangerProblems({ name: 'plover labs', reason: 'Moving to a new workspace' }, name)).toEqual({
      name: NAME_PROBLEM
    });
    expect(dangerProblems({ name: 'Plover Labs ', reason: 'Moving to a new workspace' }, name).name).toBe(NAME_PROBLEM);
    expect(canConfirm({ name, reason: 'Moving to a new workspace' }, name)).toBe(true);
  });

  it('needs a reason of 10 to 500 characters, spaces not counted at the ends', () => {
    expect(dangerProblems({ name, reason: '  too short ' }, name)).toEqual({ reason: REASON_PROBLEM });
    expect(dangerProblems({ name, reason: 'x'.repeat(501) }, name)).toEqual({ reason: REASON_PROBLEM });
    expect(dangerProblems({ name, reason: 'x'.repeat(10) }, name)).toEqual({});
    expect(canConfirm({ name: '', reason: '' }, name)).toBe(false);
  });
});
