/**
 * The editor's left pane (plan 04, 3.4 and 3.5): CHART SOURCE, "Search columns...", the COLUMNS list and
 * the f(x) button that opens "Create Calculated Field".
 *
 * Columns are dragged onto the slots of the DATA tab; the slot reads the name from the drag data under
 * COLUMN_DRAG. A column placed in any slot is tinted with the highlight.
 */
import clsx from 'clsx';
import { Calendar, Hash, Lock, Plus, Search, ToggleLeft, Type } from 'lucide-react';
import { ReactElement, useMemo, useRef, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Checkbox, Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextInput } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { checkFormula } from './charts-api';
import { FIELD_TYPES, FieldKind, ICalculatedField, IField } from './charts-logic';

/** The drag data type a column row carries. */
export const COLUMN_DRAG = 'application/x-dataviz-column';

export const PANE_LABEL = 'text-[0.6875rem] font-bold tracking-[0.08em] text-gray-500 uppercase';

/** The glyph in front of a column: "T" text, "#" number, a calendar for dates, a switch for yes/no. */
export function KindIcon({ kind, className }: { kind: FieldKind; className?: string }): ReactElement {
  const Icon = kind === 'date' ? Calendar : kind === 'text' ? Type : kind === 'bool' ? ToggleLeft : Hash;
  return <Icon className={clsx('h-3.5 w-3.5 flex-none', className)} aria-hidden />;
}

export function FxBadge(): ReactElement {
  return (
    <span className="flex-none rounded bg-violet-100 px-1 py-px font-mono text-[0.625rem] font-bold text-violet-700">
      FX
    </span>
  );
}

interface ISourceOption {
  id: number;
  name: string;
}

interface IColumnsPane {
  sources: ISourceOption[] | undefined;
  datasetId: number | null;
  datasetName: string | null;
  locked: boolean;
  readOnly: boolean;
  onSource: (id: number) => void;
  fields: IField[] | undefined;
  placed: Set<string>;
  onAddField: () => void;
}

export function ColumnsPane({
  sources,
  datasetId,
  datasetName,
  locked,
  readOnly,
  onSource,
  fields,
  placed,
  onAddField
}: IColumnsPane): ReactElement {
  const [search, setSearch] = useState('');
  const shown = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!fields || !needle) return fields;
    return fields.filter(
      (field) => field.name.toLowerCase().includes(needle) || field.label.toLowerCase().includes(needle)
    );
  }, [fields, search]);

  const options = (sources ?? []).map((source) => ({ value: String(source.id), label: source.name }));
  if (datasetId !== null && !options.some((option) => option.value === String(datasetId))) {
    options.unshift({ value: String(datasetId), label: datasetName ?? `Dataset #${datasetId}` });
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="border-b border-gray-200 p-3">
        <p className={PANE_LABEL}>Chart source</p>
        {locked ? (
          <div
            className="mt-1.5 flex h-9 items-center gap-2 rounded-md border border-gray-200 bg-gray-50 px-2.5 text-[0.8125rem] text-gray-800"
            title="This chart was opened for this dataset."
          >
            <span className="min-w-0 flex-1 truncate">{datasetName ?? '...'}</span>
            <Lock className="h-3.5 w-3.5 flex-none text-gray-500" aria-label="Locked" />
          </div>
        ) : (
          <Select
            value={datasetId === null ? '' : String(datasetId)}
            options={options}
            placeholder={sources && sources.length === 0 ? 'No datasets yet' : 'Choose a dataset'}
            onChange={(value) => onSource(Number(value))}
            disabled={readOnly || !sources}
            aria-label="Chart source"
            className="mt-1.5 !h-9 !text-[0.8125rem]"
          />
        )}
        <div className="relative mt-3">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            aria-label="Search columns"
            placeholder="Search columns..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="h-8 w-full !border-gray-100 !bg-gray-100 !pl-8 text-[0.8125rem] focus:!border-blue-600 focus:!bg-white"
          />
        </div>
      </div>
      <div className="flex items-center justify-between px-3 pt-3 pb-1.5">
        <p className={PANE_LABEL}>
          Columns <span className="ml-1 text-gray-400">{fields?.length ?? ''}</span>
        </p>
        <button
          type="button"
          onClick={onAddField}
          disabled={readOnly || datasetId === null}
          aria-label="Create calculated field"
          title="Create calculated field"
          className="flex h-6 items-center gap-0.5 rounded-md border border-gray-200 px-1.5 font-mono text-[0.6875rem] font-bold text-gray-700 hover:border-blue-600 hover:text-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Plus className="h-3 w-3" aria-hidden />
          f(x)
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {datasetId === null ? (
          <p className="px-1 py-2 text-xs text-gray-500">Choose a chart source to see its columns.</p>
        ) : !shown ? (
          <div className="space-y-1.5 px-1" aria-busy>
            {Array.from({ length: 6 }, (_, index) => (
              <Skeleton key={index} className="h-7 w-full" />
            ))}
          </div>
        ) : shown.length === 0 ? (
          <p className="px-1 py-2 text-xs text-gray-500">{search ? 'No columns match.' : 'No columns'}</p>
        ) : (
          <ul className="space-y-0.5">
            {shown.map((field) => (
              <li
                key={`${field.kind}:${field.name}`}
                draggable={!readOnly}
                onDragStart={(event) => {
                  event.dataTransfer.setData(COLUMN_DRAG, field.name);
                  event.dataTransfer.setData('text/plain', field.name);
                  event.dataTransfer.effectAllowed = 'copy';
                }}
                title={field.description || field.name}
                className={clsx(
                  'flex h-7 items-center gap-2 rounded-md px-2 text-[0.8125rem]',
                  !readOnly && 'cursor-grab active:cursor-grabbing',
                  placed.has(field.name) ? 'bg-emerald-50 text-emerald-900' : 'text-gray-800 hover:bg-gray-100'
                )}
              >
                {field.kind === 'measure' ? (
                  <span className="w-3.5 flex-none font-mono text-[0.625rem] font-bold text-violet-700">ƒ</span>
                ) : (
                  <KindIcon kind={field.kind} className="text-gray-500" />
                )}
                <span className="min-w-0 flex-1 truncate">{field.label}</span>
                {field.formula && <FxBadge />}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

// ── Create Calculated Field (3.5) ───────────────────────────────────────────────────────────────

const HELP =
  'Write column names in [brackets], Power BI style, or plain SQL. A per-row formula like [price] * [quantity] ' +
  'gives a column; an aggregate like DIVIDE(SUM([margin]), SUM([revenue])) or DISTINCTCOUNT([customer_id]) ' +
  'gives a measure.';

interface ICalculatedFieldDialog {
  open: boolean;
  datasetId: number;
  columns: string[];
  takenNames: Set<string>;
  canSaveOnDataset: boolean;
  onClose: () => void;
  /** `onDataset` true: the caller saves it on the dataset; false: it goes into the chart's config. */
  onAdd: (field: ICalculatedField, onDataset: boolean) => Promise<void>;
}

export function CalculatedFieldDialog(props: ICalculatedFieldDialog): ReactElement {
  return (
    <Dialog open={props.open} onOpenChange={(open) => !open && props.onClose()}>
      {props.open && <CalculatedFieldForm {...props} />}
    </Dialog>
  );
}

function CalculatedFieldForm({
  datasetId,
  columns,
  takenNames,
  canSaveOnDataset,
  onClose,
  onAdd
}: ICalculatedFieldDialog): ReactElement {
  const [name, setName] = useState('');
  const [dataType, setDataType] = useState<ICalculatedField['data_type']>('number');
  const [formula, setFormula] = useState('');
  const [onDataset, setOnDataset] = useState(false);
  const [nameError, setNameError] = useState<string | null>(null);
  const [formulaError, setFormulaError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const formulaRef = useRef<HTMLTextAreaElement>(null);

  /** A chip puts `[name]` where the cursor is. */
  const insert = (column: string): void => {
    const box = formulaRef.current;
    const token = `[${column}]`;
    if (!box) {
      setFormula((current) => current + token);
      return;
    }
    const start = box.selectionStart;
    const end = box.selectionEnd;
    const next = formula.slice(0, start) + token + formula.slice(end);
    setFormula(next);
    setFormulaError(null);
    window.requestAnimationFrame(() => {
      box.focus();
      box.setSelectionRange(start + token.length, start + token.length);
    });
  };

  const submit = async (): Promise<void> => {
    const trimmed = name.trim();
    let failed = false;
    if (!trimmed) {
      setNameError('Give the field a name.');
      failed = true;
    } else if (takenNames.has(trimmed.toLowerCase())) {
      setNameError(`A column called ${trimmed} already exists.`);
      failed = true;
    }
    if (!formula.trim()) {
      setFormulaError('Write a formula.');
      failed = true;
    }
    if (failed) return;
    setBusy(true);
    try {
      const check = await checkFormula(datasetId, trimmed, dataType, formula.trim());
      if (!check.valid) {
        setFormulaError(check.message ?? 'This formula has a problem.');
        return;
      }
      await onAdd(
        {
          name: trimmed,
          formula: formula.trim(),
          data_type: dataType,
          kind: check.kind === 'measure' ? 'measure' : 'column'
        },
        onDataset
      );
    } catch (error) {
      setFormulaError(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <DialogContent title="Create Calculated Field" width="max-w-[35rem]">
      <form
        className="flex min-h-0 flex-col"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-4 pb-2">
          <div>
            <FieldLabel htmlFor="calc-name">Field name</FieldLabel>
            <TextInput
              id="calc-name"
              autoFocus
              value={name}
              maxLength={255}
              placeholder="e.g. Profit Margin, Full Name"
              invalid={nameError !== null}
              onChange={(event) => {
                setName(event.target.value);
                setNameError(null);
              }}
            />
            <FieldError>{nameError}</FieldError>
          </div>
          <div>
            <FieldLabel htmlFor="calc-type">Data type</FieldLabel>
            <Select
              id="calc-type"
              value={dataType}
              options={FIELD_TYPES.map((item) => ({ value: item.value, label: item.label }))}
              onChange={(value) => setDataType(value as ICalculatedField['data_type'])}
              aria-label="Data type"
            />
          </div>
          <div>
            <FieldLabel htmlFor="calc-formula">Formula</FieldLabel>
            <textarea
              id="calc-formula"
              ref={formulaRef}
              value={formula}
              rows={4}
              spellCheck={false}
              placeholder="e.g. [price] * [quantity] or IF([score] > 80, 'High', 'Low')"
              aria-invalid={formulaError !== null || undefined}
              onChange={(event) => {
                setFormula(event.target.value);
                setFormulaError(null);
              }}
              className={clsx(
                'w-full rounded-md border bg-white px-3 py-2 font-mono text-[0.8125rem] text-gray-900',
                formulaError ? 'border-red-500' : 'border-gray-300'
              )}
            />
            <FieldError>{formulaError}</FieldError>
            {columns.length > 0 && (
              <div className="mt-2 flex max-h-24 flex-wrap gap-1.5 overflow-y-auto" aria-label="Columns">
                {columns.map((column) => (
                  <button
                    key={column}
                    type="button"
                    onClick={() => insert(column)}
                    className="rounded-full bg-gray-100 px-2.5 py-0.5 font-mono text-xs text-gray-800 hover:bg-blue-50 hover:text-blue-700"
                  >
                    {column}
                  </button>
                ))}
              </div>
            )}
            <p className="mt-2 text-xs leading-relaxed text-gray-500">{HELP}</p>
          </div>
          <div>
            <Checkbox id="calc-on-dataset" checked={onDataset} onChange={setOnDataset} disabled={!canSaveOnDataset}>
              <span className="font-semibold text-gray-900">Save on the dataset</span>
              <span className="block text-xs text-gray-500">
                {canSaveOnDataset
                  ? 'Makes it available to all charts built on this dataset, not only this one.'
                  : 'Your role can’t change datasets, so it stays on this chart.'}
              </span>
            </Checkbox>
          </div>
        </div>
        <div className="flex justify-end gap-2 border-t border-gray-200 px-6 py-4">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={busy}>
            Add Field
          </Button>
        </div>
      </form>
    </DialogContent>
  );
}
