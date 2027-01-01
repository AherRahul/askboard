/**
 * Access rules (plan 07, 3.11): /app/security-policies, the first security tab.
 *
 * The header and "+ New rule" (for those who may manage rules), a search card ("{n} of {total}
 * rules"), then two columns: the rules (Row-Level / Column-Level switch, a status filter, the sort, the
 * table with hover actions, and its footer: the page's range, "1-10 of 23 rules", and the pager) and the Security Health card. "Who's covered" sits at the right of the
 * tab row. Search, filter, sort and paging happen here: the API sends every rule at once.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Filter,
  Lock,
  Pencil,
  Plus,
  Power,
  Search,
  ShieldCheck,
  Table2,
  Trash2,
  Users
} from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { TextInput } from '../../shared/ui/field';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { pageCount } from '../../shared/utils/paging';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { DATASETS_KEY } from '../datasets/datasets-api';
import { useSession } from '../session/session';
import { PolicyDialog, PolicyDialogMode } from './policy-dialog';
import {
  appliedChips,
  coveredNames,
  FILTER_OPTIONS,
  healthSentence,
  matchesSearch,
  modifiedParts,
  pageOf,
  PAGE_SIZE,
  PolicyType,
  rowStatus,
  ruleSummary,
  showingText,
  SORT_OPTIONS,
  SortKey,
  StatusFilter,
  visiblePolicies
} from './rls-logic';
import SecurityTabs from './security-tabs';
import {
  deletePolicy,
  duplicatePolicy,
  Policy,
  POLICIES_KEY,
  SecurityHealth,
  updatePolicy,
  usePolicies,
  usePolicyOptions,
  useSecurityHealth
} from './security-api';
import { WhosCoveredDialog } from './whos-covered-dialog';

const INTRO =
  'Decide what each role or member may see in a dataset, row by row and column by column. A rule applies to the roles or members you pick, or to everyone, and AI answers, charts, exports and previews all follow it.';
const COLUMNS = ['Rule name', 'Target dataset', 'Applied to', 'Status', 'Last modified', 'Actions'];

export default function RlsPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('security_policies.manage');
  const policies = usePolicies();
  const health = useSecurityHealth();
  const options = usePolicyOptions();
  const queryClient = useQueryClient();

  const [query, setQuery] = useState('');
  const [type, setType] = useState<PolicyType>('rls');
  const [filter, setFilter] = useState<StatusFilter>('all');
  const [sort, setSort] = useState<SortKey>('modified');
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<PolicyDialogMode | null>(null);
  const [deleting, setDeleting] = useState<Policy | null>(null);
  const [covered, setCovered] = useState(false);

  const all = policies.data ?? [];
  // The search card counts every policy the search matches, of either type.
  const matching = all.filter((policy) => matchesSearch(policy, query));
  const rows = visiblePolicies(all, { type, filter, query, sort });
  const pages = pageCount(PAGE_SIZE, rows.length);
  const current = Math.min(page, pages);
  const shown = pageOf(rows, current);

  /** Every list, the health card, the report and the datasets' column lists change together. */
  const refresh = async (): Promise<void> => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: POLICIES_KEY }),
      queryClient.invalidateQueries({ queryKey: DATASETS_KEY })
    ]);
  };

  const run = async (work: () => Promise<unknown>, done: string): Promise<void> => {
    try {
      await work();
      toast.success(done);
      await refresh();
    } catch (caught) {
      toast.error(caught);
    }
  };

  const resetPage =
    <T,>(set: (value: T) => void) =>
    (value: T) => {
      set(value);
      setPage(1);
    };

  return (
    <>
      <SecurityTabs
        right={
          <Button variant="outline" disabled={!options.data} onClick={() => setCovered(true)}>
            <Users className="h-4 w-4" aria-hidden />
            Who&apos;s covered
          </Button>
        }
      />
      <div className="mx-auto max-w-[87.5rem]">
        <header className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-3xl min-w-0">
            <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Access rules</h1>
            <p className="mt-2 text-[0.9375rem] leading-relaxed text-gray-600">{INTRO}</p>
          </div>
          {canManage && (
            <Button size="lg" disabled={!options.data} onClick={() => setDialog({ kind: 'create' })}>
              <Plus className="h-4 w-4" aria-hidden />
              New rule
            </Button>
          )}
        </header>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white p-4">
          <div className="w-full max-w-md">
            <TextInput
              icon={Search}
              value={query}
              placeholder="Search rules..."
              aria-label="Search rules"
              className="!rounded-full !border-blue-300"
              onChange={(event) => resetPage(setQuery)(event.target.value)}
            />
          </div>
          <p className="text-sm font-semibold text-gray-700">
            {matching.length} of {all.length} rules
          </p>
        </div>

        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
          <section aria-label="Access rules" className="min-w-0 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white p-2">
              <div role="tablist" aria-label="Rule type" className="flex rounded-lg bg-gray-100 p-1">
                {(
                  [
                    ['rls', 'Row-Level Rules'],
                    ['cls', 'Column-Level Rules']
                  ] as const
                ).map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    role="tab"
                    aria-selected={type === value}
                    onClick={() => resetPage(setType)(value)}
                    className={clsx(
                      'rounded-md px-4 py-2 text-sm font-semibold transition-colors',
                      type === value ? 'bg-white text-blue-700 shadow-xs' : 'text-gray-600 hover:text-gray-900'
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap items-center gap-3 pr-2">
                <div className="flex items-center gap-1.5">
                  <Filter className="h-4 w-4 text-gray-500" aria-hidden />
                  <div className="w-36">
                    <Select
                      aria-label="Filter"
                      value={filter}
                      options={FILTER_OPTIONS}
                      onChange={(value) => resetPage(setFilter)(value as StatusFilter)}
                      className="!h-9 !rounded-full text-sm"
                    />
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-sm whitespace-nowrap text-gray-600">Sort by:</span>
                  <div className="w-44">
                    <Select
                      aria-label="Sort by"
                      value={sort}
                      options={SORT_OPTIONS}
                      onChange={(value) => setSort(value as SortKey)}
                      className="!h-9 text-sm"
                    />
                  </div>
                </div>
              </div>
            </div>

            <div className="overflow-clip rounded-2xl border border-gray-200 bg-white">
              <div className="relative overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead className="bg-gray-50 text-xs font-semibold tracking-wide text-gray-600 uppercase">
                    <tr>
                      {COLUMNS.map((label) => (
                        <th key={label} className={clsx('px-5 py-3.5', label === 'Actions' && 'text-right')}>
                          {label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {policies.isLoading ? (
                      [0, 1, 2].map((index) => (
                        <tr key={index}>
                          <td colSpan={COLUMNS.length} className="px-5 py-3">
                            <Skeleton className="h-10" />
                          </td>
                        </tr>
                      ))
                    ) : policies.isError ? (
                      <tr>
                        <td colSpan={COLUMNS.length} className="px-5 py-10 text-center">
                          <p role="alert" className="text-sm text-red-700">
                            {policies.error.message}
                          </p>
                          <Button variant="outline" size="sm" className="mt-3" onClick={() => void policies.refetch()}>
                            Try again
                          </Button>
                        </td>
                      </tr>
                    ) : shown.length === 0 ? (
                      <tr>
                        <td
                          colSpan={COLUMNS.length}
                          className="px-5 py-12 text-center text-[0.9375rem] font-medium text-gray-700"
                        >
                          No access rules found.
                        </td>
                      </tr>
                    ) : (
                      shown.map((policy) => (
                        <PolicyRow
                          key={policy.id}
                          policy={policy}
                          canManage={canManage}
                          onEdit={() => setDialog({ kind: 'edit', policy })}
                          onDuplicate={() => void run(() => duplicatePolicy(policy.id), 'Rule duplicated as a draft.')}
                          onToggle={() =>
                            void run(
                              () =>
                                updatePolicy(policy.id, { status: policy.status === 'active' ? 'draft' : 'active' }),
                              policy.status === 'active' ? 'Rule switched off.' : 'Rule switched on.'
                            )
                          }
                          onDelete={() => setDeleting(policy)}
                        />
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              <ListFooter
                variant="card"
                className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-100 bg-gray-50 px-5 py-3"
              >
                <p className="text-sm font-semibold text-gray-700">{showingText(current, rows.length)}</p>
                <Pager page={current} pages={pages} onPage={setPage} />
              </ListFooter>
            </div>
          </section>

          <HealthCard
            health={health.data}
            loading={health.isLoading}
            error={health.isError ? health.error.message : null}
          />
        </div>

        {dialog && options.data && (
          <PolicyDialog mode={dialog} options={options.data} onClose={() => setDialog(null)} />
        )}
        {covered && options.data && <WhosCoveredDialog options={options.data} onClose={() => setCovered(false)} />}
        {deleting && (
          <ConfirmDialog
            title={`Delete ${deleting.name}?`}
            body="Members it covers see these rows and columns again."
            confirm="Delete rule"
            onClose={() => setDeleting(null)}
            onConfirm={async () => {
              await run(() => deletePolicy(deleting.id), 'Rule deleted.');
              setDeleting(null);
            }}
          />
        )}
      </div>
    </>
  );
}

// ── One row ─────────────────────────────────────────────────────────────────────────────────────

const STATUS_PILL = {
  active: { label: 'Active', className: 'bg-emerald-50 text-emerald-700', dot: 'bg-emerald-500' },
  draft: { label: 'Draft', className: 'bg-gray-100 text-gray-600', dot: 'bg-gray-400' },
  broken: { label: "Can't be applied", className: 'bg-red-50 text-red-700', dot: 'bg-red-500' }
};

function PolicyRow({
  policy,
  canManage,
  onEdit,
  onDuplicate,
  onToggle,
  onDelete
}: {
  policy: Policy;
  canManage: boolean;
  onEdit: () => void;
  onDuplicate: () => void;
  onToggle: () => void;
  onDelete: () => void;
}): ReactElement {
  const status = rowStatus(policy);
  const pill = STATUS_PILL[status];
  const chips = appliedChips(policy);
  const [day, time] = modifiedParts(policy.updated_at);
  const summary = ruleSummary(policy);

  return (
    <tr
      className={clsx('group align-top', canManage && 'cursor-pointer hover:bg-gray-50/70')}
      onClick={canManage ? onEdit : undefined}
    >
      <td className="max-w-[18rem] px-5 py-4">
        <div className="flex min-w-0 gap-2.5">
          <Lock className="mt-0.5 h-4 w-4 flex-none text-blue-600" aria-hidden />
          <div className="min-w-0">
            <p className="font-bold break-words text-gray-900">{policy.name}</p>
            {summary && (
              <p className="mt-1 truncate font-mono text-xs text-gray-500" title={summary}>
                {summary}
              </p>
            )}
          </div>
        </div>
      </td>
      <td className="px-5 py-4">
        <span className="inline-flex max-w-[12rem] min-w-0 items-center gap-1.5 font-mono text-[0.8125rem] text-gray-800">
          <Table2 className="h-4 w-4 flex-none text-gray-500" aria-hidden />
          <span className="truncate" title={policy.dataset.name}>
            {policy.dataset.name}
          </span>
        </span>
      </td>
      <td className="px-5 py-4">
        {chips.length === 0 ? (
          <span className="text-gray-400">Nobody</span>
        ) : (
          <div className="flex flex-wrap gap-1" title={coveredNames(policy).join(', ')}>
            {chips.map((chip) => (
              <span
                key={chip.key}
                title={chip.title}
                className={clsx(
                  'grid h-7 min-w-7 place-items-center rounded-full bg-gray-100 px-1.5 text-[0.6875rem] font-bold text-gray-700',
                  chip.key === 'everyone' && 'px-2.5'
                )}
              >
                {chip.label}
              </span>
            ))}
          </div>
        )}
      </td>
      <td className="px-5 py-4">
        <span
          className={clsx(
            'inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap',
            pill.className
          )}
          title={
            status === 'broken'
              ? `Can't be applied: ${policy.invalid_reason ?? "it can't be checked"}. It lets nothing through.`
              : undefined
          }
        >
          <span className={clsx('h-1.5 w-1.5 rounded-full', pill.dot)} aria-hidden />
          {pill.label}
        </span>
      </td>
      <td className="px-5 py-4 font-mono text-[0.8125rem] whitespace-nowrap text-gray-700">
        <p>{day}</p>
        <p>{time}</p>
      </td>
      <td className="px-5 py-3 text-right">
        {canManage && (
          // Shown on hover (and to the keyboard); clicks here don't open the row.
          <div
            className="inline-flex gap-0.5 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100"
            onClick={(event) => event.stopPropagation()}
          >
            <IconAction tip="Edit" name={policy.name} onClick={onEdit}>
              <Pencil className="h-4 w-4" />
            </IconAction>
            <IconAction tip="Duplicate" name={policy.name} onClick={onDuplicate}>
              <Copy className="h-4 w-4" />
            </IconAction>
            <IconAction
              tip={policy.status === 'active' ? 'Switch off' : 'Switch on'}
              name={policy.name}
              onClick={onToggle}
            >
              <Power className={clsx('h-4 w-4', policy.status === 'active' && 'text-emerald-600')} />
            </IconAction>
            <IconAction tip="Delete" name={policy.name} onClick={onDelete} danger>
              <Trash2 className="h-4 w-4" />
            </IconAction>
          </div>
        )}
      </td>
    </tr>
  );
}

/** An icon button in the ACTIONS cell: the tooltip says the action, the label adds the rule's name. */
function IconAction({
  tip,
  name,
  onClick,
  danger = false,
  children
}: {
  tip: string;
  name: string;
  onClick: () => void;
  danger?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <button
      type="button"
      aria-label={`${tip} ${name}`}
      title={tip}
      onClick={onClick}
      className={clsx(
        'grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100',
        danger ? 'hover:text-red-600' : 'hover:text-gray-900'
      )}
    >
      {children}
    </button>
  );
}

// ── Security Health (3.11, 4.9) ─────────────────────────────────────────────────────────────────

function HealthCard({
  health,
  loading,
  error
}: {
  health: SecurityHealth | undefined;
  loading: boolean;
  error: string | null;
}): ReactElement {
  return (
    <aside aria-label="Security Health" className="h-fit rounded-2xl border border-gray-200 bg-white p-6">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-gray-900">Security Health</h2>
        <ShieldCheck className="h-5 w-5 text-blue-600" aria-hidden />
      </div>
      {loading ? (
        <div className="mt-4 space-y-3">
          <Skeleton className="h-9 w-24" />
          <Skeleton className="h-10" />
          <Skeleton className="h-16" />
        </div>
      ) : error || !health ? (
        <p role="alert" className="mt-4 text-sm text-red-700">
          {error ?? "Security Health couldn't be loaded."}
        </p>
      ) : (
        <>
          <p className="mt-3 text-[2rem] leading-none font-bold text-gray-900">{health.coverage_percent}%</p>
          <p className="mt-3 text-[0.8125rem] leading-relaxed text-gray-600">
            <HealthSentence protectedCount={health.datasets_protected} total={health.datasets_total} /> Rules that
            can&apos;t be applied don&apos;t count.
          </p>
          <div className="mt-4 grid grid-cols-3 gap-2">
            <Tile label="Row rules" value={health.rules_row} />
            <Tile label="Column rules" value={health.rules_column} />
            <Tile label="Drafts" value={health.rules_draft} />
          </div>
          <HealthStatus health={health} />
        </>
      )}
    </aside>
  );
}

/** The sentence with its two numbers in bold, worded by `healthSentence`. */
function HealthSentence({ protectedCount, total }: { protectedCount: number; total: number }): ReactElement {
  const words = healthSentence(protectedCount, total).split(' ');
  // "{n} of {total} ..." -> the first and third words are the numbers.
  return (
    <>
      <strong className="text-gray-900">{words[0]}</strong> {words[1]}{' '}
      <strong className="text-gray-900">{words[2]}</strong> {words.slice(3).join(' ')}
    </>
  );
}

function Tile({ label, value }: { label: string; value: number }): ReactElement {
  return (
    <div className="rounded-lg bg-gray-50 px-2 py-2.5 text-center">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="mt-1 font-mono text-sm font-bold text-gray-900">{value}</p>
    </div>
  );
}

function HealthStatus({ health }: { health: SecurityHealth }): ReactElement {
  const warnings: ReactNode[] = [
    ...health.rules_broken.map((rule) => (
      <>
        <strong>{rule.name}</strong> can&apos;t be applied: {rule.reason}. It lets nothing through.
      </>
    )),
    ...health.unprotected_siblings.map((sibling) => (
      <>
        <strong>{sibling.dataset_name}</strong> reads the same table as <strong>{sibling.sibling_of_name}</strong> but
        has none of its rules.
      </>
    )),
    ...health.unprotected_sensitive_datasets.map((dataset) => (
      <>
        <strong>{dataset.name}</strong> has columns marked as personal data but no rules.
      </>
    ))
  ];
  if (warnings.length === 0) {
    return (
      <p className="mt-4 flex items-center gap-1.5 text-[0.8125rem] text-emerald-700">
        <CheckCircle2 className="h-4 w-4 flex-none" aria-hidden />
        No problems found with active rules.
      </p>
    );
  }
  return (
    <ul className="mt-4 space-y-2">
      {warnings.map((warning, index) => (
        <li key={index} className="flex gap-1.5 text-[0.8125rem] leading-snug text-amber-700">
          <AlertTriangle className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
          <span>{warning}</span>
        </li>
      ))}
    </ul>
  );
}
