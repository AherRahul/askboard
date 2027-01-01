/**
 * A step on the canvas (plan 10, 3.22): a 220 px card with a header bar (grip, the name in upper case, the type icon),
 * the description, the inline controls of Database, Filter and Join, and a footer with the layer pill and a trash
 * button. Selected, the header turns brand blue; with a Validate problem the card gets a red border and a red dot
 * whose tooltip lists the problems; during a run a small badge shows the step's state.
 *
 * Inputs have no target handle and outputs no source handle (nothing links into an input or out of an output).
 */
import { Handle, NodeProps, Position, type Node } from '@xyflow/react';
import clsx from 'clsx';
import { Check, Clock, GripVertical, LoaderCircle, Minus, Plus, Trash2, X } from 'lucide-react';
import { memo, ReactElement } from 'react';
import { Select } from '../../shared/ui/controls';
import { Tooltip } from '../../shared/ui/overlays';
import { useBuilder, useStepColumns } from './builder-context';
import { iconFor, LAYER_PILL } from './step-icons';
import { CardHint, ColumnPicker, ConditionsEditor } from './step-fields';
import { cardFields, idValue, LAYER_LABELS } from './workflow-forms';
import { NODE_WIDTH } from './workflow-graph';
import type { ICatalogStep, IWfNode, StepStatus } from './workflow-types';

export type StepFlowNode = Node<{ node: IWfNode }, 'step'>;

const HANDLE = '!h-3 !w-3 !border-2 !border-white !bg-gray-700';

const RUN_BADGES: Record<StepStatus, { label: string; className: string; icon: ReactElement }> = {
  pending: {
    label: 'Waiting',
    className: 'bg-gray-100 text-gray-600',
    icon: <Clock className="h-3 w-3" aria-hidden />
  },
  running: {
    label: 'Running',
    className: 'bg-blue-50 text-blue-700',
    icon: <LoaderCircle className="h-3 w-3 animate-spin" aria-hidden />
  },
  succeeded: {
    label: 'Succeeded',
    className: 'bg-green-100 text-green-700',
    icon: <Check className="h-3 w-3" aria-hidden />
  },
  failed: { label: 'Failed', className: 'bg-red-100 text-red-700', icon: <X className="h-3 w-3" aria-hidden /> },
  skipped: { label: 'Skipped', className: 'bg-gray-100 text-gray-600', icon: <Minus className="h-3 w-3" aria-hidden /> }
};

function StepNode({ id, data, selected }: NodeProps<StepFlowNode>): ReactElement {
  const { steps, issues, runSteps, readOnly, removeNode } = useBuilder();
  const node = data.node;
  const step = steps.get(node.type);
  const Icon = iconFor(step?.icon);
  const problems = issues.get(id);
  const run = runSteps.get(id);
  const badge = run ? RUN_BADGES[run] : null;

  return (
    <div
      style={{ width: NODE_WIDTH }}
      data-testid={`step-${node.type}`}
      className={clsx(
        'rounded-xl bg-white text-left',
        selected
          ? 'border-2 border-blue-600 shadow-[0_6px_20px_-6px_rgb(0_62_221/0.45)]'
          : problems
            ? 'border-2 border-red-500 shadow-sm'
            : 'border border-gray-200 shadow-sm'
      )}
    >
      {node.layer !== 'input' && <Handle type="target" position={Position.Left} className={HANDLE} />}
      <div
        className={clsx(
          'flex h-9 items-center gap-1.5 rounded-t-[10px] px-2.5',
          selected ? 'bg-blue-600 text-white' : 'border-b border-gray-100 text-gray-900'
        )}
      >
        <GripVertical
          className={clsx('h-3.5 w-3.5 flex-none', selected ? 'text-white/80' : 'text-gray-400')}
          aria-hidden
        />
        <span className="min-w-0 flex-1 truncate text-[0.8125rem] font-bold tracking-wide uppercase" title={node.name}>
          {node.name}
        </span>
        {problems && (
          <Tooltip
            side="top"
            label={
              <ul className="max-w-64 space-y-0.5">
                {problems.map((problem) => (
                  <li key={problem}>{problem}</li>
                ))}
              </ul>
            }
          >
            <span
              role="img"
              aria-label={`Problems: ${problems.join('. ')}`}
              className="h-2.5 w-2.5 flex-none rounded-full bg-red-500 ring-2 ring-white"
            />
          </Tooltip>
        )}
        {badge && (
          <span
            role="img"
            aria-label={badge.label}
            title={badge.label}
            className={clsx('grid h-5 w-5 flex-none place-items-center rounded-full', badge.className)}
          >
            {badge.icon}
          </span>
        )}
        <Icon className="h-4 w-4 flex-none" aria-hidden />
      </div>

      <div className="space-y-2.5 px-3 pt-2.5 pb-2">
        {node.description && <p className="line-clamp-2 text-xs leading-snug text-gray-600">{node.description}</p>}
        {step && <InlineControls node={node} step={step} />}
        <div className="flex items-center justify-between">
          <span
            className={clsx('rounded px-1.5 py-0.5 text-[0.625rem] font-bold tracking-wide', LAYER_PILL[node.layer])}
          >
            {LAYER_LABELS[node.layer]}
          </span>
          {!readOnly && (
            <button
              type="button"
              aria-label="Delete step"
              onClick={(event) => {
                event.stopPropagation();
                removeNode(id);
              }}
              className="nodrag grid h-7 w-7 place-items-center rounded-md text-gray-600 hover:bg-red-50 hover:text-red-600"
            >
              <Trash2 className="h-4 w-4" aria-hidden />
            </button>
          )}
        </div>
      </div>
      {node.layer !== 'output' && <Handle type="source" position={Position.Right} className={HANDLE} />}
    </div>
  );
}

export default memo(StepNode);

// ── Inline controls ─────────────────────────────────────────────────────────────────────────────

function InlineControls({ node, step }: { node: IWfNode; step: ICatalogStep }): ReactElement | null {
  if (node.type === 'database') return <DatabaseCard node={node} />;
  if (node.type === 'filter') {
    const field = step.fields.find((item) => item.key === 'conditions');
    return field ? (
      <div className="nodrag nowheel rounded-lg border border-gray-200 bg-gray-50 p-2">
        <ConditionsEditor node={node} field={field} />
      </div>
    ) : null;
  }
  if (node.type === 'join') return <JoinCard node={node} step={step} />;
  return null;
}

function DatabaseCard({ node }: { node: IWfNode }): ReactElement {
  const { connections, readOnly, dispatch } = useBuilder();
  const set = (patch: Record<string, unknown>, typing?: string): void =>
    dispatch({ type: 'update_config', id: node.id, patch, mergeKey: typing ? `${node.id}:${typing}` : undefined });
  const value = node.config.connection_id;
  const options = (connections ?? []).map((item) => ({ value: String(item.id), label: item.name }));
  if (value !== null && value !== undefined && !options.some((option) => option.value === String(value)))
    options.unshift({ value: String(value), label: `#${String(value)} (not available)` });

  return (
    <div className="nodrag nowheel space-y-2 rounded-lg border border-gray-200 bg-gray-50 p-2">
      <Select
        value={value === null || value === undefined ? '' : String(value)}
        options={options}
        onChange={(next) => set({ connection_id: idValue(next) })}
        placeholder="Select source"
        disabled={readOnly}
        aria-label="Source"
        className="!h-8 !px-2 !text-[0.8125rem]"
      />
      <div className="grid grid-cols-2 gap-1.5">
        <input
          value={String(node.config.schema ?? '')}
          aria-label="Schema"
          placeholder="schema"
          disabled={readOnly}
          onChange={(event) => set({ schema: event.target.value }, 'schema')}
          className="h-8 min-w-0 px-2 text-[0.8125rem]"
        />
        <input
          value={String(node.config.table ?? '')}
          aria-label="Table"
          placeholder="table"
          disabled={readOnly}
          onChange={(event) => set({ table: event.target.value }, 'table')}
          className="h-8 min-w-0 px-2 text-[0.8125rem]"
        />
      </div>
      {!readOnly && (
        <a
          href="/app/databases"
          target="_blank"
          rel="noreferrer"
          className="flex h-8 w-full items-center justify-center gap-1 rounded-md border border-gray-300 bg-white text-xs font-semibold text-gray-800 hover:bg-gray-50"
        >
          <Plus className="h-3.5 w-3.5" aria-hidden />
          Add source
        </a>
      )}
    </div>
  );
}

function JoinCard({ node, step }: { node: IWfNode; step: ICatalogStep }): ReactElement {
  const { readOnly, dispatch } = useBuilder();
  const { inputs, known } = useStepColumns(node.id);
  const fields = cardFields(step, node.config);
  const typeField = fields.find((field) => field.key === 'join_type');
  const set = (patch: Record<string, unknown>, typing?: string): void =>
    dispatch({ type: 'update_config', id: node.id, patch, mergeKey: typing ? `${node.id}:${typing}` : undefined });
  const keyFor = (key: 'left_key' | 'right_key', side: number, label: string): ReactElement | null => {
    const field = fields.find((item) => item.key === key);
    if (!field) return null;
    const columns = inputs[side]?.columns ?? [];
    return (
      <ColumnPicker
        value={String(node.config[key] ?? '')}
        columns={columns}
        onChange={(value) => set({ [key]: value || null }, columns.length ? undefined : key)}
        placeholder={field.placeholder ?? label}
        disabled={readOnly}
        compact
        label={label}
      />
    );
  };

  return (
    <div className="nodrag nowheel space-y-2 rounded-lg border border-gray-200 bg-gray-50 p-2">
      {typeField && (
        <Select
          value={String(node.config.join_type ?? 'inner')}
          options={typeField.options}
          onChange={(value) => set({ join_type: value })}
          disabled={readOnly}
          aria-label="Join type"
          className="!h-8 !px-2 !text-[0.8125rem]"
        />
      )}
      {keyFor('left_key', 0, 'Left key')}
      {keyFor('right_key', 1, 'Right key')}
      {!known && <CardHint node={node} />}
    </div>
  );
}
