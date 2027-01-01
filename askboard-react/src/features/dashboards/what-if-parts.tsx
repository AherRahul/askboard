/**
 * What-if parameters on the page (plan 05 4.12, built in plan 13 part E).
 *
 * - `ParameterBar`: the viewer's controls under the filter bar ("What-if", then a slider, dropdown or input per
 *   parameter, and "Reset" when any is away from its default). A slider sends its value once it rests, so
 *   dragging doesn't ask the server at every step.
 * - `ParametersPanel`: the editor's side panel (plan 13 3.17), opened by "Parameters" in the ribbon: the list,
 *   "+ Add parameter", and each parameter's label, key, control, type, range or options and default, checked
 *   with the server's rules as you type.
 */
import clsx from 'clsx';
import { ChevronDown, ChevronRight, Copy, Plus, RotateCcw, Trash2, Variable, X } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import {
  changedCount,
  CONTROL_LABELS,
  formatParam,
  IParameter,
  keyFromLabel,
  LABEL_MAX,
  MAX_PARAMETERS,
  newParameter,
  optionsFromText,
  parameterErrors,
  ParamControl,
  ParamType,
  ParamValue,
  paramValues,
  snapToStep,
  TEXT_MAX,
  tokenOf,
  withControl,
  withParam,
  withType
} from './what-if-logic';

// ── The viewer's controls ───────────────────────────────────────────────────────────────────────

const CONTROL_BOX =
  'inline-flex h-8 items-center gap-2 rounded-full border border-gray-200 bg-white px-3 text-[0.8125rem] text-gray-700';

function SliderControl({
  param,
  value,
  locale,
  onCommit
}: {
  param: IParameter;
  value: number;
  locale?: string;
  onCommit: (value: number) => void;
}): ReactElement {
  const [moving, setMoving] = useState(value);
  const settled = useDebounced(moving, 350);
  useEffect(() => setMoving(value), [value]);
  useEffect(() => {
    if (settled !== value) onCommit(settled);
    // Only a value that has come to rest is sent; `value` catching up must not send it back.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);
  return (
    <label className={CONTROL_BOX}>
      <span className="truncate">{param.label}</span>
      <input
        type="range"
        min={param.min}
        max={param.max}
        step={param.step}
        value={moving}
        onChange={(event) => setMoving(snapToStep(param, Number(event.target.value)))}
        className="h-1.5 w-28 cursor-pointer accent-[var(--dash-accent)]"
        aria-valuetext={formatParam(param, moving, locale)}
      />
      <strong className="min-w-[2.5rem] text-right font-bold text-[var(--dash-accent-ink)] tabular-nums">
        {formatParam(param, moving, locale)}
      </strong>
    </label>
  );
}

function InputControl({
  param,
  value,
  onCommit
}: {
  param: IParameter;
  value: ParamValue;
  onCommit: (value: string) => void;
}): ReactElement {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const commit = (): void => {
    if (text !== String(value)) onCommit(text);
  };
  return (
    <label className={CONTROL_BOX}>
      <span className="truncate">{param.label}</span>
      <input
        type={param.type === 'number' ? 'number' : 'text'}
        value={text}
        min={param.min}
        max={param.max}
        maxLength={TEXT_MAX}
        onChange={(event) => setText(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key === 'Enter') commit();
        }}
        className="h-6 w-24 rounded border border-gray-200 px-1.5 text-[0.8125rem] font-semibold text-[var(--dash-accent-ink)]"
      />
    </label>
  );
}

function DropdownControl({
  param,
  value,
  locale,
  onCommit
}: {
  param: IParameter;
  value: ParamValue;
  locale?: string;
  onCommit: (value: string) => void;
}): ReactElement {
  return (
    <label className={CONTROL_BOX}>
      <span className="truncate">{param.label}</span>
      <select
        value={String(value)}
        onChange={(event) => onCommit(event.target.value)}
        className="h-6 max-w-[12rem] cursor-pointer rounded border-0 bg-transparent pr-1 text-[0.8125rem] font-bold text-[var(--dash-accent-ink)]"
      >
        {(param.options ?? []).map((option) => (
          <option key={String(option)} value={String(option)}>
            {formatParam(param, option, locale)}
          </option>
        ))}
      </select>
    </label>
  );
}

export function ParameterBar({
  parameters,
  picked,
  onChange,
  locale
}: {
  parameters: IParameter[];
  picked: Record<string, unknown> | undefined;
  /** the page state's new what-if values (undefined: every default) */
  onChange: (next: Record<string, unknown> | undefined) => void;
  locale?: string;
}): ReactElement | null {
  if (parameters.length === 0) return null;
  const values = paramValues(parameters, picked);
  const changed = changedCount(parameters, picked);
  const set = (key: string, value: unknown): void => onChange(withParam(parameters, picked, key, value));
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="What-if parameters">
      <span className="inline-flex flex-none items-center gap-1.5 text-[0.6875rem] font-bold tracking-[0.08em] text-[var(--dash-muted)] uppercase">
        <Variable className="h-3.5 w-3.5" aria-hidden />
        What-if
        {changed > 0 && (
          <span className="grid h-4 min-w-4 place-items-center rounded-full bg-[var(--dash-accent)] px-1 text-[0.625rem] text-white">
            {changed}
          </span>
        )}
      </span>
      {parameters.map((param) =>
        param.control === 'slider' ? (
          <SliderControl
            key={param.key}
            param={param}
            value={Number(values[param.key])}
            locale={locale}
            onCommit={(next) => set(param.key, next)}
          />
        ) : param.control === 'dropdown' ? (
          <DropdownControl
            key={param.key}
            param={param}
            value={values[param.key]}
            locale={locale}
            onCommit={(next) => set(param.key, next)}
          />
        ) : (
          <InputControl
            key={param.key}
            param={param}
            value={values[param.key]}
            onCommit={(next) => set(param.key, next)}
          />
        )
      )}
      <span className="flex-1" />
      {changed > 0 && (
        <button
          type="button"
          onClick={() => onChange(undefined)}
          className="inline-flex flex-none items-center gap-1 text-xs font-semibold text-[var(--dash-accent)] hover:underline"
        >
          <RotateCcw className="h-3 w-3" aria-hidden />
          Reset
        </button>
      )}
    </div>
  );
}

// ── The editor's panel ──────────────────────────────────────────────────────────────────────────

const INPUT = 'h-9 w-full rounded-md border border-gray-300 bg-white px-2.5 text-sm';

function Field({ label, error, children }: { label: string; error?: string; children: ReactNode }): ReactElement {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-gray-700">{label}</span>
      <span className="mt-1 block">{children}</span>
      {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  );
}

function Choice<T extends string>({
  label,
  value,
  options,
  onChange,
  disabled
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  disabled?: (value: T) => boolean;
}): ReactElement {
  return (
    <div>
      <span className="text-xs font-semibold text-gray-700">{label}</span>
      <div role="radiogroup" aria-label={label} className="mt-1 flex rounded-md border border-gray-300 bg-white p-0.5">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={value === option.value}
            disabled={disabled?.(option.value)}
            onClick={() => onChange(option.value)}
            className={clsx(
              'flex-1 rounded px-2 py-1 text-xs font-semibold disabled:cursor-not-allowed disabled:opacity-40',
              value === option.value ? 'bg-blue-600 text-white' : 'text-gray-600 hover:bg-gray-100'
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}

/** A number that commits on blur or Enter; empty is "no value" where the field allows it. */
function NumberField({
  label,
  value,
  optional = false,
  error,
  onCommit
}: {
  label: string;
  value: number | undefined;
  optional?: boolean;
  error?: string;
  onCommit: (value: number | undefined) => void;
}): ReactElement {
  const [text, setText] = useState(value === undefined ? '' : String(value));
  useEffect(() => setText(value === undefined ? '' : String(value)), [value]);
  const commit = (): void => {
    if (text.trim() === '') {
      if (optional) onCommit(undefined);
      else setText(value === undefined ? '' : String(value));
      return;
    }
    const n = Number(text);
    if (Number.isFinite(n)) onCommit(n);
    else setText(value === undefined ? '' : String(value));
  };
  return (
    <Field label={label} error={error}>
      <input
        type="number"
        value={text}
        placeholder={optional ? 'None' : undefined}
        onChange={(event) => setText(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key === 'Enter') commit();
        }}
        className={INPUT}
      />
    </Field>
  );
}

function OptionsField({
  param,
  error,
  onCommit
}: {
  param: IParameter;
  error?: string;
  onCommit: (options: ParamValue[]) => void;
}): ReactElement {
  const shown = (param.options ?? []).map(String).join('\n');
  const [text, setText] = useState(shown);
  useEffect(() => setText(shown), [shown]);
  return (
    <Field label="Options (one per line)" error={error}>
      <textarea
        value={text}
        rows={4}
        onChange={(event) => setText(event.target.value)}
        onBlur={() => onCommit(optionsFromText(text, param.type))}
        className="w-full rounded-md border border-gray-300 bg-white px-2.5 py-1.5 text-sm"
      />
    </Field>
  );
}

function DefaultField({
  param,
  error,
  onChange
}: {
  param: IParameter;
  error?: string;
  onChange: (value: ParamValue) => void;
}): ReactElement {
  if (param.control === 'dropdown')
    return (
      <Field label="Default" error={error}>
        <select
          value={String(param.default)}
          onChange={(event) => onChange(param.type === 'number' ? Number(event.target.value) : event.target.value)}
          className={INPUT}
        >
          {(param.options ?? []).map((option) => (
            <option key={String(option)} value={String(option)}>
              {String(option)}
            </option>
          ))}
        </select>
      </Field>
    );
  if (param.type === 'number')
    return (
      <NumberField
        label="Default"
        value={typeof param.default === 'number' ? param.default : undefined}
        error={error}
        onCommit={(n) => onChange(n ?? 0)}
      />
    );
  return (
    <Field label="Default" error={error}>
      <input
        value={String(param.default)}
        maxLength={TEXT_MAX}
        onChange={(event) => onChange(event.target.value)}
        className={INPUT}
      />
    </Field>
  );
}

function ParameterForm({
  param,
  others,
  onChange,
  onRemove
}: {
  param: IParameter;
  others: IParameter[];
  onChange: (next: IParameter, group?: string) => void;
  onRemove: () => void;
}): ReactElement {
  const errors = parameterErrors(param, others);
  const takenKeys = others.map((o) => o.key);
  // The key follows the label until someone edits the key itself.
  const keyFollowsLabel = param.key === keyFromLabel(param.label, takenKeys);
  const token = tokenOf(param.key);

  return (
    <div className="space-y-3 border-t border-gray-200 px-3 pt-3 pb-3">
      <Field label="Label" error={errors.label}>
        <input
          value={param.label}
          maxLength={LABEL_MAX}
          onChange={(event) => {
            const label = event.target.value;
            onChange({ ...param, label, key: keyFollowsLabel ? keyFromLabel(label, takenKeys) : param.key }, 'label');
          }}
          className={INPUT}
        />
      </Field>
      <Field label="Key" error={errors.key}>
        <input
          value={param.key}
          maxLength={40}
          onChange={(event) => onChange({ ...param, key: event.target.value.trim() }, 'key')}
          className={clsx(INPUT, 'font-mono')}
        />
      </Field>
      <div className="flex items-center gap-1.5 rounded-md bg-gray-100 px-2 py-1.5">
        <code className="min-w-0 flex-1 truncate text-xs text-gray-800">{token}</code>
        <button
          type="button"
          aria-label={`Copy ${token}`}
          onClick={() => {
            void navigator.clipboard?.writeText(token).then(
              () => toast.success('Copied'),
              () => toast.error('Couldn’t copy. Select the text and copy it.')
            );
          }}
          className="grid h-6 w-6 flex-none place-items-center rounded text-gray-600 hover:bg-white"
        >
          <Copy className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>
      <p className="text-xs text-gray-500">Write this in a chart&apos;s calculated field to use the value.</p>
      <Choice<ParamControl>
        label="Control"
        value={param.control}
        options={(Object.keys(CONTROL_LABELS) as ParamControl[]).map((value) => ({
          value,
          label: CONTROL_LABELS[value]
        }))}
        onChange={(control) => onChange(withControl(param, control))}
      />
      <Choice<ParamType>
        label="Type"
        value={param.type}
        options={[
          { value: 'number', label: 'Number' },
          { value: 'text', label: 'Text' }
        ]}
        disabled={(type) => param.control === 'slider' && type === 'text'}
        onChange={(type) => onChange(withType(param, type))}
      />
      {errors.type && <p className="text-xs text-red-600">{errors.type}</p>}
      {(param.control === 'slider' || (param.control === 'input' && param.type === 'number')) && (
        <div className={clsx('grid gap-2', param.control === 'slider' ? 'grid-cols-3' : 'grid-cols-2')}>
          <NumberField
            label="Min"
            value={param.min}
            optional={param.control === 'input'}
            onCommit={(min) => onChange({ ...param, min })}
          />
          <NumberField
            label="Max"
            value={param.max}
            optional={param.control === 'input'}
            onCommit={(max) => onChange({ ...param, max })}
          />
          {param.control === 'slider' && (
            <NumberField label="Step" value={param.step} onCommit={(step) => onChange({ ...param, step })} />
          )}
        </div>
      )}
      {(errors.max || errors.step) && <p className="text-xs text-red-600">{errors.max ?? errors.step}</p>}
      {param.control === 'dropdown' && (
        <OptionsField
          param={param}
          error={errors.options}
          onCommit={(options) =>
            onChange({
              ...param,
              options,
              default: options.includes(param.default) ? param.default : (options[0] ?? '')
            })
          }
        />
      )}
      <DefaultField
        param={param}
        error={errors.default}
        onChange={(value) => onChange({ ...param, default: value }, 'default')}
      />
      <Button variant="ghost" size="sm" className="text-red-600 hover:bg-red-50" onClick={onRemove}>
        <Trash2 className="h-4 w-4" aria-hidden />
        Remove parameter
      </Button>
    </div>
  );
}

export function ParametersPanel({
  parameters,
  onChange,
  onClose
}: {
  parameters: IParameter[];
  onChange: (next: IParameter[], group?: string) => void;
  onClose: () => void;
}): ReactElement {
  const [open, setOpen] = useState<number | null>(parameters.length === 1 ? 0 : null);
  const full = parameters.length >= MAX_PARAMETERS;
  // Typing in one field of one parameter makes one undo step (the group names the place, not the key).
  const replace = (index: number, next: IParameter, field?: string): void =>
    onChange(
      parameters.map((p, i) => (i === index ? next : p)),
      field ? `param-${index}-${field}` : undefined
    );

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-none items-center gap-2 border-b border-gray-200 bg-white px-4 py-2.5">
        <Variable className="h-4 w-4 text-gray-500" aria-hidden />
        <h2 className="flex-1 text-sm font-bold text-gray-900">What-if parameters</h2>
        <button
          type="button"
          aria-label="Close the parameters"
          onClick={onClose}
          className="grid h-7 w-7 place-items-center rounded text-gray-500 hover:bg-gray-100"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
        <p className="text-xs text-gray-500">
          Viewers change a parameter with its control above the charts. Charts use it in a calculated field, such as
          <code className="mx-1 rounded bg-gray-100 px-1">SUM([revenue]) * (1 - {'{{param.discount}}'})</code>.
        </p>
        {parameters.length === 0 && <p className="text-sm text-gray-500 italic">No parameters yet.</p>}
        {parameters.map((param, index) => {
          const isOpen = open === index;
          const broken =
            Object.keys(
              parameterErrors(
                param,
                parameters.filter((_, i) => i !== index)
              )
            ).length > 0;
          return (
            <div key={index} className="overflow-hidden rounded-md border border-gray-200 bg-white">
              <button
                type="button"
                aria-expanded={isOpen}
                onClick={() => setOpen(isOpen ? null : index)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-gray-50"
              >
                {isOpen ? (
                  <ChevronDown className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                ) : (
                  <ChevronRight className="h-4 w-4 flex-none text-gray-500" aria-hidden />
                )}
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-gray-900">{param.label || param.key}</span>
                  <span className="block truncate text-xs text-gray-500">
                    {CONTROL_LABELS[param.control]} · {param.type === 'number' ? 'Number' : 'Text'}
                  </span>
                </span>
                {broken && (
                  <span className="flex-none rounded-full bg-red-50 px-2 py-0.5 text-[0.6875rem] font-semibold text-red-700">
                    Check
                  </span>
                )}
              </button>
              {isOpen && (
                <ParameterForm
                  param={param}
                  others={parameters.filter((_, i) => i !== index)}
                  onChange={(next, group) => replace(index, next, group)}
                  onRemove={() => {
                    onChange(parameters.filter((_, i) => i !== index));
                    setOpen(null);
                  }}
                />
              )}
            </div>
          );
        })}
        <Button
          variant="outline"
          size="sm"
          block
          disabled={full}
          title={full ? `A board can have up to ${MAX_PARAMETERS} parameters.` : undefined}
          onClick={() => {
            onChange([...parameters, newParameter(parameters)]);
            setOpen(parameters.length);
          }}
        >
          <Plus className="h-4 w-4" aria-hidden />
          Add parameter
        </Button>
      </div>
    </div>
  );
}
