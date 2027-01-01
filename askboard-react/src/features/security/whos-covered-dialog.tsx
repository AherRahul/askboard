/**
 * Who's covered (plan 07, 3.13): "Who the rules limit". Pick a dataset (the first by default) and see each member
 * an active rule on it covers: their roles, the row rules that apply ("Sees nothing" in red when a rule that can't
 * be applied, or a variable with no value, blocks every row) and the columns hidden from them. Pages of 50.
 */
import { ReactElement, useState } from 'react';
import { Select } from '../../shared/ui/controls';
import { FieldLabel } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { initials } from '../../shared/utils/people';
import { pageCount } from '../../shared/utils/paging';
import { coverageFooter } from './rls-logic';
import { PolicyOptions, REPORT_PAGE_SIZE, useCoverageReport } from './security-api';

const EMPTY = 'No rule limits anyone here, so every member sees all rows and columns of this dataset.';

export function WhosCoveredDialog({ options, onClose }: { options: PolicyOptions; onClose: () => void }): ReactElement {
  const [datasetId, setDatasetId] = useState<number>(options.datasets[0]?.id ?? 0);
  const [page, setPage] = useState(1);
  const report = useCoverageReport(datasetId, page);
  const rows = report.data?.data ?? [];
  const meta = report.data?.meta;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="Who the rules limit" width="max-w-[48rem]">
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-6">
          <FieldLabel htmlFor="covered-dataset">Dataset</FieldLabel>
          {options.datasets.length === 0 ? (
            <p className="text-sm text-gray-600">There are no datasets yet.</p>
          ) : (
            <Select
              id="covered-dataset"
              value={datasetId ? String(datasetId) : ''}
              options={options.datasets.map((dataset) => ({ value: String(dataset.id), label: dataset.name }))}
              onChange={(value) => {
                setDatasetId(Number(value));
                setPage(1);
              }}
            />
          )}

          <div className="mt-4">
            {report.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-10" />
                <Skeleton className="h-10" />
              </div>
            ) : report.isError ? (
              <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                {report.error.message}
              </p>
            ) : datasetId && rows.length === 0 ? (
              <p className="text-[0.9375rem] text-gray-600">{EMPTY}</p>
            ) : rows.length > 0 ? (
              <div className="overflow-x-auto rounded-lg border border-gray-200">
                <table className="min-w-full text-left text-sm">
                  <thead className="bg-gray-50 text-xs font-semibold tracking-wide text-gray-600 uppercase">
                    <tr>
                      <th className="px-4 py-3">Member</th>
                      <th className="px-4 py-3">Roles</th>
                      <th className="px-4 py-3">Row rules</th>
                      <th className="px-4 py-3">Hidden columns</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {rows.map((row) => {
                      const [first = '', ...rest] = row.user.name.split(' ');
                      return (
                        <tr key={row.user.id} className="align-top">
                          <td className="px-4 py-3">
                            <div className="flex min-w-0 items-center gap-2.5">
                              <span className="grid h-8 w-8 flex-none place-items-center rounded-full bg-blue-50 text-xs font-bold text-blue-800">
                                {initials(first, rest.join(' '))}
                              </span>
                              <div className="min-w-0">
                                <p className="truncate font-semibold text-gray-900">{row.user.name}</p>
                                <p className="truncate text-xs text-gray-500">{row.user.email}</p>
                              </div>
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {row.roles.map((role) => (
                                <span
                                  key={role}
                                  className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-700"
                                >
                                  {role}
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="px-4 py-3 text-gray-800">
                            {row.sees_nothing && <p className="font-semibold text-red-600">Sees nothing</p>}
                            {row.row_policies.length > 0
                              ? row.row_policies.map((policy) => <p key={policy.id}>{policy.name}</p>)
                              : !row.sees_nothing && <span className="text-gray-400">None</span>}
                          </td>
                          <td className="px-4 py-3 font-mono text-[0.8125rem] text-gray-800">
                            {row.hidden_columns.length > 0 ? (
                              row.hidden_columns.join(', ')
                            ) : (
                              <span className="font-sans text-gray-400">None</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>

          {meta && rows.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm font-semibold text-gray-700">{coverageFooter(meta.total, meta.members)}</p>
              {meta.total > REPORT_PAGE_SIZE && (
                <Pager page={page} pages={pageCount(REPORT_PAGE_SIZE, meta.total)} onPage={setPage} />
              )}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
