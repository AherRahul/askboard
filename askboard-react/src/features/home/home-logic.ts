/**
 * The rules behind the Home page's numbers (plan 00, 3.20 and 4.12), kept apart from the page so they
 * can be tested.
 */

// ── Greeting ────────────────────────────────────────────────────────────────────────────────────

/** By the browser's local hour: morning before 12:00, afternoon from 12:00, evening from 17:00. */
export function greeting(hour: number): string {
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

// ── Query health ────────────────────────────────────────────────────────────────────────────────

/** A whole number shows one decimal ("50.0%", "100.0%"); anything else two ("66.70%"). */
export function formatSuccessRate(rate: number): string {
  return `${Number.isInteger(rate) ? rate.toFixed(1) : rate.toFixed(2)}%`;
}

/** 95% and above reads as healthy; below that the card turns red with a warning sign. */
export const HEALTHY_RATE = 95;

export function isHealthy(rate: number): boolean {
  return rate >= HEALTHY_RATE;
}

// ── Query activity chart ────────────────────────────────────────────────────────────────────────

/**
 * The y axis runs from the smallest to the largest count shown. A flat line (every count the same) is
 * padded so it sits in the middle: one day of 1 and 1 draws -1 to 3.
 */
export function activityRange(values: number[]): { min: number; max: number } {
  if (values.length === 0) return { min: 0, max: 1 };
  const min = Math.min(...values);
  const max = Math.max(...values);
  if (min !== max) return { min, max };
  const pad = Math.max(2, Math.abs(min));
  return { min: min - pad, max: max + pad };
}

/** "2026-12-21" as a local date (not UTC midnight, which would show the day before in the west). */
export function localDate(isoDay: string): Date {
  const [year, month, day] = isoDay.split('-').map(Number);
  return new Date(year, month - 1, day);
}

// ── Members and roles ───────────────────────────────────────────────────────────────────────────

interface IMemberLike {
  joined_at: string;
  roles: { name: string }[];
}

/** The newest members first, at most `limit`. */
export function newestMembers<T extends IMemberLike>(members: T[], limit = 5): T[] {
  return [...members].sort((a, b) => Date.parse(b.joined_at) - Date.parse(a.joined_at)).slice(0, limit);
}

/** The three tiles of "Access & roles". Custom roles are every role but the two built-in ones. */
export function roleCounts(members: IMemberLike[], roleTotal: number): { admins: number; members: number; customRoles: number } {
  const holding = (name: string): number => members.filter((member) => member.roles.some((role) => role.name === name)).length;
  return { admins: holding('admin'), members: holding('member'), customRoles: Math.max(0, roleTotal - 2) };
}
