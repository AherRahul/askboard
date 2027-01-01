import { describe, expect, it } from 'vitest';
import { graceBannerText, isLocked, Plan, PlanLimit, planSummary, tileOf, upgradeVisible } from './plan-logic';

/** Dates print as their ISO day, so the expected text doesn't depend on the test machine's locale. */
const day = (iso: string): string => iso.slice(0, 10);

const limit = (over: Partial<PlanLimit>): PlanLimit => ({
  key: 'dashboards',
  name: 'Boards',
  used: 2,
  max: null,
  kind: 'count',
  unit: null,
  group: null,
  ...over
});

/** A trial workspace's reply (plan 12, 6.1), with overrides per state. */
function plan(over: Partial<Plan> = {}): Plan {
  return {
    plan: { key: 'free_tier', name: 'Free tier' },
    status: 'trialing',
    trialing: true,
    free_tier: true,
    trial_ends_at: '2027-01-04T15:27:16+00:00',
    current_period_end: null,
    grace_ends_at: null,
    locked: false,
    locked_at: null,
    cancel_scheduled: false,
    pending_plan_name: null,
    support: { email: null, url: null },
    limits: [limit({ key: 'members', name: 'Members', used: 1 }), limit({})],
    features: {},
    grace_days: 7,
    pending_effective_at: null,
    members_included: null,
    extra_members: 0,
    billing_period: null,
    ...over
  };
}

const team = (over: Partial<Plan> = {}): Plan =>
  plan({
    plan: { key: 'team', name: 'Team plan' },
    status: 'active',
    trialing: false,
    free_tier: false,
    current_period_end: '2027-02-01T00:00:00+00:00',
    ...over
  });

describe('the plan card heading and line (3.1)', () => {
  it('reads right on the trial', () => {
    expect(planSummary(plan(), day)).toEqual({
      heading: 'Plan: Free trial',
      line: 'Free until 2027-01-04. After that the workspace needs a plan.',
      grace: false
    });
  });

  it('keeps "Free trial" in grace and names both dates', () => {
    const grace = plan({ status: 'grace', trialing: false, grace_ends_at: '2027-01-11T15:27:16+00:00' });
    expect(planSummary(grace, day)).toEqual({
      heading: 'Plan: Free trial',
      line: 'The free trial ended on 2027-01-04. The workspace keeps working until 2027-01-11, then it stays locked until a plan is chosen.',
      grace: true
    });
  });

  it('names a paid plan and its renewal, scheduled change, end and grace', () => {
    expect(planSummary(team(), day)).toEqual({
      heading: 'Plan: Team plan',
      line: 'Renews on 2027-02-01.',
      grace: false
    });
    expect(planSummary(team({ pending_plan_name: 'Enterprise' }), day).line).toBe(
      'Changes to Enterprise on 2027-02-01.'
    );
    expect(
      planSummary(team({ pending_plan_name: 'Enterprise', pending_effective_at: '2027-01-20T00:00:00+00:00' }), day)
        .line
    ).toBe('Changes to Enterprise on 2027-01-20.');
    expect(planSummary(team({ cancel_scheduled: true }), day).line).toBe(
      'Ends on 2027-02-01. After that the workspace needs a plan.'
    );
    const over = planSummary(team({ status: 'grace', grace_ends_at: '2027-02-08T00:00:00+00:00' }), day);
    expect(over.line).toBe(
      'The plan ended on 2027-02-01. The workspace keeps working until 2027-02-08, then it stays locked until a plan is chosen.'
    );
    expect(over.grace).toBe(true);
  });

  it('says nothing under a paid plan with no end', () => {
    expect(
      planSummary(team({ plan: { key: 'enterprise', name: 'Enterprise' }, current_period_end: null }), day)
    ).toEqual({ heading: 'Plan: Enterprise', line: null, grace: false });
  });
});

describe('limit tiles (3.1)', () => {
  it('shows counts against no limit, a max, and a full limit', () => {
    expect(tileOf(limit({ used: 1 }))).toEqual({ value: '1', rest: '/ no limit', atLimit: false });
    expect(tileOf(limit({ used: 4, max: 10 }))).toEqual({ value: '4', rest: '/ 10', atLimit: false });
    expect(tileOf(limit({ used: 10, max: 10 }))).toEqual({ value: '10', rest: '/ 10', atLimit: true });
    expect(tileOf(limit({ used: 12, max: 10 }))).toEqual({ value: '12', rest: '/ 10', atLimit: true });
  });

  it('shows caps as a setting, not a count', () => {
    expect(tileOf(limit({ kind: 'cap', used: null, max: null, unit: 'days' }))).toEqual({
      value: 'No limit',
      rest: null,
      atLimit: false
    });
    expect(tileOf(limit({ kind: 'cap', used: null, max: 90, unit: 'days' }))).toEqual({
      value: '90',
      rest: 'days',
      atLimit: false
    });
  });
});

describe('who sees Upgrade Plan (3.2)', () => {
  it('shows it to everyone on the trial and in grace', () => {
    expect(upgradeVisible(plan(), false)).toBe(true);
    expect(upgradeVisible(plan({ status: 'grace', trialing: false }), false)).toBe(true);
  });

  it('shows it on a paid plan only to admins at a full limit', () => {
    const full = team({ limits: [limit({ used: 10, max: 10 })] });
    expect(upgradeVisible(team(), true)).toBe(false);
    expect(upgradeVisible(full, false)).toBe(false);
    expect(upgradeVisible(full, true)).toBe(true);
  });

  it('hides it while loading and when locked', () => {
    expect(upgradeVisible(undefined, true)).toBe(false);
    expect(upgradeVisible(plan({ status: 'locked', trialing: false, locked: true }), true)).toBe(false);
  });
});

describe('the grace banner (3.6) and the lock (3.5)', () => {
  it('speaks only in grace', () => {
    expect(graceBannerText(plan(), day)).toBeNull();
    expect(
      graceBannerText(plan({ status: 'grace', trialing: false, grace_ends_at: '2027-01-11T00:00:00+00:00' }), day)
    ).toBe('The free trial has ended. This workspace will be locked on 2027-01-11 unless a plan is in place.');
    expect(graceBannerText(team({ status: 'grace', grace_ends_at: '2027-02-08T00:00:00+00:00' }), day)).toBe(
      'The plan has ended. This workspace will be locked on 2027-02-08 unless a plan is in place.'
    );
  });

  it('knows a locked workspace from either flag', () => {
    expect(isLocked(plan())).toBe(false);
    expect(isLocked(plan({ status: 'locked' }))).toBe(true);
    expect(isLocked(plan({ locked: true }))).toBe(true);
    expect(
      planSummary(plan({ status: 'locked', locked: true, locked_at: '2027-01-11T00:00:00+00:00' }), day).line
    ).toBe('Locked since 2027-01-11.');
  });
});
