/**
 * "Fires when" (plan 10, 3.5.2 and 3.5.3): comparison rows built from the source's columns, or the condition typed.
 *
 * Builder: each row is a quantifier ("Any row's", "Total"...), a column, an operator and a value; rows after the first
 * start with "and" / "or" and every row has an "x". Under them "+ Add a comparison", "Type it instead" and the
 * compiled line "Fires when: revenue < 200000" (only complete rows, so it shows what would be saved).
 *
 * Typed: one monospace field seeded with the compiled rows, the helper, and "Build it from the columns instead",
 * which reads the text back into rows, or asks first when the rows can't show it.
 */
import { Plus, X } from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { TextInput } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import {
  compileRows,
  IColumnChoice,
  IConditionRow,
  JOINS,
  needsColumn,
  needsValue,
  newRow,
  OPERATORS,
  parseCondition,
  QUANTIFIERS
} from './condition-logic';

const HELPER = 'Pick a dataset or chart to choose from its columns, or write the condition yourself.';

/** Code words in the typed-mode helper. */
function Code({ children }: { children: ReactNode }): ReactElement {
  return <code className="font-mono text-[0.78rem] text-gray-700">{children}</code>;
}

const CONTROL = '!h-10 !text-sm';

function ComparisonRow({
  row,
  index,
  columns,
  disabled,
  onChange,
  onRemove
}: {
  row: IConditionRow;
  index: number;
  columns: IColumnChoice[];
  disabled: boolean;
  onChange: (next: IConditionRow) => void;
  onRemove: () => void;
}): ReactElement {
  const n = index + 1;
  const set = (patch: Partial<IConditionRow>): void => onChange({ ...row, ...patch });
  // A saved column the source no longer lists stays visible, so the row still reads right.
  const names = columns.map((column) => column.name);
  if (row.column && !names.includes(row.column)) names.unshift(row.column);

  return (
    <div role="group" aria-label={`Comparison ${n}`} className="flex flex-wrap items-center gap-2">
      {row.join && (
        <div className="w-[4.75rem] flex-none">
          <Select
            aria-label={`Join comparison ${n}`}
            value={row.join}
            options={JOINS}
            onChange={(value) => set({ join: value as IConditionRow['join'] })}
            disabled={disabled}
            className={CONTROL}
          />
        </div>
      )}
      <div className="w-[8.5rem] flex-none">
        <Select
          aria-label={`Quantifier ${n}`}
          value={row.quantifier}
          options={QUANTIFIERS}
          onChange={(value) => set({ quantifier: value as IConditionRow['quantifier'] })}
          disabled={disabled}
          className={CONTROL}
        />
      </div>
      {needsColumn(row.quantifier) &&
        (names.length > 0 ? (
          <div className="w-[9.5rem] flex-none">
            <Select
              aria-label={`Column ${n}`}
              value={row.column}
              placeholder="Column"
              options={names.map((name) => ({ value: name, label: name }))}
              onChange={(value) => set({ column: value })}
              disabled={disabled}
              className={CONTROL}
            />
          </div>
        ) : (
          <div className="w-[9.5rem] flex-none">
            <TextInput
              aria-label={`Column ${n}`}
              value={row.column}
              placeholder="Column"
              onChange={(event) => set({ column: event.target.value })}
              disabled={disabled}
              spellCheck={false}
              className="!h-10 font-mono text-sm"
            />
          </div>
        ))}
      <div className="w-[7.75rem] flex-none">
        <Select
          aria-label={`Operator ${n}`}
          value={row.op}
          options={OPERATORS}
          onChange={(value) => set({ op: value as IConditionRow['op'] })}
          disabled={disabled}
          className={CONTROL}
        />
      </div>
      {needsValue(row.op) &&
        (row.op === 'between' ? (
          <div className="flex items-center gap-1.5">
            <TextInput
              aria-label={`Value ${n}`}
              value={row.value}
              placeholder="From"
              onChange={(event) => set({ value: event.target.value })}
              disabled={disabled}
              className="!h-10 w-[5.5rem] text-sm"
            />
            <span className="text-sm text-gray-500">and</span>
            <TextInput
              aria-label={`Upper value ${n}`}
              value={row.value2 ?? ''}
              placeholder="To"
              onChange={(event) => set({ value2: event.target.value })}
              disabled={disabled}
              className="!h-10 w-[5.5rem] text-sm"
            />
          </div>
        ) : (
          <div className="w-[7.5rem] min-w-0 flex-1">
            <TextInput
              aria-label={`Value ${n}`}
              value={row.value}
              placeholder={row.op === 'in' ? 'a, b, c' : 'Value'}
              onChange={(event) => set({ value: event.target.value })}
              disabled={disabled}
              className="!h-10 text-sm"
            />
          </div>
        ))}
      {!disabled && (
        <button
          type="button"
          aria-label={`Remove comparison ${n}`}
          onClick={onRemove}
          className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
        >
          <X className="h-4 w-4" aria-hidden />
        </button>
      )}
    </div>
  );
}

export default function ConditionBuilder({
  idPrefix,
  mode,
  rows,
  typed,
  columns,
  disabled,
  onRows,
  onTyped,
  onMode
}: {
  idPrefix: string;
  mode: 'builder' | 'text';
  rows: IConditionRow[];
  typed: string;
  columns: IColumnChoice[];
  disabled: boolean;
  onRows: (rows: IConditionRow[]) => void;
  onTyped: (text: string) => void;
  /** Switch modes; the rows (or the text) to switch with come along. */
  onMode: (mode: 'builder' | 'text', rows: IConditionRow[], typed: string) => void;
}): ReactElement {
  const [asking, setAsking] = useState(false);
  const compiled = compileRows(rows, columns);
  const typedId = `${idPrefix}-typed`;

  const typeInstead = (): void => onMode('text', rows, compiled || typed);
  const buildInstead = (): void => {
    const parsed = parseCondition(typed);
    if (parsed) onMode('builder', parsed, typed);
    else setAsking(true);
  };

  if (mode === 'text') {
    return (
      <div>
        <TextInput
          id={typedId}
          aria-label="Fires when"
          value={typed}
          onChange={(event) => onTyped(event.target.value)}
          placeholder="revenue < 1000"
          spellCheck={false}
          autoComplete="off"
          maxLength={2000}
          disabled={disabled}
          className="font-mono"
          aria-describedby={`${typedId}-help`}
        />
        <p id={`${typedId}-help`} className="mt-2 text-[0.8125rem] leading-relaxed text-gray-500">
          Write comparisons on a column (<Code>revenue &gt; 1000</Code>), on a total (<Code>sum(revenue)</Code>,{' '}
          <Code>avg</Code>, <Code>min</Code>, <Code>max</Code>, <Code>count</Code>) or on the rows (
          <Code>row_count = 0</Code>); join them with <Code>and</Code> / <Code>or</Code>. It fires when some row
          satisfies the whole condition.
        </p>
        {!disabled && (
          <Button variant="ghost" size="sm" className="mt-2 -ml-1 !px-2 text-[0.8125rem]" onClick={buildInstead}>
            Build it from the columns instead
          </Button>
        )}

        <Dialog open={asking} onOpenChange={setAsking}>
          <DialogContent
            title="Switch to the column builder?"
            description="This condition can't be shown as rows. Switch and start again?"
            width="max-w-[26.25rem]"
          >
            <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
              <Button variant="outline" onClick={() => setAsking(false)}>
                Keep typing
              </Button>
              <Button
                onClick={() => {
                  setAsking(false);
                  onMode('builder', [], '');
                }}
              >
                Switch
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>
    );
  }

  return (
    <div>
      {rows.length === 0 && <p className="text-[0.8125rem] text-gray-500">{HELPER}</p>}
      {rows.length > 0 && (
        <div className="space-y-2">
          {rows.map((row, index) => (
            <ComparisonRow
              key={index}
              row={row}
              index={index}
              columns={columns}
              disabled={disabled}
              onChange={(next) => onRows(rows.map((item, i) => (i === index ? next : item)))}
              onRemove={() => {
                const next = rows.filter((_, i) => i !== index);
                // The new first row has nothing to join to.
                if (next[0]) next[0] = { ...next[0], join: null };
                onRows(next);
              }}
            />
          ))}
        </div>
      )}
      {!disabled && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            className="!h-8 text-[0.8125rem]"
            onClick={() => onRows([...rows, newRow(columns, rows.length === 0)])}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden />
            Add a comparison
          </Button>
          <Button variant="ghost" size="sm" className="!h-8 text-[0.8125rem]" onClick={typeInstead}>
            Type it instead
          </Button>
        </div>
      )}
      {compiled && (
        <p className="mt-2 text-xs text-gray-500">
          Fires when: <code className="font-mono text-gray-700">{compiled}</code>
        </p>
      )}
    </div>
  );
}
