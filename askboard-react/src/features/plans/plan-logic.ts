/**
 * What the plan screens say, worked out from GET /workspace/plan (plan 12, 3.1 to 3.6). Pure functions, so every
 * state can be tested from a fixture: the plan card's heading and line, a limit tile's value, who sees the
 * Upgrade Plan button, the grace banner and the locked screen's "Locked since" line.
 */
import type { Schemas } from '../../shared/api/client';

export type Plan = Schemas['PlanOut'];
export type PlanLimit = Plan['limits'][number];

/** "Admins and owners" in the plan's rules: whoever may manage the workspace's profile. */
export const PLAN_ADMIN_PERMISSION = 'organization.manage';

/** How a date reads on the plan screens: "4 Jan 2027" (day, short month, year in the browser's locale). */
export type DayFormat = (iso: string) => string;

const dayFormatter = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });

export const formatDay: DayFormat = (iso) => dayFormatter.format(new Date(iso));

// ── Status ──────────────────────────────────────────────────────────────────────────────────────

export function isLocked(plan: Plan): boolean {
  return plan.locked || plan.status === 'locked';
}

export function inGrace(plan: Plan): boolean {
  return plan.status === 'grace';
}

/** At least one count limit is full (used at or over its max). */
export function anyLimitReached(plan: Plan): boolean {
  return plan.limits.some((limit) => tileOf(limit).atLimit);
}

// ── The plan card (3.1) ─────────────────────────────────────────────────────────────────────────

export interface IPlanSummary {
  heading: string;
  /** The grey line under the heading; null when there is nothing to say (a paid plan with no end). */
  line: string | null;
  /** The amber "Grace period" pill. */
  grace: boolean;
}

const LOCK_ENDING = 'then it stays locked until a plan is chosen.';

/** The card's heading and line for every state of the 3.1 table. A missing date drops the clause that needs it. */
export function planSummary(plan: Plan, day: DayFormat = formatDay): IPlanSummary {
  // The heading follows the trial, not the plan's own name ("Free tier").
  const heading = plan.free_tier ? 'Plan: Free trial' : `Plan: ${plan.plan.name}`;
  const grace = inGrace(plan);

  if (isLocked(plan)) {
    return { heading, line: plan.locked_at ? `Locked since ${day(plan.locked_at)}.` : null, grace: false };
  }
  if (grace) {
    const keepsWorking = plan.grace_ends_at
      ? ` The workspace keeps working until ${day(plan.grace_ends_at)}, ${LOCK_ENDING}`
      : '';
    if (plan.free_tier) {
      const ended = plan.trial_ends_at
        ? `The free trial ended on ${day(plan.trial_ends_at)}.`
        : 'The free trial has ended.';
      return { heading, line: `${ended}${keepsWorking}`, grace };
    }
    const ended = plan.current_period_end
      ? `The plan ended on ${day(plan.current_period_end)}.`
      : 'The plan has ended.';
    return { heading, line: `${ended}${keepsWorking}`, grace };
  }
  if (plan.trialing) {
    const until = plan.trial_ends_at ? `Free until ${day(plan.trial_ends_at)}. ` : '';
    return { heading, line: `${until}After that the workspace needs a plan.`, grace };
  }

  // A paid plan: a scheduled change first, then a scheduled end, then the renewal date.
  const end = plan.current_period_end;
  if (plan.pending_plan_name) {
    const when = plan.pending_effective_at ?? end;
    return {
      heading,
      line: when ? `Changes to ${plan.pending_plan_name} on ${day(when)}.` : `Changes to ${plan.pending_plan_name}.`,
      grace
    };
  }
  if (plan.cancel_scheduled) {
    return { heading, line: end ? `Ends on ${day(end)}. After that the workspace needs a plan.` : null, grace };
  }
  return { heading, line: end ? `Renews on ${day(end)}.` : null, grace };
}

export interface ITile {
  /** The bold part: the count, the cap's number, or "No limit". */
  value: string;
  /** The normal-weight rest: "/ no limit", "/ 10", "days"; null when there is none. */
  rest: string | null;
  /** A full count limit: shown in amber with "Limit reached" under it. */
  atLimit: boolean;
}

/** A limit tile's text (3.1 "Tile values"). `used` over `max` (after a move to a smaller plan) shows as it is. */
export function tileOf(limit: PlanLimit): ITile {
  if (limit.kind === 'count') {
    const used = limit.used ?? 0;
    if (limit.max === null) return { value: String(used), rest: '/ no limit', atLimit: false };
    return { value: String(used), rest: `/ ${limit.max}`, atLimit: used >= limit.max };
  }
  if (limit.max === null) return { value: 'No limit', rest: null, atLimit: false };
  return { value: String(limit.max), rest: limit.unit ?? null, atLimit: false };
}

// ── Upgrade Plan button (3.2) ───────────────────────────────────────────────────────────────────

/**
 * Who sees the button: everyone on the trial or in grace; on a paid plan only admins, and only once a count limit
 * is full. Hidden while the plan is loading (no flash) and when locked (the locked screen has its own buttons).
 */
export function upgradeVisible(plan: Plan | undefined, isAdmin: boolean): boolean {
  if (!plan || isLocked(plan)) return false;
  if (plan.trialing || inGrace(plan)) return true;
  return isAdmin && anyLimitReached(plan);
}

// ── Grace banner (3.6) ──────────────────────────────────────────────────────────────────────────

/** The banner's text during grace (admins only; the caller checks that); null otherwise. */
export function graceBannerText(plan: Plan | undefined, day: DayFormat = formatDay): string | null {
  if (!plan || !inGrace(plan)) return null;
  const ended = plan.free_tier ? 'The free trial has ended.' : 'The plan has ended.';
  const when = plan.grace_ends_at ? ` on ${day(plan.grace_ends_at)}` : '';
  return `${ended} This workspace will be locked${when} unless a plan is in place.`;
}
