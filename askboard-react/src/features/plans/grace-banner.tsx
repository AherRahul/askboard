/**
 * The grace banner (plan 12, 3.6): during the 7 days between the end of the trial or paid period and the lock,
 * admins see an amber line above every page with the lock date and "See plans" (the pricing page, new tab).
 * It can't be dismissed. Members see nothing until the lock.
 */
import { TriangleAlert } from 'lucide-react';
import { ReactElement } from 'react';
import { siteUrl } from '../../shared/hosts';
import { useSession } from '../session/session';
import { usePlan } from './plan-api';
import { graceBannerText, PLAN_ADMIN_PERMISSION } from './plan-logic';

export default function GraceBanner(): ReactElement | null {
  const { can } = useSession();
  const plan = usePlan();
  const text = can(PLAN_ADMIN_PERMISSION) ? graceBannerText(plan.data) : null;
  if (!text) return null;
  return (
    <div
      role="status"
      className="flex flex-wrap items-center gap-2 border-b border-amber-600/30 bg-amber-600/10 px-6 py-2 text-sm text-amber-700"
    >
      <TriangleAlert className="h-4 w-4 flex-none" aria-hidden />
      <span className="min-w-0 flex-1">{text}</span>
      <a href={siteUrl('/pricing')} target="_blank" rel="noreferrer" className="font-semibold underline">
        See plans
      </a>
    </div>
  );
}
