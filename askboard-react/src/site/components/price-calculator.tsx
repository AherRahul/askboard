/**
 * The Team plan calculator, on the home page and the pricing page.
 *
 * A team-size slider (1 to 60 people, with - and + buttons for exact steps) and a monthly / yearly switch. It
 * shows what the team pays (before GST), what that is per person per month, and how the total is made up
 * ("₹4,999 for the first 5 + 3 × ₹549"). Every number comes from content/prices.ts, so it can never disagree with
 * the plan cards or the compare pages.
 *
 * Accessibility: the slider is a real range input with a visible label and a spoken value ("8 people"); the
 * switch is a pair of buttons with aria-pressed; the result is an <output> that announces changes politely.
 */
import clsx from 'clsx';
import { Minus, Plus } from 'lucide-react';
import { ReactElement, useId, useState } from 'react';
import { rupees, TEAM, teamMonthlyFor, teamYearlyFor } from '../content/prices';

const MIN = 1;
const MAX = 60;

type Billing = 'monthly' | 'yearly';

export function PriceCalculator({
  initialMembers = 8,
  className,
  dark = false
}: {
  initialMembers?: number;
  className?: string;
  /** on an ink band */
  dark?: boolean;
}): ReactElement {
  const [members, setMembers] = useState(initialMembers);
  const [billing, setBilling] = useState<Billing>('monthly');
  const sliderId = useId();

  const set = (next: number): void => setMembers(Math.min(MAX, Math.max(MIN, next)));
  const extra = Math.max(0, members - TEAM.members);
  const yearly = billing === 'yearly';
  const total = yearly ? teamYearlyFor(members) : teamMonthlyFor(members);
  const perMonth = yearly ? total / 12 : total;
  const perPerson = perMonth / members;
  const saved = yearly ? teamMonthlyFor(members) * 12 - total : 0;

  const muted = dark ? 'text-white/65' : 'text-gray-600';
  const stepButton = clsx(
    'grid h-10 w-10 flex-none place-items-center rounded-full border transition-colors disabled:opacity-40',
    'focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
    dark ? 'border-white/20 text-white hover:bg-white/10' : 'border-ink/15 text-ink hover:border-ink/40'
  );

  return (
    <div
      className={clsx(
        'rounded-xl border p-6 sm:p-7',
        dark ? 'border-white/10 bg-ink-soft text-white' : 'border-ink/10 bg-white text-ink shadow-md',
        className
      )}
    >
      {/* monthly / yearly */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className={clsx('font-mono text-[0.7rem] font-semibold tracking-[0.14em] uppercase', muted)}>
          Team plan calculator
        </p>
        <div
          role="group"
          aria-label="Billing"
          className={clsx('inline-flex rounded-full p-1', dark ? 'bg-white/10' : 'bg-paper-deep')}
        >
          {(['monthly', 'yearly'] as Billing[]).map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={billing === option}
              onClick={() => setBilling(option)}
              className={clsx(
                'rounded-full px-3.5 py-1.5 text-sm font-semibold transition-colors',
                'focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none',
                billing === option
                  ? dark
                    ? 'bg-white text-ink'
                    : 'bg-ink text-white'
                  : dark
                    ? 'text-white/75 hover:text-white'
                    : 'text-gray-600 hover:text-ink'
              )}
            >
              {option === 'monthly' ? 'Monthly' : 'Yearly (2 months free)'}
            </button>
          ))}
        </div>
      </div>

      {/* team size */}
      <div className="mt-6">
        <label htmlFor={sliderId} className="flex items-baseline justify-between gap-3">
          <span className="text-sm font-semibold">Team size</span>
          <span className="font-brand text-2xl font-bold tabular-nums">
            {members} {members === 1 ? 'person' : 'people'}
          </span>
        </label>
        <div className="mt-3 flex items-center gap-3">
          <button type="button" className={stepButton} onClick={() => set(members - 1)} disabled={members <= MIN}>
            <Minus className="h-4 w-4" aria-hidden="true" />
            <span className="sr-only">One person fewer</span>
          </button>
          <input
            id={sliderId}
            type="range"
            min={MIN}
            max={MAX}
            step={1}
            value={members}
            onChange={(event) => set(Number(event.target.value))}
            aria-valuetext={`${members} ${members === 1 ? 'person' : 'people'}`}
            className={clsx('h-2 min-w-0 flex-1 cursor-pointer', dark ? 'accent-saffron' : 'accent-ink')}
          />
          <button type="button" className={stepButton} onClick={() => set(members + 1)} disabled={members >= MAX}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span className="sr-only">One person more</span>
          </button>
        </div>
      </div>

      {/* the result */}
      <output aria-live="polite" className={clsx('mt-7 block border-t pt-6', dark ? 'border-white/10' : 'border-ink/10')}>
        <span className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <span>
            <span className="block font-brand text-[2.6rem] leading-none font-bold tracking-tight tabular-nums">
              {rupees(total)}
            </span>
            <span className={clsx('mt-2 block text-sm', muted)}>
              {yearly ? 'a year' : 'a month'}, before 18% GST
            </span>
          </span>
          {/* phones: one line under the total; wider: a column at the right */}
          <span className="flex items-baseline gap-2 sm:block sm:text-right">
            <span className="block font-brand text-xl font-semibold tabular-nums">{rupees(perPerson)}</span>
            <span className={clsx('block text-sm', muted)}>per person, per month</span>
          </span>
        </span>
        <span className={clsx('mt-4 block text-sm leading-relaxed', muted)}>
          {rupees(yearly ? TEAM.yearly : TEAM.monthly)} covers the first {TEAM.members} people
          {extra > 0
            ? `, plus ${extra} × ${rupees(yearly ? TEAM.extraMember * 10 : TEAM.extraMember)} for the rest`
            : ''}
          .{saved > 0 ? ` Paying yearly saves ${rupees(saved)}.` : ''}
        </span>
      </output>
    </div>
  );
}
