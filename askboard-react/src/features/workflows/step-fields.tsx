/**
 * One control per catalogue field kind (plan 10, 3.24 to 3.27): text, textarea, number, select, switch, JSON, SQL and
 * Python (Monaco), secrets (write-only), connection, dataset, file upload, column pickers, the comma list of Known
 * Columns, and the editors of Filter conditions, Aggregate metrics, the Field Mapper and Sort Rows keys.
 *
 * Changes apply to the step as you type; typing in one field is one undo step.
 */
import clsx from 'clsx';
import { ArrowDown, ArrowUp, FileUp, Plus, RotateCcw, X } from 'lucide-react';
import { lazy, ReactElement, ReactNode, Suspense, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Checkbox, Select, Switch } from '../../shared/ui/controls';
import { FieldError, FieldHelp } from '../../shared/ui/field';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useBuilder, useStepColumns } from './builder-context';
import {
  columnListText,
  hintFor,
  idValue,
  IMappedField,
  jsonText,
  mappedFields,
  numberValue,
  parseColumnList,
  placeholderFor,
  splitHint
} from './workflow-forms';
import type { ICatalogField, IColumn, IWfNode, StepConfig } from './workflow-types';
import { resetState, uploadFile } from './workflows-api';

const CodeEditor = lazy(() => import('./code-editor'));

const INPUT = 'h-10 w-full text-sm';
const MONO = 'w-full resize-y font-mono text-[0.8125rem]';

/** The person's own words for a field: its value, or the change to make. */
interface IFieldProps {
  node: IWfNode;
  field: ICatalogField;
  /** A smaller version for the card's inline controls. */
  compact?: boolean;
}

function useSetConfig(node: IWfNode): (patch: StepConfig, typing?: string) => void {
  const { dispatch } = useBuilder();
  return (patch, typing) =>
    dispatch({ type: 'update_config', id: node.id, patch, mergeKey: typing ? `${node.id}:${typing}` : undefined });
}

// ── Labels and help ─────────────────────────────────────────────────────────────────────────────

export function FieldShell({
  id,
  label,
  help,
  error,
  children
}: {
  id: string;
  label: string;
  help?: ReactNode;
  error?: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-gray-900">
        {label}
      </label>
      {children}
      {error ? <FieldError>{error}</FieldError> : help ? <div>{help}</div> : null}
    </div>
  );
}

/** "Format for Filter: `status = Done`": the example in a small code chip, so it reads as something to type. */
export function HintLine({ text }: { text: string }): ReactElement {
  const { lead, code } = splitHint(text);
  return (
    <p className="mt-1.5 text-xs leading-snug text-gray-600">
      {lead}
      {code && (
        <>
          {' '}
          <code className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-[0.75rem] text-gray-800">{code}</code>
        </>
      )}
    </p>
  );
}

// ── Column pickers ──────────────────────────────────────────────────────────────────────────────

/** One column: a select once the columns are known, a text box before (typed by hand). */
export function ColumnPicker({
  id,
  value,
  columns,
  onChange,
  placeholder,
  disabled,
  compact,
  label
}: {
  id?: string;
  value: string;
  columns: IColumn[];
  onChange: (value: string) => void;
  placeholder: string;
  disabled?: boolean;
  compact?: boolean;
  label: string;
}): ReactElement {
  if (columns.length) {
    const options = columns.map((column) => ({ value: column.name, label: column.name }));
    if (value && !columns.some((column) => column.name === value)) options.unshift({ value, label: value });
    return (
      <Select
        id={id}
        value={value}
        options={options}
        onChange={onChange}
        placeholder={placeholder}
        disabled={disabled}
        aria-label={label}
        className={compact ? '!h-8 !px-2 !text-[0.8125rem]' : '!h-10 !text-sm'}
      />
    );
  }
  return (
    <input
      id={id}
      value={value}
      aria-label={label}
      disabled={disabled}
      placeholder={placeholder}
      onChange={(event) => onChange(event.target.value)}
      className={clsx('nodrag w-full', compact ? 'h-8 px-2 text-[0.8125rem]' : 'h-10 text-sm')}
    />
  );
}

/** Several columns ("All columns" when none are picked), as chips with a checkbox list beside them. */
function ColumnsPicker({ id, node, field }: { id: string; node: IWfNode; field: ICatalogField }): ReactElement {
  const { readOnly } = useBuilder();
  const set = useSetConfig(node);
  const { columns, loading } = useStepColumns(node.id);
  const picked = Array.isArray(node.config[field.key]) ? (node.config[field.key] as string[]) : [];
  const [typed, setTyped] = useState('');
  const toggle = (name: string, on: boolean): void =>
    set({ [field.key]: on ? [...picked, name] : picked.filter((item) => item !== name) });

  return (
    <div className="space-y-2">
      <div className="flex min-h-10 flex-wrap items-center gap-1.5 rounded-md border border-gray-300 bg-white px-2 py-1.5">
        {picked.length === 0 && (
          <span className="px-1 text-sm text-gray-400">{field.placeholder ?? 'All columns'}</span>
        )}
        {picked.map((name) => (
          <span
            key={name}
            className="inline-flex max-w-full items-center gap-1 rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-800"
          >
            <span className="truncate">{name}</span>
            {!readOnly && (
              <button
                type="button"
                aria-label={`Remove ${name}`}
                onClick={() => toggle(name, false)}
                className="text-gray-500 hover:text-gray-900"
              >
                <X className="h-3 w-3" aria-hidden />
              </button>
            )}
          </span>
        ))}
      </div>
      {!readOnly &&
        (columns.length ? (
          <Popover>
            <PopoverTrigger asChild>
              <button id={id} type="button" className="text-sm font-semibold text-blue-700 hover:underline">
                Choose columns
              </button>
            </PopoverTrigger>
            <PopoverContent align="start" className="max-h-72 w-64 overflow-y-auto p-2">
              {columns.map((column) => (
                <div key={column.name} className="rounded px-2 py-1.5 hover:bg-gray-50">
                  <Checkbox checked={picked.includes(column.name)} onChange={(on) => toggle(column.name, on)}>
                    {column.name}
                  </Checkbox>
                </div>
              ))}
            </PopoverContent>
          </Popover>
        ) : (
          <div className="flex gap-2">
            <input
              id={id}
              value={typed}
              placeholder="Type a column and press Enter"
              onChange={(event) => setTyped(event.target.value)}
              onKeyDown={(event) => {
                if (event.key !== 'Enter' || !typed.trim()) return;
                event.preventDefault();
                if (!picked.includes(typed.trim())) toggle(typed.trim(), true);
                setTyped('');
              }}
              className={INPUT}
            />
            {loading && <Spinner className="mt-3 h-4 w-4 text-gray-500" />}
          </div>
        ))}
    </div>
  );
}

// ── Filter conditions (on the card, 3.22 and 3.26) ──────────────────────────────────────────────

interface ICondition {
  field: string | null;
  op: string;
  value: unknown;
}

export function ConditionsEditor({ node, field, compact = true }: IFieldProps): ReactElement {
  const { readOnly, steps } = useBuilder();
  const set = useSetConfig(node);
  const { columns, known } = useStepColumns(node.id);
  const conditions = (Array.isArray(node.config.conditions) ? node.config.conditions : []) as ICondition[];
  const match = String(node.config.match ?? 'all');
  const matchField = steps.get(node.type)?.fields.find((item) => item.key === 'match');
  const write = (next: ICondition[], typing?: string): void => set({ conditions: next }, typing);
  const change = (index: number, patch: Partial<ICondition>, typing?: string): void =>
    write(
      conditions.map((item, at) => (at === index ? { ...item, ...patch } : item)),
      typing
    );
  const noValue = (op: string): boolean => op === 'is_empty' || op === 'is_not_empty';

  return (
    <div className="space-y-2">
      {conditions.length > 1 && matchField && (
        <Select
          value={match}
          options={matchField.options}
          onChange={(value) => set({ match: value })}
          disabled={readOnly}
          aria-label="Match"
          className="!h-8 !px-2 !text-[0.8125rem]"
        />
      )}
      {conditions.map((condition, index) => (
        // On the card the column gets a row of its own, so a name like on_time_rate isn't cut to "o..".
        <div key={index} className={clsx('flex min-w-0 items-center gap-1.5', compact && 'flex-wrap')}>
          <div className={compact ? 'w-full min-w-0' : 'min-w-0 flex-[1.3]'}>
            <ColumnPicker
              value={condition.field ?? ''}
              columns={columns}
              onChange={(value) => change(index, { field: value || null }, columns.length ? undefined : `c${index}f`)}
              placeholder="Field"
              disabled={readOnly}
              compact={compact}
              label={`Condition ${index + 1} field`}
            />
          </div>
          <div className="w-[4.25rem] flex-none">
            <Select
              value={condition.op}
              options={field.options}
              onChange={(value) => change(index, { op: value })}
              disabled={readOnly}
              aria-label={`Condition ${index + 1} operator`}
              className="!h-8 !px-2 !text-[0.8125rem]"
            />
          </div>
          {!noValue(condition.op) && (
            <input
              value={String(condition.value ?? '')}
              aria-label={`Condition ${index + 1} value`}
              placeholder={condition.op === 'in_last_days' ? 'days' : 'value'}
              disabled={readOnly}
              onChange={(event) => change(index, { value: event.target.value }, `c${index}v`)}
              className="nodrag h-8 min-w-0 flex-1 px-2 text-[0.8125rem]"
            />
          )}
          {conditions.length > 1 && !readOnly && (
            <button
              type="button"
              aria-label={`Remove condition ${index + 1}`}
              onClick={() => write(conditions.filter((_, at) => at !== index))}
              className="grid h-7 w-7 flex-none place-items-center rounded text-gray-500 hover:bg-gray-100 hover:text-gray-900"
            >
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          )}
        </div>
      ))}
      {!readOnly && (
        <button
          type="button"
          onClick={() => write([...conditions, { field: null, op: '=', value: '' }])}
          className="nodrag inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline"
        >
          <Plus className="h-3.5 w-3.5" aria-hidden />
          Add condition
        </button>
      )}
      {!known && <CardHint node={node} />}
    </div>
  );
}

/** The grey italic hint under a card's inline controls, until the columns arrive. */
export function CardHint({ node }: { node: IWfNode }): ReactElement | null {
  const { steps } = useBuilder();
  const hint = steps.get(node.type)?.card_hint;
  return hint ? <p className="text-[0.6875rem] leading-snug text-gray-500 italic">{hint}</p> : null;
}

// ── Aggregate metrics ───────────────────────────────────────────────────────────────────────────

interface IMetric {
  fn: string;
  column: string | null;
  as: string;
}

function MetricsEditor({ node, field }: IFieldProps): ReactElement {
  const { readOnly } = useBuilder();
  const set = useSetConfig(node);
  const { columns } = useStepColumns(node.id);
  const metrics = (Array.isArray(node.config.metrics) ? node.config.metrics : []) as IMetric[];
  const write = (next: IMetric[], typing?: string): void => set({ metrics: next }, typing);
  const change = (index: number, patch: Partial<IMetric>, typing?: string): void =>
    write(
      metrics.map((item, at) => (at === index ? { ...item, ...patch } : item)),
      typing
    );
  return (
    <div className="space-y-2">
      {metrics.map((metric, index) => (
        <div
          key={index}
          className="grid grid-cols-[6.5rem_minmax(0,1fr)] gap-1.5 rounded-md border border-gray-200 bg-gray-50 p-2"
        >
          <Select
            value={metric.fn}
            options={field.options}
            onChange={(value) => change(index, { fn: value })}
            disabled={readOnly}
            aria-label={`Metric ${index + 1} function`}
            className="!h-9 !text-sm"
          />
          <ColumnPicker
            value={metric.column ?? ''}
            columns={columns}
            onChange={(value) => change(index, { column: value || null }, columns.length ? undefined : `m${index}c`)}
            placeholder={metric.fn === 'count' ? 'All rows' : 'Column'}
            disabled={readOnly}
            label={`Metric ${index + 1} column`}
          />
          <span className="self-center text-right text-xs text-gray-500">as</span>
          <div className="flex min-w-0 gap-1.5">
            <input
              value={metric.as ?? ''}
              aria-label={`Metric ${index + 1} name`}
              disabled={readOnly}
              placeholder="total"
              onChange={(event) => change(index, { as: event.target.value }, `m${index}a`)}
              className="h-9 min-w-0 flex-1 text-sm"
            />
            {metrics.length > 1 && !readOnly && (
              <button
                type="button"
                aria-label={`Remove metric ${index + 1}`}
                onClick={() => write(metrics.filter((_, at) => at !== index))}
                className="grid h-9 w-9 flex-none place-items-center rounded text-gray-500 hover:bg-gray-100"
              >
                <X className="h-4 w-4" aria-hidden />
              </button>
            )}
          </div>
        </div>
      ))}
      {!readOnly && (
        <button
          type="button"
          onClick={() => write([...metrics, { fn: 'sum', column: null, as: '' }])}
          className="inline-flex items-center gap-1 text-sm font-semibold text-blue-700 hover:underline"
        >
          <Plus className="h-4 w-4" aria-hidden />
          Add metric
        </button>
      )}
    </div>
  );
}

// ── Sort Rows keys ──────────────────────────────────────────────────────────────────────────────

interface ISortKey {
  column: string | null;
  direction: string;
}

function SortKeysEditor({ node, field }: IFieldProps): ReactElement {
  const { readOnly } = useBuilder();
  const set = useSetConfig(node);
  const { columns } = useStepColumns(node.id);
  const keys = (Array.isArray(node.config.keys) ? node.config.keys : []) as ISortKey[];
  const write = (next: ISortKey[], typing?: string): void => set({ keys: next }, typing);
  return (
    <div className="space-y-2">
      {keys.map((key, index) => (
        <div key={index} className="flex min-w-0 gap-1.5">
          <div className="min-w-0 flex-1">
            <ColumnPicker
              value={key.column ?? ''}
              columns={columns}
              onChange={(value) =>
                write(
                  keys.map((item, at) => (at === index ? { ...item, column: value || null } : item)),
                  columns.length ? undefined : `k${index}`
                )
              }
              placeholder="Column"
              disabled={readOnly}
              label={`Sort key ${index + 1} column`}
            />
          </div>
          <div className="w-[8.5rem] flex-none">
            <Select
              value={key.direction}
              options={field.options}
              onChange={(value) => write(keys.map((item, at) => (at === index ? { ...item, direction: value } : item)))}
              disabled={readOnly}
              aria-label={`Sort key ${index + 1} direction`}
              className="!h-10 !text-sm"
            />
          </div>
          {keys.length > 1 && !readOnly && (
            <button
              type="button"
              aria-label={`Remove sort key ${index + 1}`}
              onClick={() => write(keys.filter((_, at) => at !== index))}
              className="grid h-10 w-9 flex-none place-items-center rounded text-gray-500 hover:bg-gray-100"
            >
              <X className="h-4 w-4" aria-hidden />
            </button>
          )}
        </div>
      ))}
      {!readOnly && (
        <button
          type="button"
          onClick={() => write([...keys, { column: null, direction: 'asc' }])}
          className="inline-flex items-center gap-1 text-sm font-semibold text-blue-700 hover:underline"
        >
          <Plus className="h-4 w-4" aria-hidden />
          Add sort key
        </button>
      )}
    </div>
  );
}

// ── Field Mapper ────────────────────────────────────────────────────────────────────────────────

function FieldMapEditor({ node }: IFieldProps): ReactElement {
  const { readOnly } = useBuilder();
  const set = useSetConfig(node);
  const { columns, loading } = useStepColumns(node.id);
  const fields = mappedFields(node.config.fields, columns);
  const write = (next: IMappedField[], typing?: string): void => set({ fields: next }, typing);
  const move = (index: number, by: number): void => {
    const next = [...fields];
    const [item] = next.splice(index, 1);
    next.splice(index + by, 0, item);
    write(next);
  };
  if (!fields.length) {
    return (
      <p className="rounded-md border border-dashed border-gray-300 px-3 py-3 text-sm text-gray-600">
        {loading ? 'Loading the columns...' : 'Connect a step with known columns to map them.'}
      </p>
    );
  }
  return (
    <div className="space-y-2">
      {!readOnly && (
        <div className="flex gap-3 text-sm font-semibold text-blue-700">
          <button
            type="button"
            className="hover:underline"
            onClick={() => write(fields.map((item) => ({ ...item, keep: true })))}
          >
            Select all
          </button>
          <button
            type="button"
            className="hover:underline"
            onClick={() => write(fields.map((item) => ({ ...item, keep: false })))}
          >
            Select none
          </button>
        </div>
      )}
      <ul className="divide-y divide-gray-100 rounded-md border border-gray-200">
        {fields.map((item, index) => (
          <li key={item.name} className="flex min-w-0 items-center gap-2 px-2 py-1.5">
            <Checkbox
              checked={item.keep}
              disabled={readOnly}
              onChange={(on) => write(fields.map((entry, at) => (at === index ? { ...entry, keep: on } : entry)))}
            >
              <span className="sr-only">Keep {item.name}</span>
            </Checkbox>
            <span className="min-w-0 flex-1 truncate text-sm text-gray-900" title={item.name}>
              {item.name}
            </span>
            <input
              value={item.rename}
              aria-label={`Rename ${item.name} to`}
              placeholder="Rename to"
              disabled={readOnly || !item.keep}
              onChange={(event) =>
                write(
                  fields.map((entry, at) => (at === index ? { ...entry, rename: event.target.value } : entry)),
                  `r${index}`
                )
              }
              className="h-8 w-28 flex-none px-2 text-[0.8125rem]"
            />
            {!readOnly && (
              <span className="flex flex-none">
                <button
                  type="button"
                  aria-label={`Move ${item.name} up`}
                  disabled={index === 0}
                  onClick={() => move(index, -1)}
                  className="grid h-7 w-6 place-items-center text-gray-500 hover:text-gray-900 disabled:opacity-30"
                >
                  <ArrowUp className="h-3.5 w-3.5" aria-hidden />
                </button>
                <button
                  type="button"
                  aria-label={`Move ${item.name} down`}
                  disabled={index === fields.length - 1}
                  onClick={() => move(index, 1)}
                  className="grid h-7 w-6 place-items-center text-gray-500 hover:text-gray-900 disabled:opacity-30"
                >
                  <ArrowDown className="h-3.5 w-3.5" aria-hidden />
                </button>
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ── Known Columns: a comma list typed by hand ───────────────────────────────────────────────────

function ColumnListInput({ id, node, field }: { id: string; node: IWfNode; field: ICatalogField }): ReactElement {
  const { readOnly } = useBuilder();
  const set = useSetConfig(node);
  const stored = columnListText(node.config[field.key]);
  // What is typed stays as typed ("order_id, "), and follows the stored list when it changes elsewhere (undo).
  const [text, setText] = useState(stored);
  const last = useRef(stored);
  useEffect(() => {
    if (stored !== last.current) {
      last.current = stored;
      setText(stored);
    }
  }, [stored]);
  return (
    <input
      id={id}
      value={text}
      disabled={readOnly}
      placeholder={field.placeholder ?? ''}
      onChange={(event) => {
        setText(event.target.value);
        const list = parseColumnList(event.target.value);
        last.current = columnListText(list);
        set({ [field.key]: list.length ? list : null }, field.key);
      }}
      className={INPUT}
    />
  );
}

// ── Upload ──────────────────────────────────────────────────────────────────────────────────────

/** File names of uploads made in this tab, before a save brings them back in the workflow's `files`. */
const uploadedNames = new Map<number, string>();

const sizeText = (bytes: number): string =>
  bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

function UploadField({ id, node, field }: { id: string; node: IWfNode; field: ICatalogField }): ReactElement {
  const { workflowId, readOnly, files } = useBuilder();
  const set = useSetConfig(node);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [last, setLast] = useState<{ size: number; columns: number } | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const fileId = typeof node.config.file_id === 'number' ? node.config.file_id : null;
  // The file as the server lists it, for a step that was saved before this page opened.
  const saved = fileId !== null ? files.get(fileId) : undefined;

  const send = (file: File): void => {
    setError(null);
    setProgress(0);
    uploadFile(workflowId, node.id, file, setProgress)
      .then((reply) => {
        uploadedNames.set(reply.file_id, reply.file_name);
        setLast({ size: reply.size_bytes, columns: reply.columns.length });
        set({ file_id: reply.file_id });
      })
      .catch((caught: unknown) => setError(caught instanceof ApiError ? caught.message : String(caught)))
      .finally(() => setProgress(null));
  };

  return (
    <div>
      <input
        ref={input}
        id={id}
        type="file"
        accept=".csv,.tsv,.txt,.xlsx,.xls,.parquet,.json,.jsonl"
        className="sr-only"
        disabled={readOnly}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) send(file);
          event.target.value = '';
        }}
      />
      {fileId !== null ? (
        <div className="flex min-w-0 items-center gap-3 rounded-md border border-gray-300 bg-white px-3 py-2.5">
          <FileUp className="h-5 w-5 flex-none text-blue-700" aria-hidden />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-gray-900">
              {uploadedNames.get(fileId) ?? saved?.file_name ?? `Uploaded file #${fileId}`}
            </p>
            {last ? (
              <p className="text-xs text-gray-600">
                {sizeText(last.size)} · {last.columns} {last.columns === 1 ? 'column' : 'columns'}
              </p>
            ) : (
              saved && <p className="text-xs text-gray-600">{sizeText(saved.size_bytes)}</p>
            )}
          </div>
          {!readOnly && (
            <button
              type="button"
              onClick={() => input.current?.click()}
              className="text-sm font-semibold text-blue-700 hover:underline"
            >
              Replace
            </button>
          )}
        </div>
      ) : (
        <button
          type="button"
          disabled={readOnly || progress !== null}
          onClick={() => input.current?.click()}
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            const file = event.dataTransfer.files?.[0];
            if (file && !readOnly) send(file);
          }}
          className="flex w-full flex-col items-center gap-2 rounded-md border border-dashed border-gray-300 bg-gray-50 px-4 py-5 text-center text-sm text-gray-700 hover:border-blue-400"
        >
          <FileUp className="h-5 w-5 text-blue-700" aria-hidden />
          {field.placeholder}
        </button>
      )}
      {progress !== null && (
        <div
          className="mt-2 h-1.5 overflow-hidden rounded-full bg-gray-200"
          role="progressbar"
          aria-valuenow={Math.round(progress * 100)}
        >
          <div className="h-full bg-blue-600 transition-[width]" style={{ width: `${Math.round(progress * 100)}%` }} />
        </div>
      )}
      <FieldError>{error ?? undefined}</FieldError>
    </div>
  );
}

// ── Secrets ─────────────────────────────────────────────────────────────────────────────────────

function SecretInput({ id, node, field }: { id: string; node: IWfNode; field: ICatalogField }): ReactElement {
  const { readOnly } = useBuilder();
  const set = useSetConfig(node);
  const ref = node.config.secret_ref as { configured?: boolean } | null | undefined;
  const value = typeof node.config[field.key] === 'string' ? (node.config[field.key] as string) : '';
  return (
    <input
      id={id}
      type="password"
      autoComplete="new-password"
      value={value}
      disabled={readOnly}
      placeholder={ref?.configured ? 'Saved. Type to replace.' : ''}
      onChange={(event) => set({ [field.key]: event.target.value || undefined }, field.key)}
      className={INPUT}
    />
  );
}

// ── One field ───────────────────────────────────────────────────────────────────────────────────

/** A catalogue field with its label, control and help line. */
export function StepField({ node, field, error }: IFieldProps & { error?: string }): ReactElement {
  const { readOnly, connections, datasets, workflowId } = useBuilder();
  const set = useSetConfig(node);
  const { columns } = useStepColumns(node.id, field.kind === 'column');
  const id = `wf-${node.id}-${field.key}`;
  const value = node.config[field.key];
  const hint = hintFor(field, node.config);
  const placeholder = placeholderFor(field, node.config);
  const help = hint ? (
    hint.startsWith('Format for ') ? (
      <HintLine text={hint} />
    ) : (
      <FieldHelp>{hint}</FieldHelp>
    )
  ) : undefined;

  let control: ReactNode;
  switch (field.kind) {
    case 'textarea':
      control = (
        <textarea
          id={id}
          rows={3}
          value={String(value ?? '')}
          disabled={readOnly}
          placeholder={placeholder}
          onChange={(event) => set({ [field.key]: event.target.value }, field.key)}
          className="w-full resize-y text-sm"
        />
      );
      break;
    case 'json':
      control = (
        <textarea
          id={id}
          rows={3}
          value={jsonText(value)}
          disabled={readOnly}
          placeholder={placeholder}
          spellCheck={false}
          onChange={(event) => set({ [field.key]: event.target.value }, field.key)}
          className={MONO}
        />
      );
      break;
    case 'number':
      control = (
        <input
          id={id}
          type="number"
          value={value === null || value === undefined ? '' : String(value)}
          min={field.min}
          max={field.max}
          disabled={readOnly}
          placeholder={placeholder}
          onChange={(event) => set({ [field.key]: numberValue(event.target.value) }, field.key)}
          className={INPUT}
        />
      );
      break;
    case 'select':
      control = (
        <Select
          id={id}
          value={String(value ?? '')}
          options={field.options}
          onChange={(next) => set({ [field.key]: next })}
          disabled={readOnly}
          placeholder={placeholder}
          className="!h-10 !text-sm"
        />
      );
      break;
    case 'switch':
      control = (
        <Switch
          id={id}
          checked={value === true}
          onChange={(on) => set({ [field.key]: on })}
          disabled={readOnly}
          label={field.label}
        />
      );
      break;
    case 'sql':
    case 'code':
      control = (
        <Suspense
          fallback={
            <div className="grid h-40 place-items-center rounded-md border border-gray-300">
              <Spinner className="h-5 w-5 text-blue-600" />
            </div>
          }
        >
          <CodeEditor
            path={`wf-${workflowId}-${node.id}-${field.key}`}
            language={field.language === 'python' || field.kind === 'code' ? 'python' : 'sql'}
            value={String(value ?? '')}
            onChange={(next) => set({ [field.key]: next }, field.key)}
            height={field.kind === 'code' ? 260 : 150}
            readOnly={readOnly}
            ariaLabel={field.label}
            placeholder={placeholder}
          />
        </Suspense>
      );
      break;
    case 'secret':
      control = <SecretInput id={id} node={node} field={field} />;
      break;
    case 'connection':
    case 'dataset': {
      const list = field.kind === 'connection' ? connections : datasets;
      const options = (list ?? []).map((item) => ({ value: String(item.id), label: item.name }));
      if (
        value !== null &&
        value !== undefined &&
        value !== '' &&
        !options.some((option) => option.value === String(value))
      )
        options.unshift({ value: String(value), label: `#${String(value)} (not available)` });
      control = (
        <Select
          id={id}
          value={value === null || value === undefined ? '' : String(value)}
          options={options}
          onChange={(next) => set({ [field.key]: idValue(next) })}
          disabled={readOnly}
          placeholder={placeholder}
          className="!h-10 !text-sm"
        />
      );
      break;
    }
    case 'file':
      control = <UploadField id={id} node={node} field={field} />;
      break;
    case 'column':
      control = (
        <ColumnPicker
          id={id}
          value={String(value ?? '')}
          columns={columns}
          onChange={(next) => set({ [field.key]: next || null }, columns.length ? undefined : field.key)}
          placeholder={placeholder || field.label}
          disabled={readOnly}
          label={field.label}
        />
      );
      break;
    case 'columns':
      control = <ColumnsPicker id={id} node={node} field={field} />;
      break;
    case 'column_list':
      control = <ColumnListInput id={id} node={node} field={field} />;
      break;
    case 'conditions':
      control = <ConditionsEditor node={node} field={field} compact={false} />;
      break;
    case 'metrics':
      control = <MetricsEditor node={node} field={field} />;
      break;
    case 'field_map':
      control = <FieldMapEditor node={node} field={field} />;
      break;
    case 'sort_keys':
      control = <SortKeysEditor node={node} field={field} />;
      break;
    default:
      control = (
        <input
          id={id}
          value={String(value ?? '')}
          disabled={readOnly}
          placeholder={placeholder}
          onChange={(event) => set({ [field.key]: event.target.value }, field.key)}
          className={INPUT}
        />
      );
  }

  if (field.kind === 'switch') {
    return (
      <div className="flex items-center justify-between gap-3">
        <label htmlFor={id} className="text-sm font-medium text-gray-900">
          {field.label}
        </label>
        {control}
      </div>
    );
  }
  return (
    <FieldShell id={id} label={field.label} help={help} error={error}>
      {control}
    </FieldShell>
  );
}

/** "Reset incremental state" under a Database step read incrementally (5.8). */
export function ResetStateButton({ node }: { node: IWfNode }): ReactElement | null {
  const { workflowId, readOnly } = useBuilder();
  const [busy, setBusy] = useState(false);
  if (readOnly || node.config.read_mode !== 'incremental') return null;
  return (
    <button
      type="button"
      disabled={busy}
      onClick={() => {
        setBusy(true);
        resetState(workflowId, node.id)
          .then(() => toast.success('Incremental state reset. The next run reads every row.'))
          .catch((error: unknown) => toast.error(error))
          .finally(() => setBusy(false));
      }}
      className="inline-flex items-center gap-1.5 text-sm font-semibold text-blue-700 hover:underline disabled:opacity-50"
    >
      <RotateCcw className="h-4 w-4" aria-hidden />
      Reset incremental state
    </button>
  );
}
