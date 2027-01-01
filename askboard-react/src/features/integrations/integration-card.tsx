/**
 * A channel card of Settings > Integrations (plan 10, 3.10): the icon tile, the status badge at the top right
 * ("NOT CONNECTED", "CONNECTED", or "NOT IN PLAN" when the workspace's plan lacks it), the title and description, then
 * a divider and the footer: the status text at the left and the action ("Connect", "Configure", "Manage", or
 * "Upgrade") at the right. Same look as the AI services card (plan 08).
 */
import clsx from 'clsx';
import { ExternalLink, LucideIcon } from 'lucide-react';
import { ReactElement } from 'react';
import { Link } from 'react-router-dom';

export type CardBadge = 'connected' | 'not-connected' | 'not-in-plan';

const BADGES: Record<CardBadge, { label: string; className: string }> = {
  connected: { label: 'Connected', className: 'border-green-200 bg-green-100 text-green-800' },
  'not-connected': { label: 'Not connected', className: 'border-gray-200 bg-gray-50 text-gray-600' },
  'not-in-plan': { label: 'Not in plan', className: 'border-amber-200 bg-amber-50 text-amber-700' }
};

const ACTION = 'inline-flex flex-none items-center gap-1 rounded text-sm font-bold text-blue-600 hover:text-blue-800';

export default function IntegrationCard({
  id,
  icon: Icon,
  tile,
  title,
  description,
  badge,
  status,
  action,
  onAction
}: {
  /** The card's id on the page, for Search settings. */
  id: string;
  icon: LucideIcon;
  /** The icon tile's colours. */
  tile: string;
  title: string;
  description: string;
  badge: CardBadge;
  status: string;
  action: string;
  onAction: () => void;
}): ReactElement {
  const shown = BADGES[badge];
  return (
    <article
      id={id}
      aria-label={title}
      className="flex min-w-0 flex-col rounded-xl border border-gray-200 bg-white p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <span className={clsx('grid h-12 w-12 flex-none place-items-center rounded-xl', tile)}>
          <Icon className="h-6 w-6" aria-hidden />
        </span>
        <span
          className={clsx(
            'rounded-full border px-2 py-0.5 text-[0.65625rem] font-bold tracking-wide whitespace-nowrap uppercase',
            shown.className
          )}
        >
          {shown.label}
        </span>
      </div>
      <h3 className="mt-4 text-base font-bold text-gray-900">{title}</h3>
      <p className="mt-2 flex-1 text-sm leading-relaxed text-gray-500">{description}</p>
      {/* A status too long for one line with the action puts the action on a line of its own. */}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-x-3 gap-y-3 border-t border-gray-200 pt-4">
        <span className="min-w-0 text-[0.8125rem] font-medium break-words text-gray-600">{status}</span>
        {badge === 'not-in-plan' ? (
          <Link to="/app/settings/general#setting-plan" className={ACTION}>
            Upgrade
            <ExternalLink className="h-3.5 w-3.5" aria-hidden />
          </Link>
        ) : (
          <button type="button" onClick={onAction} aria-label={`${action} ${title}`} className={ACTION}>
            {action}
            <ExternalLink className="h-3.5 w-3.5" aria-hidden />
          </button>
        )}
      </div>
    </article>
  );
}
