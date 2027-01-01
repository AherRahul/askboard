/**
 * The card a phase 07 settings section is built from (Governance, Workspace features, Appearance, Danger zone):
 * the icon in a highlight disc (red for the danger tone), a bold title and a grey subtitle, an optional slot at the right
 * of the header (the Workspace features page's Discard and Save), then the card's content. The same look as General &
 * regional.
 */
import clsx from 'clsx';
import { LucideIcon } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';

export default function SectionCard({
  id,
  icon: Icon,
  title,
  subtitle,
  aside,
  tone = 'plain',
  children
}: {
  id?: string;
  icon: LucideIcon;
  title: ReactNode;
  subtitle?: ReactNode;
  aside?: ReactNode;
  /** 'danger': the light red edge of the Danger zone card. */
  tone?: 'plain' | 'danger';
  children?: ReactNode;
}): ReactElement {
  return (
    <section
      id={id}
      className={clsx(
        'rounded-2xl border bg-white p-5 sm:p-6',
        tone === 'danger' ? 'border-red-200' : 'border-gray-200'
      )}
    >
      <header className="flex flex-wrap items-start gap-3">
        <span
          className={clsx(
            'grid h-10 w-10 flex-none place-items-center rounded-full',
            tone === 'danger' ? 'bg-red-50 text-red-700' : 'bg-highlight/45 text-blue-800'
          )}
        >
          <Icon className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-bold text-gray-900">{title}</h2>
          {subtitle && <p className="mt-0.5 text-[0.8125rem] text-gray-500">{subtitle}</p>}
        </div>
        {aside && <div className="flex flex-none items-center gap-2">{aside}</div>}
      </header>
      {children && <div className="mt-5">{children}</div>}
    </section>
  );
}

/** Upper-case, letter-spaced grey label over a group of fields ("PYTHON EDITOR SANDBOX"). */
export function GroupLabel({ children }: { children: ReactNode }): ReactElement {
  return <p className="mb-3 text-xs font-bold tracking-[0.08em] text-gray-500 uppercase">{children}</p>;
}
