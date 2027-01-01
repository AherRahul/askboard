import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { ReactElement, ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '../../shared/ui/overlays';
import { UpgradeButton } from '../shell/sidebar';
import GraceBanner from './grace-banner';
import LockedScreen from './locked-screen';
import PlanCard from './plan-card';
import type { Plan, PlanLimit } from './plan-logic';

// The plan query and the session, set per test (plan 12, 7.4 "Web").
const state = vi.hoisted(() => ({
  plan: undefined as unknown,
  isError: false,
  refetches: 0,
  permissions: [] as string[]
}));

vi.mock('./plan-api', () => ({
  PLAN_QUERY: ['workspace', 'plan'],
  usePlan: () => ({
    data: state.plan,
    isError: state.isError,
    refetch: () => {
      state.refetches += 1;
      return Promise.resolve();
    }
  }),
  usePlanSignals: () => undefined
}));

vi.mock('../session/session', () => ({
  useSession: () => ({
    me: { organization: { name: 'Kestrel Labs', slug: 'kestrel-labs' }, user: { email: 'admin@kestrel.example' } },
    can: (permission: string) => state.permissions.includes(permission)
  })
}));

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
    limits: [
      limit({ key: 'members', name: 'Members', used: 1 }),
      limit({}),
      limit({ key: 'chat_history_days', name: 'Chat history', kind: 'cap', used: null, unit: 'days' })
    ],
    features: {},
    grace_days: 7,
    pending_effective_at: null,
    members_included: null,
    extra_members: 0,
    billing_period: null,
    ...over
  };
}

const grace = (): Plan => plan({ status: 'grace', trialing: false, grace_ends_at: '2027-01-11T15:27:16+00:00' });
const team = (over: Partial<Plan> = {}): Plan =>
  plan({
    plan: { key: 'team', name: 'Team plan' },
    status: 'active',
    trialing: false,
    free_tier: false,
    current_period_end: '2027-02-01T00:00:00+00:00',
    ...over
  });

function wrap(children: ReactNode): ReactElement {
  return (
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <TooltipProvider>{children}</TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  state.plan = undefined;
  state.isError = false;
  state.refetches = 0;
  state.permissions = [];
});

describe('the plan card (3.1)', () => {
  it('shows the trial with a tile per limit', () => {
    state.plan = plan();
    render(wrap(<PlanCard />));
    expect(screen.getByRole('heading', { name: 'Plan: Free trial' })).toBeInTheDocument();
    expect(screen.getByText(/^Free until .+\. After that the workspace needs a plan\.$/)).toBeInTheDocument();
    expect(screen.getAllByRole('listitem')).toHaveLength(3);
    expect(screen.getByText('Chat history').nextSibling).toHaveTextContent('No limit');
    expect(screen.queryByText('Grace period')).not.toBeInTheDocument();
  });

  it('marks grace with the pill and a full limit with "Limit reached"', () => {
    state.plan = { ...grace(), limits: [limit({ used: 10, max: 10 })] };
    render(wrap(<PlanCard />));
    expect(screen.getByText('Grace period')).toBeInTheDocument();
    expect(
      screen.getByText(/^The free trial ended on .+, then it stays locked until a plan is chosen\.$/)
    ).toBeInTheDocument();
    expect(screen.getByText('Limit reached')).toBeInTheDocument();
  });

  it('names a paid plan and its support address', () => {
    state.plan = team({ support: { email: 'plans@example.com', url: null } });
    render(wrap(<PlanCard />));
    expect(screen.getByRole('heading', { name: 'Plan: Team plan' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'plans@example.com' })).toHaveAttribute('href', 'mailto:plans@example.com');
  });

  it('keeps its place while loading and offers a retry on error', () => {
    const { unmount } = render(wrap(<PlanCard />));
    expect(screen.getByLabelText('Loading your plan')).toHaveAttribute('aria-busy', 'true');
    unmount();
    state.isError = true;
    render(wrap(<PlanCard />));
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(state.refetches).toBe(1);
  });
});

describe('the Upgrade Plan button (3.2)', () => {
  it('opens the pricing page in a new tab for everyone on the trial', () => {
    state.plan = plan();
    render(wrap(<UpgradeButton expanded />));
    const link = screen.getByRole('link', { name: 'Upgrade Plan' });
    expect(link.getAttribute('href')).toMatch(/\/pricing$/);
    expect(link).toHaveAttribute('target', '_blank');
  });

  it('shows on a paid plan only to admins at a full limit', () => {
    state.plan = team({ limits: [limit({ used: 10, max: 10 })] });
    const { unmount } = render(wrap(<UpgradeButton expanded />));
    expect(screen.queryByRole('link', { name: 'Upgrade Plan' })).not.toBeInTheDocument();
    unmount();
    state.permissions = ['organization.manage'];
    render(wrap(<UpgradeButton expanded />));
    expect(screen.getByRole('link', { name: 'Upgrade Plan' })).toBeInTheDocument();
  });
});

describe('the grace banner (3.6) and the locked screen (3.5)', () => {
  it('shows the grace banner to admins only', () => {
    state.plan = grace();
    const { unmount } = render(wrap(<GraceBanner />));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    unmount();
    state.permissions = ['organization.manage'];
    render(wrap(<GraceBanner />));
    expect(screen.getByRole('status')).toHaveTextContent(
      /^The free trial has ended\. This workspace will be locked on .+ unless a plan is in place\.See plans$/
    );
  });

  it('gives admins the way out and everyone else the next step', () => {
    const locked = plan({ status: 'locked', trialing: false, locked: true, locked_at: '2027-01-11T15:27:16+00:00' });
    state.permissions = ['organization.manage'];
    const { unmount } = render(wrap(<LockedScreen plan={locked} />));
    expect(screen.getByRole('heading', { level: 1, name: 'This workspace is locked' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'See plans' }).getAttribute('href')).toMatch(/\/pricing$/);
    expect(screen.getByRole('link', { name: 'Contact sales' }).getAttribute('href')).toMatch(/^mailto:/);
    expect(screen.getByText(/^Locked since /)).toBeInTheDocument();
    unmount();
    state.permissions = [];
    render(wrap(<LockedScreen plan={locked} />));
    expect(screen.getByText('Ask an admin of this workspace to choose a plan.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'See plans' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
  });
});
