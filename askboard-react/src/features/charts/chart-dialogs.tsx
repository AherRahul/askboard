/**
 * The Charts page's two small dialogs (plan 04, 3.1):
 *
 * - "Delete chart?": reads where the chart is used first. Unused: Cancel and Delete. Used on a board,
 *   in an alert or an automation: the places are listed, they lose the chart, and "Delete anyway" forces it.
 * - "Where it's used" (the flow icon): the boards, alerts and automations from the dependencies call.
 */
import { useQuery } from '@tanstack/react-query';
import { LayoutDashboard, Bell, Workflow } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { FormAlert } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ChartDependencies, chartKeys, deleteChart, getDependencies } from './charts-api';

interface IChartRef {
  id: number;
  name: string;
}

const GROUPS = [
  { key: 'dashboards', label: 'Boards', icon: LayoutDashboard },
  { key: 'alerts', label: 'Alerts', icon: Bell },
  { key: 'workflows', label: 'Automations', icon: Workflow }
] as const;

function UsageList({ deps }: { deps: ChartDependencies }): ReactElement {
  const groups = GROUPS.filter((group) => deps[group.key].count > 0);
  if (groups.length === 0) {
    return <p className="text-sm text-gray-600">Not on a board or in an alert.</p>;
  }
  return (
    <div className="space-y-3">
      {groups.map((group) => {
        const Icon = group.icon;
        return (
          <section key={group.key}>
            <h3 className="text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase">
              {group.label} ({deps[group.key].count})
            </h3>
            <ul className="mt-1.5 space-y-1">
              {deps[group.key].items.map((item) => (
                <li key={item.id} className="flex items-center gap-2 text-sm text-gray-800">
                  <Icon className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                  <span className="truncate">{item.name}</span>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

function useDeps(chart: IChartRef | null) {
  return useQuery({
    queryKey: chartKeys.dependencies(chart?.id ?? 0),
    queryFn: () => getDependencies(chart?.id ?? 0),
    enabled: chart !== null,
    staleTime: 0
  });
}

export function DeleteChartDialog({
  chart,
  onClose,
  onDeleted
}: {
  chart: IChartRef | null;
  onClose: () => void;
  onDeleted: () => void;
}): ReactElement {
  const deps = useDeps(chart);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inUse = deps.data ? !deps.data.can_delete_without_force : false;

  const remove = (): void => {
    if (!chart) return;
    setBusy(true);
    setError(null);
    deleteChart(chart.id, inUse)
      .then(() => {
        toast.success('Chart deleted');
        onDeleted();
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setBusy(false));
  };

  return (
    <Dialog open={chart !== null} onOpenChange={(open) => !open && !busy && onClose()}>
      <DialogContent
        title="Delete chart?"
        description={chart ? `"${chart.name}" will be deleted. This can't be undone.` : undefined}
      >
        <div className="space-y-4 px-6 pt-4">
          {deps.isPending ? (
            <p className="flex items-center gap-2 text-sm text-gray-600">
              <Spinner className="h-4 w-4" /> Checking where it's used...
            </p>
          ) : deps.data && inUse ? (
            <>
              <p className="text-sm text-gray-700">
                This chart is in use. Deleting it removes its tile from these boards and turns these alerts off.
              </p>
              <UsageList deps={deps.data} />
            </>
          ) : null}
          <FormAlert>{error ?? (deps.isError ? deps.error.message : null)}</FormAlert>
        </div>
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" loading={busy} disabled={deps.isPending} onClick={remove}>
            {inUse ? 'Delete anyway' : 'Delete'}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function UsageDialog({ chart, onClose }: { chart: IChartRef | null; onClose: () => void }): ReactElement {
  const deps = useDeps(chart);
  return (
    <Dialog open={chart !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Where it's used" description={chart?.name}>
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-6">
          {deps.isPending ? (
            <Spinner className="h-5 w-5" />
          ) : deps.isError ? (
            <FormAlert>{deps.error.message}</FormAlert>
          ) : (
            <UsageList deps={deps.data} />
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
