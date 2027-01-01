/**
 * The Properties panel (plan 10, 3.23 to 3.27), about 360 px at the right of the builder.
 *
 * Nothing selected: Automation settings, as cards: Publication State, the four counters, Active Connections, Inputs
 * and outputs, Run Controls, Execution Schedule, Failures and retries, and our Advanced card for the settings the
 * original keeps only in its API object.
 *
 * A step selected: Node Name, Description, the configuration section with the catalogue's fields for its type, and
 * Error Handling for processing and output steps.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { ChevronDown, CircleAlert, Plus, SlidersHorizontal, Trash2 } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { requestJson } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldHelp } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import { DRAFT_NOTE, nextLine } from '../schedules/schedule-logic';
import { useBuilder } from './builder-context';
import { iconFor } from './step-icons';
import { ResetStateButton, StepField } from './step-fields';
import {
  AUTO_DISABLE_OPTIONS,
  autoDisableLabel,
  CRON_PLACEHOLDER,
  CUSTOM_PRESET,
  INTERVAL_OPTIONS,
  intervalLabel,
  MANUAL_HELP,
  MANUAL_PRESET,
  NODE_DESCRIPTION_MAX,
  NODE_NAME_MAX,
  OVERLAP_OPTIONS,
  panelFields,
  presetOf,
  publicationOf,
  RETRY_OPTIONS,
  retryLabel,
  retrySentence,
  SCHEDULE_PRESETS,
  SECTION_TITLES,
  SETTINGS_TITLES,
  STEP_RETRY_OPTIONS,
  TIMEOUT_OPTIONS,
  withValue
} from './workflow-forms';
import { countsOf, edgeLabel } from './workflow-graph';
import type { IIssue, IWfNode, IWorkflow, IWorkflowDraft, OverlapPolicy } from './workflow-types';
import { saveSchedule } from './workflows-api';

export interface IPanelActions {
  onPublish: () => void;
  onLifecycle: (action: 'unpublish' | 'pause' | 'resume') => void;
  onValidate: () => void;
  onAddInput: () => void;
  onAddOutput: () => void;
  onAutoConnect: () => void;
  onScheduleSaved: (workflow: IWorkflow) => void;
  onClearSelection: () => void;
}

interface IPanelProps extends IPanelActions {
  workflow: IWorkflow;
  draft: IWorkflowDraft;
  onDraft: (patch: Partial<IWorkflowDraft>) => void;
  selected: IWfNode | null;
  /** The last Validate's problems for each step (by node id), shown at the top of its form. */
  fieldIssues: IIssue[];
  busy: string | null;
}

export default function PropertiesPanel(props: IPanelProps): ReactElement {
  const { selected, onClearSelection } = props;
  return (
    // On a phone the builder stacks its panes (see workflow-builder-page): full width, natural height.
    <aside
      aria-label="Properties"
      className="flex w-full flex-none flex-col border-t border-gray-200 bg-white md:h-full md:min-h-0 md:w-[22.5rem] md:border-t-0 md:border-l"
    >
      <div className="flex flex-none items-start justify-between gap-3 border-b border-gray-200 px-5 py-4">
        <div className="min-w-0">
          <h2 className="text-lg font-bold text-gray-900">Properties</h2>
          <p className="mt-0.5 text-sm text-gray-600">
            {selected ? SETTINGS_TITLES[selected.layer] : 'Automation settings'}
          </p>
        </div>
        <button
          type="button"
          aria-label="Automation settings"
          title="Automation settings"
          onClick={onClearSelection}
          className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-700 hover:bg-gray-100"
        >
          <SlidersHorizontal className="h-4 w-4" aria-hidden />
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">
        {selected ? (
          <NodeForm key={selected.id} node={selected} issues={props.fieldIssues} />
        ) : (
          <WorkflowSettings {...props} />
        )}
      </div>
    </aside>
  );
}

// ── Automation settings ─────────────────────────────────────────────────────────────────────────

function Card({ title, children, aside }: { title?: string; children: ReactNode; aside?: ReactNode }): ReactElement {
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4" aria-label={title}>
      {title && (
        <div className="mb-3 flex items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-gray-900">{title}</h3>
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

function SettingSelect({
  id,
  label,
  value,
  options,
  onChange,
  disabled
}: {
  id: string;
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
  disabled?: boolean;
}): ReactElement {
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-gray-900">
        {label}
      </label>
      <Select
        id={id}
        value={value}
        options={options}
        onChange={onChange}
        disabled={disabled}
        className="!h-10 !text-sm"
      />
    </div>
  );
}

function WorkflowSettings({
  workflow,
  draft,
  onDraft,
  busy,
  onPublish,
  onLifecycle,
  onValidate,
  onAddInput,
  onAddOutput,
  onAutoConnect,
  onScheduleSaved
}: IPanelProps): ReactElement {
  const { graph, dispatch, readOnly } = useBuilder();
  const counts = countsOf(graph);
  const publication = publicationOf(workflow);
  const outputs = graph.nodes.filter((node) => node.layer === 'output');

  return (
    <div className="space-y-4">
      <Card title="Publication State">
        <div className="flex items-center gap-2">
          <span className="rounded-md bg-gray-100 px-2 py-0.5 text-xs font-bold tracking-wide text-gray-800">
            {publication.pill}
          </span>
        </div>
        <p className="mt-2 text-sm text-gray-700">{publication.text}</p>
        {!readOnly && (
          <div className="mt-3 flex flex-wrap gap-2">
            {publication.pill === 'DRAFT' && (
              <Button size="sm" loading={busy === 'publish'} onClick={onPublish}>
                Publish
              </Button>
            )}
            {publication.pill === 'READY' && (
              <Button size="sm" variant="outline" loading={busy === 'pause'} onClick={() => onLifecycle('pause')}>
                Pause
              </Button>
            )}
            {publication.pill === 'PAUSED' && (
              <Button size="sm" loading={busy === 'resume'} onClick={() => onLifecycle('resume')}>
                Resume
              </Button>
            )}
            {publication.pill !== 'DRAFT' && (
              <Button
                size="sm"
                variant="outline"
                loading={busy === 'unpublish'}
                onClick={() => onLifecycle('unpublish')}
              >
                Unpublish
              </Button>
            )}
          </div>
        )}
      </Card>

      <div className="grid grid-cols-2 gap-3" role="group" aria-label="Counts">
        {(
          [
            ['INPUTS', counts.inputs],
            ['STEPS', counts.steps],
            ['OUTPUTS', counts.outputs],
            ['LINKS', counts.links]
          ] as const
        ).map(([label, value]) => (
          <div key={label} className="rounded-xl bg-gray-50 px-4 py-3">
            <p className="text-2xl font-bold text-gray-900">{value}</p>
            <p className="mt-0.5 text-xs font-bold tracking-wide text-gray-600">{label}</p>
          </div>
        ))}
      </div>

      <Card title={`Active Connections (${graph.edges.length})`}>
        {graph.edges.length === 0 ? (
          <p className="text-sm text-gray-600">No links created yet.</p>
        ) : (
          <ul className="space-y-1.5">
            {graph.edges.map((edge) => {
              const label = edgeLabel(graph, edge);
              return (
                <li key={edge.id} className="flex min-w-0 items-center gap-2 rounded-lg bg-gray-50 px-3 py-2">
                  <span className="min-w-0 flex-1 truncate text-sm text-gray-800" title={label}>
                    {label}
                  </span>
                  {!readOnly && (
                    <button
                      type="button"
                      aria-label={`Remove link ${label}`}
                      onClick={() => dispatch({ type: 'remove_edge', id: edge.id })}
                      className="grid h-7 w-7 flex-none place-items-center rounded-md text-gray-600 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden />
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      {!readOnly && (
        <Card title="Inputs and outputs">
          <p className="text-sm text-gray-700">
            Add any number of inputs and outputs. Connect all steps runs every input through the processing steps, then
            sends the result to each output.
          </p>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <Button size="sm" variant="outline" onClick={onAddInput}>
              <Plus className="h-4 w-4" aria-hidden />
              Add Input
            </Button>
            <Button size="sm" variant="outline" onClick={onAddOutput}>
              <Plus className="h-4 w-4" aria-hidden />
              Add Output
            </Button>
          </div>
          <Button size="sm" variant="outline" block className="mt-2" onClick={onAutoConnect}>
            Connect all steps
          </Button>
        </Card>
      )}

      <Card title="Run Controls">
        <p className="text-sm text-gray-700">
          Validate makes sure the automation has inputs and outputs, and that every path between them is connected.
        </p>
        <Button size="sm" variant="outline" block className="mt-3" loading={busy === 'validate'} onClick={onValidate}>
          Validate automation
        </Button>
      </Card>

      <ScheduleCard workflow={workflow} readOnly={readOnly} onSaved={onScheduleSaved} />

      <Card title="Failures and retries">
        <div className="space-y-3">
          <SettingSelect
            id="wf-retries"
            label="Total Retries Allowed"
            value={String(draft.max_retries)}
            options={withValue(RETRY_OPTIONS, draft.max_retries).map((count) => ({
              value: String(count),
              label: retryLabel(count)
            }))}
            onChange={(value) => onDraft({ max_retries: Number(value) })}
            disabled={readOnly}
          />
          <SettingSelect
            id="wf-retry-interval"
            label="Retry Interval"
            value={String(draft.retry_interval_seconds)}
            options={withValue(INTERVAL_OPTIONS, draft.retry_interval_seconds).map((seconds) => ({
              value: String(seconds),
              label: intervalLabel(seconds)
            }))}
            onChange={(value) => onDraft({ retry_interval_seconds: Number(value) })}
            disabled={readOnly || draft.max_retries === 0}
          />
          <p className="text-sm text-gray-700">{retrySentence(draft.max_retries, draft.retry_interval_seconds)}</p>
        </div>
      </Card>

      <AdvancedCard draft={draft} onDraft={onDraft} readOnly={readOnly} outputs={outputs} />
    </div>
  );
}

// ── Execution Schedule ──────────────────────────────────────────────────────────────────────────

interface IPreview {
  description: string;
  next_runs: string[];
  timezone: string;
}

function ScheduleCard({
  workflow,
  readOnly,
  onSaved
}: {
  workflow: IWorkflow;
  readOnly: boolean;
  onSaved: (workflow: IWorkflow) => void;
}): ReactElement {
  const stored = presetOf(workflow.schedule_cron);
  const [preset, setPreset] = useState(stored);
  const [cron, setCron] = useState(workflow.schedule_cron ?? '');
  const [saving, setSaving] = useState(false);
  // Follow a schedule saved elsewhere (the Automation schedule dialog).
  useEffect(() => {
    setPreset(presetOf(workflow.schedule_cron));
    setCron(workflow.schedule_cron ?? '');
  }, [workflow.schedule_cron]);

  const settled = useDebounced(cron.trim(), 300);
  const preview = useQuery({
    queryKey: ['schedule-preview', settled, workflow.timezone],
    queryFn: () =>
      requestJson<IPreview>('POST', '/api/v2/schedules/preview', {
        schedule: settled,
        timezone: workflow.timezone,
        count: 3
      }),
    enabled: preset === CUSTOM_PRESET && settled !== '',
    retry: false
  });

  const save = (schedule: string | null): void => {
    setSaving(true);
    saveSchedule(workflow.id, { enabled: schedule !== null, schedule, timezone: workflow.timezone })
      .then((next) => {
        onSaved(next);
        toast.success('Schedule saved');
      })
      .catch((error: unknown) => {
        toast.error(error);
        setPreset(presetOf(workflow.schedule_cron));
      })
      .finally(() => setSaving(false));
  };

  const onPreset = (value: string): void => {
    setPreset(value);
    if (value === CUSTOM_PRESET) return;
    const chosen = SCHEDULE_PRESETS.find((item) => item.value === value);
    save(value === MANUAL_PRESET ? null : (chosen?.cron ?? null));
  };

  const changedCustom =
    preset === CUSTOM_PRESET && cron.trim() !== '' && cron.trim() !== (workflow.schedule_cron ?? '');
  return (
    <Card title="Execution Schedule" aside={saving ? <Spinner className="h-4 w-4 text-blue-600" /> : undefined}>
      <SettingSelect
        id="wf-schedule-preset"
        label="Schedule Preset"
        value={preset}
        options={SCHEDULE_PRESETS.map(({ value, label }) => ({ value, label }))}
        onChange={onPreset}
        disabled={readOnly || saving}
      />
      {preset === CUSTOM_PRESET && (
        <div className="mt-3">
          <label htmlFor="wf-cron" className="mb-1.5 block text-sm font-medium text-gray-900">
            Cron pattern
          </label>
          <input
            id="wf-cron"
            value={cron}
            disabled={readOnly}
            placeholder={CRON_PLACEHOLDER}
            spellCheck={false}
            onChange={(event) => setCron(event.target.value)}
            className="h-10 w-full font-mono text-sm"
          />
          <div className="mt-2 rounded-lg bg-gray-50 px-3 py-2 text-xs" aria-live="polite">
            {settled === '' ? (
              <p className="text-gray-600">Type a cron pattern, such as 0 2 * * * for every day at 02:00.</p>
            ) : preview.isFetching || settled !== cron.trim() ? (
              <p className="text-gray-600">Checking...</p>
            ) : preview.isError ? (
              <p className="text-red-600">{preview.error.message}</p>
            ) : preview.data ? (
              <>
                <p className="font-semibold text-gray-900">{preview.data.description}</p>
                <p className="mt-0.5 text-gray-600">{nextLine(preview.data.next_runs, preview.data.timezone)}</p>
              </>
            ) : null}
          </div>
          {!readOnly && changedCustom && (
            <Button
              size="sm"
              className="mt-2"
              loading={saving}
              disabled={!preview.data || preview.isError}
              onClick={() => save(cron.trim())}
            >
              Save schedule
            </Button>
          )}
        </div>
      )}
      {preset === MANUAL_PRESET ? (
        <FieldHelp>{MANUAL_HELP}</FieldHelp>
      ) : (
        preset !== CUSTOM_PRESET &&
        workflow.schedule_description && <FieldHelp>{workflow.schedule_description}</FieldHelp>
      )}
      {workflow.schedule_cron && workflow.status === 'draft' && (
        <p className="mt-2 text-xs text-amber-700">{DRAFT_NOTE}</p>
      )}
    </Card>
  );
}

// ── Advanced (settings only seen in the API object) ─────────────────────────────────────────────

function AdvancedCard({
  draft,
  onDraft,
  readOnly,
  outputs
}: {
  draft: IWorkflowDraft;
  onDraft: (patch: Partial<IWorkflowDraft>) => void;
  readOnly: boolean;
  outputs: IWfNode[];
}): ReactElement {
  const [open, setOpen] = useState(false);
  const failureOptions = [
    { value: 'none', label: 'Do nothing' },
    { value: 'notify_owner', label: 'Notify the owner' },
    ...outputs.map((node) => ({ value: node.id, label: `Run ${node.name}` }))
  ];
  const failure = draft.on_failure ?? 'none';
  if (!failureOptions.some((option) => option.value === failure))
    failureOptions.push({ value: failure, label: 'A step that is no longer on the canvas' });

  return (
    <section className="rounded-xl border border-gray-200 bg-white">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="wf-advanced"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center justify-between gap-2 px-4 py-3.5 text-left"
      >
        <span className="text-sm font-bold text-gray-900">Advanced</span>
        <ChevronDown className={clsx('h-4 w-4 text-gray-600 transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      {open && (
        <div id="wf-advanced" className="space-y-3 border-t border-gray-100 px-4 pt-3 pb-4">
          <SettingSelect
            id="wf-overlap"
            label="If the last run is still going"
            value={draft.overlap_policy}
            options={OVERLAP_OPTIONS}
            onChange={(value) => onDraft({ overlap_policy: value as OverlapPolicy })}
            disabled={readOnly}
          />
          <SettingSelect
            id="wf-timeout"
            label="Stop a run after"
            value={String(draft.timeout_seconds)}
            options={withValue(TIMEOUT_OPTIONS, draft.timeout_seconds).map((seconds) => ({
              value: String(seconds),
              label: intervalLabel(seconds)
            }))}
            onChange={(value) => onDraft({ timeout_seconds: Number(value) })}
            disabled={readOnly}
          />
          <SettingSelect
            id="wf-step-retries"
            label="Retries for a failed step"
            value={String(draft.default_node_retries ?? 0)}
            options={withValue(STEP_RETRY_OPTIONS, draft.default_node_retries ?? 0).map((count) => ({
              value: String(count),
              label: retryLabel(count)
            }))}
            onChange={(value) => onDraft({ default_node_retries: Number(value) || null })}
            disabled={readOnly}
          />
          <SettingSelect
            id="wf-auto-disable"
            label="Pause the automation"
            value={String(draft.auto_disable_after_failures)}
            options={withValue(AUTO_DISABLE_OPTIONS, draft.auto_disable_after_failures).map((count) => ({
              value: String(count),
              label: autoDisableLabel(count)
            }))}
            onChange={(value) => onDraft({ auto_disable_after_failures: Number(value) })}
            disabled={readOnly}
          />
          <SettingSelect
            id="wf-on-failure"
            label="When a run fails"
            value={failure}
            options={failureOptions}
            onChange={(value) => onDraft({ on_failure: value === 'none' ? null : value })}
            disabled={readOnly}
          />
        </div>
      )}
    </section>
  );
}

// ── A step's form ───────────────────────────────────────────────────────────────────────────────

function NodeForm({ node, issues }: { node: IWfNode; issues: IIssue[] }): ReactElement {
  const { steps, meta, dispatch, readOnly } = useBuilder();
  const step = steps.get(node.type);
  const Icon = iconFor(step?.icon);
  const mine = issues.filter((issue) => issue.node_id === node.id);
  const fieldIssue = (key: string): string | undefined => mine.find((issue) => issue.field === key)?.message;
  const errorField = meta.error_handling;

  return (
    <div className="space-y-4">
      {mine.length > 0 && (
        <div
          role="alert"
          className="flex gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800"
        >
          <CircleAlert className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
          <ul className="min-w-0 space-y-0.5">
            {mine.map((issue) => (
              <li key={`${issue.field}:${issue.message}`}>{issue.message}</li>
            ))}
          </ul>
        </div>
      )}
      <div>
        <label htmlFor="wf-node-name" className="mb-1.5 block text-sm font-medium text-gray-900">
          Node Name
        </label>
        <input
          id="wf-node-name"
          value={node.name}
          maxLength={NODE_NAME_MAX}
          disabled={readOnly}
          onChange={(event) =>
            dispatch({
              type: 'update_node',
              id: node.id,
              patch: { name: event.target.value },
              mergeKey: `${node.id}:name`
            })
          }
          className="h-10 w-full text-sm"
        />
      </div>
      <div>
        <label htmlFor="wf-node-description" className="mb-1.5 block text-sm font-medium text-gray-900">
          Description
        </label>
        <textarea
          id="wf-node-description"
          rows={3}
          value={node.description}
          maxLength={NODE_DESCRIPTION_MAX}
          disabled={readOnly}
          onChange={(event) =>
            dispatch({
              type: 'update_node',
              id: node.id,
              patch: { description: event.target.value },
              mergeKey: `${node.id}:description`
            })
          }
          className="w-full resize-y text-sm"
        />
      </div>

      <div className="flex items-center gap-3 pt-2">
        <span className="grid h-8 w-8 flex-none place-items-center rounded-lg bg-highlight/45 text-blue-800">
          <Icon className="h-4 w-4" aria-hidden />
        </span>
        <h3 className="text-[0.9375rem] font-bold text-gray-900">{SECTION_TITLES[node.layer]}</h3>
      </div>

      {!step ? (
        <p className="text-sm text-gray-700">
          This step's type isn't in the catalogue any more. Delete it, or replace it.
        </p>
      ) : step.note ? (
        <p className="text-sm text-gray-700">{step.note}</p>
      ) : (
        panelFields(step, node.config).map((field) => (
          <StepField key={field.key} node={node} field={field} error={fieldIssue(field.key)} />
        ))
      )}
      {step?.type === 'database' && <ResetStateButton node={node} />}
      {step?.panel_note && <p className="text-xs leading-snug text-gray-600">{step.panel_note}</p>}

      {step?.has_error_handling && errorField && (
        <SettingSelect
          id="wf-node-error-handling"
          label={errorField.label}
          value={node.error_handling}
          options={errorField.options}
          onChange={(value) =>
            dispatch({
              type: 'update_node',
              id: node.id,
              patch: { error_handling: value as IWfNode['error_handling'] }
            })
          }
          disabled={readOnly}
        />
      )}
    </div>
  );
}
