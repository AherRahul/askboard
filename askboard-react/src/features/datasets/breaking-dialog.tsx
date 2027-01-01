/**
 * The breaking-change dialog (plan 03, 3.16 and 3.23): shown when saving a new source, or syncing
 * columns, would remove or retype columns that charts, boards, formulas or access rules use.
 * Nothing is saved until "Save anyway" (or "Sync anyway") resends with confirm_breaking.
 */
import { ReactElement } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { breakingTitle, IReport } from './datasets-logic';

interface IBreakingProps {
  report: IReport | null;
  action: 'save' | 'sync';
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

function Group({ title, names }: { title: string; names: string[] }): ReactElement | null {
  if (names.length === 0) return null;
  return (
    <div>
      <p className="text-sm font-bold text-gray-900">{title}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-gray-700">
        {names.map((name, index) => (
          <li key={`${name}-${index}`}>{name}</li>
        ))}
      </ul>
    </div>
  );
}

export default function BreakingDialog({ report, action, busy, onCancel, onConfirm }: IBreakingProps): ReactElement {
  const columns = report
    ? [
        ...report.removed.map((column) => `${column.column_name}: removed`),
        ...report.typeChanged.map((column) => `${column.column_name}: ${column.old_type} → ${column.new_type}`)
      ]
    : [];
  return (
    <Dialog open={report !== null} onOpenChange={(open) => !open && !busy && onCancel()}>
      <DialogContent title={report ? breakingTitle(report, action) : ''} width="max-w-[32.5rem]">
        <div className="min-h-0 space-y-4 overflow-y-auto px-6 pt-4">
          {columns.length > 0 && (
            <div>
              <p className="text-sm text-gray-700">These columns would disappear or change type:</p>
              <ul className="mt-1.5 space-y-0.5 font-mono text-[0.8125rem] text-gray-900">
                {columns.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </div>
          )}
          {report && (
            <>
              <Group title="Charts" names={report.charts.map((item) => item.name)} />
              <Group title="Boards" names={report.dashboards.map((item) => item.name)} />
              <Group title="Calculated columns" names={report.calculated.map((item) => item.name)} />
              <Group title="Access rules" names={report.policies.map((item) => item.name)} />
            </>
          )}
        </div>
        <div className="flex flex-none justify-end gap-3 px-6 pt-6 pb-6">
          <DialogClose asChild>
            <Button variant="soft" disabled={busy}>
              Cancel
            </Button>
          </DialogClose>
          <Button variant="danger" loading={busy} onClick={onConfirm}>
            {action === 'sync' ? 'Sync anyway' : 'Save anyway'}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
