/**
 * Home, /app (plan 00, 3.20): the workspace at a glance: its content, recent query health and its members.
 *
 * Calls: GET /workspace/stats (counts, 30 days of query activity, success rate, average run time) and
 * GET /members?page_size=100 (the Members and Access & roles cards). Each card loads, fails and retries
 * on its own.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  AlertTriangle,
  ArrowRight,
  ChartColumn,
  CheckCircle2,
  Database,
  LayoutDashboard,
  LucideIcon,
  Mail,
  ShieldCheck,
  Timer,
  Users
} from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, unwrap } from '../../shared/api/client';
import { Skeleton } from '../../shared/ui/spinner';
import { fullName, initials } from '../../shared/utils/people';
import { useSession } from '../session/session';
import ActivityChart, { Outcome, OUTCOMES } from './activity-chart';
import { formatSuccessRate, greeting, isHealthy, newestMembers, roleCounts } from './home-logic';

const shortTime = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' });
const joinedDay = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
const labelClass = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase';

// ── Building blocks ─────────────────────────────────────────────────────────────────────────────

function Card({ title, pill, subtitle, action, children, className }: { title: string; pill?: string; subtitle: string; action?: ReactNode; children: ReactNode; className?: string }): ReactElement {
  return (
    <section aria-label={title} className={clsx('min-w-0 rounded-2xl border border-gray-200 bg-white p-5', className)}>
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-base font-bold text-gray-900">
            {title}
            {pill && <span className="rounded-full bg-highlight/45 px-2 py-0.5 text-[0.625rem] font-bold tracking-wider text-blue-800">{pill}</span>}
          </h2>
          <p className="mt-0.5 text-[0.8125rem] text-gray-500">{subtitle}</p>
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}

function CardLink({ to, children }: { to: string; children: ReactNode }): ReactElement {
  return (
    <Link to={to} className="inline-flex items-center gap-1 text-sm font-semibold text-blue-600 hover:text-blue-700">
      {children}
      <ArrowRight className="h-4 w-4" aria-hidden />
    </Link>
  );
}

function CardError({ onRetry }: { onRetry: () => void }): ReactElement {
  return (
    <p role="alert" className="py-6 text-center text-sm text-gray-600">
      Couldn&apos;t load this.{' '}
      <button type="button" onClick={onRetry} className="font-semibold text-blue-600 hover:text-blue-700">
        Try again.
      </button>
    </p>
  );
}

// ── Count cards ─────────────────────────────────────────────────────────────────────────────────

const COUNTS: { key: 'dashboards' | 'charts' | 'datasets' | 'members'; label: string; icon: LucideIcon; caption: string }[] = [
  { key: 'dashboards', label: 'Boards', icon: LayoutDashboard, caption: 'Boards your team opens' },
  { key: 'charts', label: 'Charts', icon: ChartColumn, caption: 'Saved, ready to place' },
  { key: 'datasets', label: 'Datasets', icon: Database, caption: 'Tables ready to question' },
  { key: 'members', label: 'Members', icon: Users, caption: 'People in this workspace' }
];

function CountCard({ label, icon: Icon, caption, value }: { label: string; icon: LucideIcon; caption: string; value: number | null }): ReactElement {
  return (
    <div className="flex min-h-[8.25rem] flex-col rounded-2xl border border-gray-200 bg-white p-4 sm:p-5">
      <div className="flex items-start justify-between gap-2">
        <p className={labelClass}>{label}</p>
        <span className="hidden h-9 w-9 flex-none place-items-center rounded-full border border-gray-200 text-gray-600 sm:grid">
          <Icon className="h-4 w-4" aria-hidden />
        </span>
      </div>
      {/* the number in the heading face, with a plain line under it saying what is counted */}
      <div className="mt-auto pt-3">
        {value === null ? (
          <Skeleton className="h-8 w-12" />
        ) : (
          <p className="font-display text-3xl leading-none font-extrabold text-gray-900">{value}</p>
        )}
        <p className="mt-1.5 text-xs text-gray-500">{caption}</p>
      </div>
    </div>
  );
}

// ── Query health ────────────────────────────────────────────────────────────────────────────────

function HealthTile({ label, children }: { label: string; children: ReactNode }): ReactElement {
  return (
    <div className="rounded-xl border border-gray-200 p-4">
      <p className={labelClass}>{label}</p>
      {children}
    </div>
  );
}

function QueryHealth({ rate, averageMs, refreshedAt }: { rate: number; averageMs: number; refreshedAt: number }): ReactElement {
  const healthy = isHealthy(rate);
  const StatusIcon = healthy ? CheckCircle2 : AlertTriangle;
  return (
    <div className="space-y-3">
      <HealthTile label="Succeeded">
        <div className="mt-2 flex items-center justify-between">
          <p className={clsx('text-3xl font-extrabold', healthy ? 'text-gray-900' : 'text-red-600')}>{formatSuccessRate(rate)}</p>
          <StatusIcon className={clsx('h-6 w-6', healthy ? 'text-green-500' : 'text-red-600')} aria-label={healthy ? 'Healthy' : 'Below 95%'} />
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-gray-100" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={rate} aria-label="Queries that succeeded">
          <div className={clsx('h-full rounded-full', healthy ? 'bg-green-500' : 'bg-red-600')} style={{ width: `${Math.min(100, Math.max(0, rate))}%` }} />
        </div>
      </HealthTile>
      <HealthTile label="Time per query">
        <div className="mt-2 flex items-center justify-between">
          <p className="text-3xl font-extrabold text-gray-900">{Math.round(averageMs)} ms</p>
          <Timer className="h-6 w-6 text-blue-600" aria-hidden />
        </div>
        <p className="mt-1 text-xs text-gray-500">The mean across these 30 days</p>
      </HealthTile>
      <div className="flex items-center gap-3 rounded-xl bg-gray-50 px-4 py-3">
        <span className="grid h-8 w-8 flex-none place-items-center rounded-full bg-gray-200/70 text-gray-600">
          <ShieldCheck className="h-4 w-4" aria-hidden />
        </span>
        <div className="text-sm">
          <p className="font-bold text-gray-900">Up to date</p>
          <p className="text-xs text-gray-500">Refreshed at {shortTime.format(refreshedAt)}</p>
        </div>
      </div>
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function HomePage(): ReactElement {
  const { me, can } = useSession();
  const [shown, setShown] = useState<Record<Outcome, boolean>>({ success: true, failed: true });
  const canReadMembers = can('members.read');

  const stats = useQuery({ queryKey: ['workspace', 'stats'], queryFn: () => unwrap(api.GET('/api/v2/workspace/stats')) });
  const members = useQuery({
    queryKey: ['members', { page: 1, page_size: 100 }],
    queryFn: () => unwrap(api.GET('/api/v2/members', { params: { query: { page: 1, page_size: 100 } } })),
    enabled: canReadMembers
  });

  const organizationName = me.organization?.name ?? '';
  const counts = stats.data?.stats;

  return (
    <div className="mx-auto max-w-[87.5rem]">
      <span className="inline-flex max-w-full items-center gap-2 rounded-full border border-blue-200 bg-highlight/35 px-3 py-1 text-[0.6875rem] font-bold tracking-wider text-blue-800 uppercase">
        <span className="h-1.5 w-1.5 flex-none rounded-full bg-blue-600" aria-hidden />
        <span className="truncate">{organizationName}</span>
      </span>
      <h1 className="mt-3 text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">
        {greeting(new Date().getHours())}, {fullName(me.user)}
      </h1>
      <p className="mt-1.5 text-[0.9375rem] text-gray-600">Your workspace at a glance: its content, recent query health and its members.</p>
      <hr className="my-6 border-gray-200" />

      {stats.isError ? (
        <div className="rounded-2xl border border-gray-200 bg-white">
          <CardError onRetry={() => void stats.refetch()} />
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          {COUNTS.map((item) => (
            <CountCard key={item.key} label={item.label} icon={item.icon} caption={item.caption} value={counts ? counts[item.key] : null} />
          ))}
        </div>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card
          title="Query activity"
          pill="30 DAYS"
          subtitle="Each day's queries, the ones that worked and the ones that failed"
          className="lg:col-span-2"
          action={
            <div className="inline-flex rounded-lg border border-gray-200 p-0.5" role="group" aria-label="Lines shown">
              {OUTCOMES.map((outcome) => (
                <button
                  key={outcome.key}
                  type="button"
                  aria-pressed={shown[outcome.key]}
                  onClick={() => setShown((current) => ({ ...current, [outcome.key]: !current[outcome.key] }))}
                  className={clsx(
                    'inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-semibold',
                    shown[outcome.key] ? 'bg-gray-100 text-gray-900' : 'text-gray-400 line-through'
                  )}
                >
                  <span className="h-2 w-2 rounded-full" style={{ background: outcome.color, opacity: shown[outcome.key] ? 1 : 0.35 }} aria-hidden />
                  {outcome.label}
                </button>
              ))}
            </div>
          }
        >
          {stats.isError ? <CardError onRetry={() => void stats.refetch()} /> : stats.data ? <ActivityChart activity={stats.data.activity} shown={shown} /> : <Skeleton className="h-64 w-full" />}
        </Card>

        <Card title="Query health" subtitle="Over the past 30 days">
          {stats.isError ? (
            <CardError onRetry={() => void stats.refetch()} />
          ) : stats.data ? (
            <QueryHealth rate={stats.data.success_rate} averageMs={stats.data.average_response_time_ms} refreshedAt={stats.dataUpdatedAt} />
          ) : (
            <div className="space-y-3">
              <Skeleton className="h-28 w-full" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          )}
        </Card>
      </div>

      {canReadMembers && (
        <div className="mt-4 grid gap-4 lg:grid-cols-5">
          <Card title="Members" subtitle="Who joined most recently" className="lg:col-span-3" action={<CardLink to="/app/users">Manage</CardLink>}>
            {members.isError ? (
              <CardError onRetry={() => void members.refetch()} />
            ) : members.data ? (
              <ul className="divide-y divide-gray-100">
                {newestMembers(members.data).map((member) => (
                  <li key={member.id} className="flex items-center gap-3 py-2.5">
                    <span className="grid h-9 w-9 flex-none place-items-center rounded-full bg-blue-600 text-xs font-bold text-white" aria-hidden>
                      {initials(member.first_name, member.last_name)}
                    </span>
                    <span className="min-w-0 flex-1 truncate text-sm font-semibold text-gray-900">
                      {fullName(member)}
                      {member.id === me.user.id && <span className="ml-1 font-normal text-gray-500">(you)</span>}
                    </span>
                    {member.roles.slice(0, 1).map((role) => (
                      <span key={role.id} className="flex-none rounded-full bg-highlight/45 px-2 py-0.5 text-[0.625rem] font-bold tracking-wider text-blue-800 uppercase">
                        {role.name}
                      </span>
                    ))}
                    <span className="hidden flex-none text-xs text-gray-500 sm:inline">{joinedDay.format(new Date(member.joined_at))}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="space-y-3">
                {[0, 1, 2].map((row) => (
                  <Skeleton key={row} className="h-9 w-full" />
                ))}
              </div>
            )}
          </Card>

          <Card title="Access & roles" subtitle="How many people hold each role" className="lg:col-span-2" action={<CardLink to="/app/users/roles">Roles</CardLink>}>
            {members.isError || stats.isError ? (
              <CardError
                onRetry={() => {
                  void members.refetch();
                  void stats.refetch();
                }}
              />
            ) : members.data && counts ? (
              <AccessTiles counts={roleCounts(members.data, counts.roles)} canInvite={can('members.manage')} />
            ) : (
              <Skeleton className="h-36 w-full" />
            )}
          </Card>
        </div>
      )}
    </div>
  );
}

function AccessTiles({ counts, canInvite }: { counts: ReturnType<typeof roleCounts>; canInvite: boolean }): ReactElement {
  const tiles = [
    { label: 'Admins', value: counts.admins },
    { label: 'Members', value: counts.members },
    { label: 'Custom roles', value: counts.customRoles }
  ];
  return (
    <>
      <div className="grid grid-cols-3 gap-2">
        {tiles.map((tile) => (
          <div key={tile.label} className="rounded-xl border border-gray-200 px-3 py-3 text-center">
            <p className="text-2xl font-extrabold text-gray-900">{tile.value}</p>
            <p className={clsx('mt-1', labelClass)}>{tile.label}</p>
          </div>
        ))}
      </div>
      {canInvite && (
        <div className="mt-3 flex items-center gap-3 rounded-xl border border-gray-200 p-3">
          <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-blue-600 text-white">
            <Mail className="h-4 w-4" aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-bold text-gray-900">Invite people</p>
            <p className="text-xs text-gray-500">Bring in colleagues and share boards and datasets with them.</p>
          </div>
          {/* Opens Team & roles with the Invite User dialog (plan 07, 3.4). */}
          <Link to="/app/users?invite=1" className="inline-flex h-8 flex-none items-center rounded-full bg-blue-600 px-3.5 text-xs font-semibold text-white hover:bg-blue-700">
            Invite
          </Link>
        </div>
      )}
    </>
  );
}
