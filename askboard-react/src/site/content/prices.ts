/**
 * Every price the website states: the pricing page, its calculator, the compare pages and llms-full.txt read
 * them from here, so a price changes in one place.
 *
 * Team plan: one monthly price for the first members, a fixed price for each member after that, and a yearly
 * price that is ten months of the monthly one (two months free). All prices are in Indian rupees before GST
 * (18%). The numbers are kept as plain numbers too (TEAM), so the calculator can add them up.
 */

export interface IPrice {
  value: string | null;
  placeholder: string;
}

/** The Team plan's numbers, in rupees. */
export const TEAM = {
  /** the monthly price, covering the included members */
  monthly: 4999,
  /** members the monthly price includes */
  members: 5,
  /** each member past the included ones, per month */
  extraMember: 549,
  /** the yearly price: ten months of the monthly price */
  yearly: 49990,
  /** the GST rate added on top */
  gstRate: 0.18
} as const;

/** "₹4,999" (Indian digit grouping: ₹1,04,990). */
export function rupees(amount: number): string {
  return `₹${Math.round(amount).toLocaleString('en-IN')}`;
}

/** The monthly cost of a Team plan for `members` people (before GST). */
export function teamMonthlyFor(members: number): number {
  return TEAM.monthly + Math.max(0, members - TEAM.members) * TEAM.extraMember;
}

/** The yearly cost of a Team plan for `members` people (before GST): extra members get two months free too. */
export function teamYearlyFor(members: number): number {
  return TEAM.yearly + Math.max(0, members - TEAM.members) * TEAM.extraMember * 10;
}

const price = (text: string): IPrice => ({ value: text, placeholder: text });

export const PRICES = {
  /** Team plan, billed monthly, for the members it includes. */
  teamMonthly: price(rupees(TEAM.monthly)),
  /** How many members that price includes. */
  teamMembers: price(String(TEAM.members)),
  /** Team plan, billed yearly. */
  teamYearly: price(rupees(TEAM.yearly)),
  /** The yearly price per month. */
  teamYearlyPerMonth: price(rupees(TEAM.yearly / 12)),
  /** Each member over the included number, per month. */
  extraMember: price(rupees(TEAM.extraMember))
};

/** True while any price is still a placeholder. */
export const PRICES_ARE_PLACEHOLDERS: boolean = Object.values(PRICES).some((entry) => entry.value === null);

/** A price as plain text: the value, or the placeholder followed by "(placeholder)". */
export function priceText(entry: IPrice): string {
  return entry.value ?? `${entry.placeholder} (placeholder)`;
}

/** The one price sentence the site prints (pricing, compare pages, llms-full.txt). */
export function teamPriceSentence(): string {
  return `Team plan: ${priceText(PRICES.teamMonthly)} a month for ${priceText(PRICES.teamMembers)} members, or ${priceText(PRICES.teamYearly)} a year (${priceText(PRICES.teamYearlyPerMonth)} a month); each extra member ${priceText(PRICES.extraMember)} a month. People who only view shared boards, links or embeds are free. Prices in Indian rupees, before 18% GST.`;
}
