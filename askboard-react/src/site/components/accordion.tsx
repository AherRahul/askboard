/**
 * The FAQ block: open rows between hairlines, the question in the heading face and a round plus button at the
 * right that turns into a cross when open; the first one open on load (so the block shows what it is), one open
 * at a time. Each question is a real button
 * inside a heading with aria-expanded and aria-controls (the WAI disclosure pattern), so it works by keyboard
 * and is announced as expandable. Closed answers stay in the page (hidden), so the browser's find still works
 * after opening.
 */
import clsx from 'clsx';
import { Plus } from 'lucide-react';
import { ReactElement, useId, useState } from 'react';
import { IFaq } from '../content/types';
import { RichText } from './primitives';

export function Accordion({
  items,
  className,
  headingLevel = 3,
  firstOpen = true
}: {
  items: IFaq[];
  className?: string;
  headingLevel?: 3 | 4;
  firstOpen?: boolean;
}): ReactElement {
  const [open, setOpen] = useState<number | null>(firstOpen ? 0 : null);
  const base = useId();
  const Heading = headingLevel === 3 ? 'h3' : 'h4';

  return (
    <div className={clsx('divide-y divide-ink/10 border-y border-ink/10', className)}>
      {items.map((item, index) => {
        const isOpen = open === index;
        const buttonId = `${base}-q${index}`;
        const panelId = `${base}-a${index}`;
        return (
          <div key={item.question}>
            <Heading className="m-0">
              <button
                type="button"
                id={buttonId}
                aria-expanded={isOpen}
                aria-controls={panelId}
                onClick={() => setOpen(isOpen ? null : index)}
                className="group flex w-full items-center justify-between gap-6 py-5 text-left font-brand text-[1.08rem] font-semibold text-ink focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none sm:text-[1.15rem]"
              >
                <span className="min-w-0">{item.question}</span>
                <span
                  aria-hidden="true"
                  className={clsx(
                    'grid h-8 w-8 flex-none place-items-center rounded-full border transition-colors',
                    isOpen ? 'border-ink bg-ink text-white' : 'border-ink/15 text-ink group-hover:border-ink/40'
                  )}
                >
                  <Plus className={clsx('h-4 w-4 transition-transform', isOpen && 'rotate-45')} />
                </span>
              </button>
            </Heading>
            <div
              id={panelId}
              role="region"
              aria-labelledby={buttonId}
              hidden={!isOpen}
              className="max-w-[680px] space-y-3 pr-12 pb-6 text-[0.98rem] leading-relaxed text-gray-600"
            >
              {item.answer.map((paragraph) => (
                <p key={paragraph}>
                  <RichText text={paragraph} />
                </p>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
