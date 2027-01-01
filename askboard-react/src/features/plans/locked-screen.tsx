/**
 * The locked workspace screen (plan 12, 3.5), shown by the shell instead of every /app page once the trial or paid
 * period and then the 7 days of grace are over. Nothing is deleted; the workspace opens again as soon as a plan
 * is in place, so the screen only explains and points at the way out.
 *
 * Admins get "See plans" (the website's pricing page, new tab), "Contact sales" and when it locked; everyone else
 * is asked to talk to an admin. Everyone can sign out.
 */
import { useQueryClient } from '@tanstack/react-query';
import { Lock } from 'lucide-react';
import { ReactElement } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, setCsrfToken, unwrap } from '../../shared/api/client';
import { LOGO_SRC, PRODUCT_NAME, SALES_EMAIL } from '../../shared/brand';
import { siteUrl } from '../../shared/hosts';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { formatDay, Plan, PLAN_ADMIN_PERMISSION } from './plan-logic';

const PRIMARY =
  'inline-flex h-10 items-center justify-center rounded-md bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700';
const OUTLINE =
  'inline-flex h-10 items-center justify-center rounded-md border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-900 hover:bg-gray-50';

export default function LockedScreen({ plan }: { plan: Plan }): ReactElement {
  const { me, can } = useSession();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const isAdmin = can(PLAN_ADMIN_PERMISSION);

  // The same sign-out as the account menu (the shell, and so that menu, isn't on screen here).
  const signOut = async (): Promise<void> => {
    try {
      await unwrap(api.POST('/api/v2/auth/logout'));
    } catch (error) {
      toast.error(error);
      return;
    }
    setCsrfToken(null);
    queryClient.clear();
    navigate('/login', { replace: true });
  };

  return (
    <main id="main" className="grid min-h-dvh place-items-center bg-gray-50 px-4 py-10">
      <div className="w-full max-w-lg rounded-2xl border border-gray-200 bg-white p-6 text-center sm:p-8">
        <img src={LOGO_SRC} alt={PRODUCT_NAME} className="mx-auto h-8 w-8" />
        <span className="mx-auto mt-6 grid h-14 w-14 place-items-center rounded-full bg-amber-600/10 text-amber-700">
          <Lock className="h-6 w-6" aria-hidden />
        </span>
        <h1 className="mt-5 text-2xl font-bold text-gray-900">This workspace is locked</h1>
        <p className="mt-3 text-sm text-gray-600">
          The trial or paid period ran out with no plan chosen, and the grace period has passed. Your data is all
          still here, and the workspace reopens as soon as a plan is in place.
        </p>
        {me.organization?.name && <p className="mt-2 text-sm font-semibold text-gray-900">{me.organization.name}</p>}

        {isAdmin ? (
          <>
            <div className="mt-6 flex flex-col justify-center gap-2 sm:flex-row">
              <a href={siteUrl('/pricing')} target="_blank" rel="noreferrer" className={PRIMARY}>
                See plans
              </a>
              <a href={`mailto:${SALES_EMAIL}`} className={OUTLINE}>
                Contact sales
              </a>
            </div>
            {plan.locked_at && <p className="mt-4 text-xs text-gray-500">Locked since {formatDay(plan.locked_at)}.</p>}
          </>
        ) : (
          <p className="mt-6 text-sm text-gray-900">Ask an admin of this workspace to choose a plan.</p>
        )}

        <button
          type="button"
          onClick={() => void signOut()}
          className="mt-6 text-sm font-semibold text-blue-600 hover:text-blue-700"
        >
          Sign out
        </button>
      </div>
    </main>
  );
}
