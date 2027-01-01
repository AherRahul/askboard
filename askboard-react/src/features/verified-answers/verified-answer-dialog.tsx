/**
 * Add or edit a verified answer (plan 08, 3.21): Question, Applies to (grouped: Datasets and
 * Sources), the SQL in the Monaco editor, a Note and "Mark as verified". "Run SQL" runs it the way Ask AI
 * would (the dataset's rules apply; a database answer needs Raw SQL access) and shows the first 5 rows or the
 * database's error. Changing the SQL or what it applies to clears "Verified" unless the box is ticked again.
 */
import * as SelectPrimitive from '@radix-ui/react-select';
import clsx from 'clsx';
import { Check, ChevronDown, Play } from 'lucide-react';
import { lazy, ReactElement, Suspense, useEffect, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextField } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { createAnswer, patchAnswer, runAnswerSql, useTargetOptions } from './verified-answers-api';
import {
  cellText,
  createBody,
  formFrom,
  formProblems,
  IAnswerForm,
  NOTE_MAX,
  parseTarget,
  patchBody,
  QUESTION_MAX,
  queryChanged,
  runSummary,
  targetFields,
  targetValue,
  VerifiedAnswer,
  VerifiedRun
} from './verified-answers-logic';

const SqlEditor = lazy(() => import('../sqllab/sql-editor'));

interface IGroup {
  label: string;
  options: { value: string; label: string }[];
}

/** A select with labelled groups (the shared Select has none): Datasets, then Sources. */
function GroupedSelect({
  id,
  value,
  groups,
  onChange,
  invalid
}: {
  id: string;
  value: string;
  groups: IGroup[];
  onChange: (value: string) => void;
  invalid: boolean;
}): ReactElement {
  return (
    <SelectPrimitive.Root value={value} onValueChange={onChange}>
      <SelectPrimitive.Trigger
        id={id}
        aria-invalid={invalid || undefined}
        className={clsx(
          'flex h-11 w-full items-center justify-between gap-2 rounded-md border bg-white px-3 text-left text-[0.9375rem] text-gray-900 shadow-xs',
          'focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none',
          invalid ? 'border-red-500' : 'border-gray-300'
        )}
      >
        <span className="truncate">
          <SelectPrimitive.Value placeholder="Choose a dataset or source" />
        </span>
        <SelectPrimitive.Icon>
          <ChevronDown className="h-4 w-4 flex-none text-gray-500" />
        </SelectPrimitive.Icon>
      </SelectPrimitive.Trigger>
      <SelectPrimitive.Portal>
        <SelectPrimitive.Content
          position="popper"
          sideOffset={6}
          className="z-50 max-h-[20rem] min-w-[var(--radix-select-trigger-width)] overflow-hidden rounded-md border border-gray-200 bg-white shadow-lg"
        >
          <SelectPrimitive.Viewport className="max-h-[19.875rem] p-1">
            {groups
              .filter((group) => group.options.length > 0)
              .map((group) => (
                <SelectPrimitive.Group key={group.label}>
                  <SelectPrimitive.Label className="px-3 pt-2 pb-1 text-xs font-semibold tracking-wide text-gray-500 uppercase">
                    {group.label}
                  </SelectPrimitive.Label>
                  {group.options.map((option) => (
                    <SelectPrimitive.Item
                      key={option.value}
                      value={option.value}
                      className="relative flex cursor-pointer items-center rounded-sm py-2 pr-3 pl-8 text-sm text-gray-800 outline-none select-none data-[highlighted]:bg-gray-100 data-[state=checked]:font-semibold"
                    >
                      <SelectPrimitive.ItemIndicator className="absolute left-2.5">
                        <Check className="h-4 w-4 text-blue-600" />
                      </SelectPrimitive.ItemIndicator>
                      <SelectPrimitive.ItemText>{option.label}</SelectPrimitive.ItemText>
                    </SelectPrimitive.Item>
                  ))}
                </SelectPrimitive.Group>
              ))}
          </SelectPrimitive.Viewport>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}

function RunResult({ run }: { run: VerifiedRun }): ReactElement {
  return (
    <div className="mt-2 rounded-md border border-gray-200">
      <div className="max-h-[12rem] overflow-auto">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-gray-50 font-semibold text-gray-700">
            <tr>
              {run.columns.map((column, index) => (
                <th key={index} scope="col" className="px-3 py-1.5 font-mono whitespace-nowrap">
                  {String(column.name ?? '')}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {run.rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {row.map((value, index) => (
                  <td key={index} className="px-3 py-1.5 font-mono whitespace-nowrap text-gray-800">
                    {cellText(value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="border-t border-gray-200 bg-gray-50 px-3 py-1.5 text-xs font-semibold text-gray-600">
        {runSummary(run)}
      </p>
    </div>
  );
}

interface IDialogProps {
  /** null: closed; 'new': add; an answer: edit it. */
  answer: VerifiedAnswer | 'new' | null;
  onClose: () => void;
  onSaved: () => Promise<unknown>;
}

export default function VerifiedAnswerDialog({ answer, onClose, onSaved }: IDialogProps): ReactElement {
  const { can } = useSession();
  const open = answer !== null;
  const editing = answer !== null && answer !== 'new' ? answer : null;
  const [form, setForm] = useState<IAnswerForm>(() => formFrom(null));
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [running, setRunning] = useState(false);
  const [run, setRun] = useState<VerifiedRun | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const targets = useTargetOptions(open, { datasets: can('datasets.read'), databases: can('databases.read') });

  // Each opening starts from the answer (or empty).
  useEffect(() => {
    if (!open) return;
    setForm(formFrom(editing));
    setProblems({});
    setRun(null);
    setRunError(null);
  }, [open, editing]);

  const change = (patch: Partial<IAnswerForm>, field?: string): void => {
    setForm((current) => ({ ...current, ...patch }));
    if (field) setProblems((current) => ({ ...current, [field]: '' }));
  };

  const groups: IGroup[] = [
    {
      label: 'Datasets',
      options: (targets.data?.datasets ?? []).map((item) => ({ value: `dataset:${item.id}`, label: item.name }))
    },
    {
      label: 'Sources',
      options: (targets.data?.connections ?? []).map((item) => ({ value: `connection:${item.id}`, label: item.name }))
    }
  ];
  // An answer on something past the first 100 (or out of the lists) still shows its name.
  if (editing && form.target && !groups.some((g) => g.options.some((o) => o.value === targetValue(form.target!)))) {
    const group = groups[form.target.type === 'dataset' ? 0 : 1];
    group.options = [{ value: targetValue(form.target), label: editing.applies_to.name }, ...group.options];
  }

  const runSql = async (): Promise<void> => {
    const found = formProblems(form);
    if (found.applies_to || found.sql) {
      setProblems({ applies_to: found.applies_to ?? '', sql: found.sql ?? '' });
      return;
    }
    setRunning(true);
    setRun(null);
    setRunError(null);
    try {
      setRun(await runAnswerSql({ sql: form.sql, ...targetFields(form.target) }));
    } catch (error) {
      setRunError(error instanceof Error ? error.message : String(error));
    } finally {
      setRunning(false);
    }
  };

  const save = async (): Promise<void> => {
    const found = formProblems(form);
    if (Object.keys(found).length > 0) {
      setProblems(found);
      return;
    }
    setSaving(true);
    try {
      if (editing) await patchAnswer(editing.id, patchBody(form));
      else await createAnswer(createBody(form, true));
      await onSaved();
      toast.success(editing ? 'Answer saved.' : 'Answer added.');
      onClose();
    } catch (error) {
      if (error instanceof ApiError && Object.keys(error.fields).length > 0) setProblems(error.fields);
      else if (error instanceof ApiError && error.status === 400) setProblems({ sql: error.message });
      else toast.error(error);
    } finally {
      setSaving(false);
    }
  };

  const clearsVerified = editing !== null && editing.is_verified && queryChanged(form, editing);

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title={editing ? 'Edit verified answer' : 'Add verified answer'}
        description="A question in plain words and the SQL that answers it."
        width="max-w-[45rem]"
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
          className="flex min-h-0 flex-col"
        >
          <div className="flex flex-col gap-4 overflow-y-auto px-6 pt-5">
            <TextField
              label="Question"
              value={form.question}
              onChange={(event) => change({ question: event.target.value }, 'question')}
              maxLength={QUESTION_MAX}
              placeholder="Which product sold the most units this quarter?"
              error={problems.question || undefined}
            />
            <div>
              <FieldLabel htmlFor="verified-applies-to">Applies to</FieldLabel>
              <GroupedSelect
                id="verified-applies-to"
                value={form.target ? targetValue(form.target) : ''}
                groups={groups}
                onChange={(value) => change({ target: parseTarget(value) }, 'applies_to')}
                invalid={Boolean(problems.applies_to)}
              />
              <FieldError>{problems.applies_to || undefined}</FieldError>
            </div>
            <div>
              <FieldLabel>SQL</FieldLabel>
              <div className="h-[14rem] overflow-hidden rounded-md border border-gray-300">
                <Suspense
                  fallback={
                    <div className="grid h-full place-items-center">
                      <Spinner className="h-5 w-5 text-blue-600" />
                    </div>
                  }
                >
                  <SqlEditor
                    path={`verified/${editing ? editing.id : 'new'}.sql`}
                    value={form.sql}
                    onChange={(value) => change({ sql: value }, 'sql')}
                    onRun={() => void runSql()}
                    onSave={() => void save()}
                    ariaLabel="SQL of the verified answer"
                    compact
                  />
                </Suspense>
              </div>
              <FieldError>{problems.sql || undefined}</FieldError>
              <div className="mt-2 flex items-center gap-3">
                <Button variant="outline" size="sm" onClick={() => void runSql()} loading={running}>
                  {!running && <Play className="h-3.5 w-3.5" aria-hidden />} Run SQL
                </Button>
                {runError && <p className="min-w-0 text-xs break-words text-red-600">{runError}</p>}
              </div>
              {run && <RunResult run={run} />}
            </div>
            <div>
              <FieldLabel htmlFor="verified-note">Note</FieldLabel>
              <textarea
                id="verified-note"
                value={form.note}
                onChange={(event) => change({ note: event.target.value }, 'note')}
                maxLength={NOTE_MAX}
                rows={3}
                placeholder="Anything subtle, e.g. this quarter means the fiscal quarter so far."
                className="block w-full rounded-md text-sm"
              />
              <FieldError>{problems.note || undefined}</FieldError>
            </div>
            <div>
              <Checkbox
                id="verified-mark"
                checked={clearsVerified && !form.verifiedTouched ? false : form.verified}
                onChange={(checked) => change({ verified: checked, verifiedTouched: true })}
              >
                Mark as verified
              </Checkbox>
              {clearsVerified && !form.verifiedTouched && (
                <p className="mt-1 text-xs text-amber-700">
                  New SQL or a new dataset clears &quot;Verified&quot; until someone verifies it again.
                </p>
              )}
            </div>
          </div>
          <div className="flex justify-end gap-3 px-6 pt-6 pb-6">
            <DialogClose asChild>
              <Button variant="soft">Cancel</Button>
            </DialogClose>
            <Button type="submit" loading={saving}>
              Save answer
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
