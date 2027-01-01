/**
 * The Settings tab (plan 03, 3.21): profile and ownership, limits and freshness, and filter
 * autocomplete, in a two-column grid. Every field goes into the page's draft (the unsaved bar saves).
 */
import clsx from 'clsx';
import { TriangleAlert } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { Checkbox, Select } from '../../shared/ui/controls';
import { FieldError } from '../../shared/ui/field';
import { Dataset } from './datasets-api';
import { CERTIFICATIONS, freshnessHelp, freshnessOptions, IDraft } from './datasets-logic';
import { LABEL } from './dataset-visuals';
import { Card } from './source-tab';

interface ISettingsTabProps {
  dataset: Dataset;
  draft: IDraft;
  onDraft: (patch: Partial<IDraft>) => void;
  errors: Record<string, string>;
  canManage: boolean;
}

function Field({
  id,
  label,
  error,
  help,
  className,
  children
}: {
  id: string;
  label: string;
  error?: string;
  help?: ReactNode;
  className?: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div className={clsx('min-w-0', className)}>
      <label htmlFor={id} className={clsx(LABEL, 'mb-1.5 block')}>
        {label}
      </label>
      {children}
      {error ? <FieldError>{error}</FieldError> : help ? <p className="mt-1.5 text-xs text-gray-500">{help}</p> : null}
    </div>
  );
}

const INPUT = 'h-10 w-full text-sm';

export default function SettingsTab({ dataset, draft, onDraft, errors, canManage }: ISettingsTabProps): ReactElement {
  const readOnly = !canManage;
  const imported = draft.query_mode === 'import';

  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <div className="space-y-4">
        <Card title="Profile and ownership" subtitle="Details that help people find this dataset and rely on it.">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="settings-description" label="Description" error={errors.description} className="sm:col-span-2">
              <textarea
                id="settings-description"
                rows={4}
                maxLength={2000}
                value={draft.description}
                onChange={(event) => onDraft({ description: event.target.value })}
                readOnly={readOnly}
                className="w-full resize-y text-sm"
              />
            </Field>
            <Field id="settings-owner" label="Business owner" error={errors['extra_json.business_owner']}>
              <input
                id="settings-owner"
                value={draft.business_owner}
                onChange={(event) => onDraft({ business_owner: event.target.value })}
                placeholder="e.g. Analytics Engineering"
                maxLength={255}
                readOnly={readOnly}
                className={INPUT}
              />
            </Field>
            <Field id="settings-docs" label="Documentation URL" error={errors['extra_json.documentation_url']}>
              <input
                id="settings-docs"
                type="url"
                value={draft.documentation_url}
                onChange={(event) => onDraft({ documentation_url: event.target.value })}
                placeholder="https://docs.example.com/dataset"
                readOnly={readOnly}
                className={clsx(INPUT, errors['extra_json.documentation_url'] && '!border-red-500')}
              />
            </Field>
            <Field id="settings-tags" label="Tags" error={errors['extra_json.tags']}>
              <input
                id="settings-tags"
                value={draft.tags}
                onChange={(event) => onDraft({ tags: event.target.value })}
                placeholder="sales, revenue"
                readOnly={readOnly}
                className={INPUT}
              />
            </Field>
            <Field id="settings-certification" label="Certification" error={errors['extra_json.certification']}>
              <Select
                id="settings-certification"
                value={draft.certification}
                options={CERTIFICATIONS.map((option) => ({ value: option.value, label: option.label }))}
                onChange={(value) => onDraft({ certification: value })}
                disabled={readOnly}
                className="!h-10 !text-sm"
              />
            </Field>
          </div>
        </Card>

        <Card title="Filter autocomplete" subtitle="The values board filters suggest for this dataset's columns.">
          <Checkbox
            id="settings-autocomplete"
            round
            checked={draft.autocomplete_filters}
            onChange={(checked) => onDraft({ autocomplete_filters: checked })}
            disabled={readOnly}
          >
            Offer matching values in filters as people type
          </Checkbox>
          <div className="mt-4">
            <Field
              id="settings-predicate"
              label="Only suggest values where"
              error={errors.autocomplete_query_predicate}
            >
              <textarea
                id="settings-predicate"
                rows={2}
                value={draft.autocomplete_query_predicate}
                onChange={(event) => onDraft({ autocomplete_query_predicate: event.target.value })}
                placeholder="e.g. is_active = true AND status = 'COMPLETE'"
                disabled={!draft.autocomplete_filters}
                readOnly={readOnly}
                className="w-full resize-y font-mono text-[0.8125rem] disabled:bg-gray-50 disabled:text-gray-400"
              />
            </Field>
          </div>
        </Card>
      </div>

      <Card
        title="Limits and freshness"
        subtitle="Limits on previews and chart queries, and how long results are reused."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="settings-preview-limit" label="Preview row limit" error={errors['extra_json.preview_row_limit']}>
            <input
              id="settings-preview-limit"
              type="number"
              min={1}
              max={1000}
              value={draft.preview_row_limit}
              onChange={(event) => onDraft({ preview_row_limit: event.target.value })}
              placeholder="100"
              readOnly={readOnly}
              className={clsx(INPUT, errors['extra_json.preview_row_limit'] && '!border-red-500')}
            />
          </Field>
          <Field id="settings-chart-limit" label="Chart row limit" error={errors['extra_json.chart_row_limit']}>
            <input
              id="settings-chart-limit"
              type="number"
              min={1}
              value={draft.chart_row_limit}
              onChange={(event) => onDraft({ chart_row_limit: event.target.value })}
              placeholder="10000"
              readOnly={readOnly}
              className={clsx(INPUT, errors['extra_json.chart_row_limit'] && '!border-red-500')}
            />
          </Field>
          <Field
            id="settings-timeout"
            label="Query timeout (seconds)"
            error={errors['extra_json.query_timeout_seconds']}
            help="Queries that take longer are stopped."
          >
            <input
              id="settings-timeout"
              type="number"
              min={1}
              max={3600}
              value={draft.query_timeout_seconds}
              onChange={(event) => onDraft({ query_timeout_seconds: event.target.value })}
              placeholder="120"
              readOnly={readOnly}
              className={clsx(INPUT, errors['extra_json.query_timeout_seconds'] && '!border-red-500')}
            />
          </Field>
          <Field
            id="settings-freshness"
            label="Data freshness"
            error={errors.cache_timeout}
            help={imported ? undefined : freshnessHelp(draft.freshness)}
          >
            {imported ? (
              <p className="text-sm text-gray-500">
                Charts read the last import. Freshness follows the import&apos;s refresh schedule.
              </p>
            ) : (
              <Select
                id="settings-freshness"
                value={draft.freshness}
                options={freshnessOptions(dataset.workspace_freshness_seconds, draft.freshness)}
                onChange={(value) => onDraft({ freshness: value })}
                disabled={readOnly}
                className="!h-10 !text-sm"
              />
            )}
          </Field>
        </div>
        {!imported && draft.freshness === '0' && (
          <p className="mt-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-800">
            <TriangleAlert className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
            Each time someone opens a board, its queries may hit your database. Keep this for data that changes minute
            to minute.
          </p>
        )}
      </Card>
    </div>
  );
}
