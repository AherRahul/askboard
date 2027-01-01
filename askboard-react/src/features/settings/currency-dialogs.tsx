/**
 * The dialogs of Settings > Currencies & exchange rates:
 *
 *   - RateDialog: add a rate (currency, rate, the day it starts) or edit one (rate and day).
 *   - ImportRatesDialog: pick a CSV, see the dry run's preview (to add, to update, errors), then import it.
 *   - ChangeBaseDialog: pick a new base among the currencies with rates; the server re-bases every stored rate.
 *
 * Each keeps the modal layout of the app's other dialogs: a capped height, one scroll area, the buttons fixed below.
 */
import { useQueryClient } from '@tanstack/react-query';
import { FileSpreadsheet, Upload } from 'lucide-react';
import { ChangeEvent, FormEvent, ReactElement, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, FieldHelp, FieldLabel, TextInput } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import {
  baseOrPending,
  canImport,
  csvFileProblem,
  formatDay,
  importDone,
  importPreview,
  IRateForm,
  parseDecimal,
  rateErrorsFrom,
  rateProblems,
  RateProblems,
  rateSentence
} from './currencies-logic';
import CurrencySelect from './currency-select';
import {
  addRate,
  FX_KEY,
  fxKeys,
  IFxImportResult,
  IFxOverview,
  IFxRate,
  importRates,
  saveFxSettings,
  updateRate
} from './fx-api';

/** The scroll area and the fixed button row every dialog here is made of. */
const BODY = 'min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-5';
const FOOTER = 'flex flex-none flex-wrap justify-end gap-3 px-6 pt-5 pb-6';

// ── Add or edit a rate ──────────────────────────────────────────────────────────────────────────

export function RateDialog({
  fx,
  editing,
  currency,
  today,
  locale,
  onClose,
  onSaved
}: {
  fx: IFxOverview;
  /** The rate being edited; null adds one. */
  editing: IFxRate | null;
  /** The currency a new rate starts with (the one whose history is open). */
  currency: string | null;
  /** Today in the workspace's timezone, the new rate's first day. */
  today: string;
  locale?: string;
  onClose: () => void;
  /** After a save, with the rate's currency (the page opens its history). */
  onSaved: (code: string) => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const base = baseOrPending(fx);
  const [form, setForm] = useState<IRateForm>(() =>
    editing
      ? { currency: editing.currency, rate: String(editing.rate), effective_on: editing.effective_on.slice(0, 10) }
      : { currency: currency && currency !== base ? currency : '', rate: '', effective_on: today }
  );
  const [submitted, setSubmitted] = useState(false);
  const [serverErrors, setServerErrors] = useState<RateProblems>({});
  const [saving, setSaving] = useState(false);

  const problems = rateProblems(form, base);
  const shown: RateProblems = { ...(submitted ? problems : {}), ...serverErrors };
  const rate = parseDecimal(form.rate);

  const set = (key: keyof IRateForm, value: string): void => {
    setForm((current) => ({ ...current, [key]: value }));
    // Drop the field's server message (a key left as undefined would hide the field's own check below).
    setServerErrors((current) => {
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    setSubmitted(true);
    if (Object.keys(problems).length || rate === null || saving) return;
    setSaving(true);
    try {
      if (editing) await updateRate(editing.id, { rate, effective_on: form.effective_on });
      else await addRate({ currency: form.currency, rate, effective_on: form.effective_on });
      toast.success(editing ? 'Rate saved' : 'Rate added');
      void queryClient.invalidateQueries({ queryKey: FX_KEY });
      onSaved(form.currency);
      onClose();
    } catch (error) {
      const fields = rateErrorsFrom(error, form, locale);
      if (fields) setServerErrors(fields);
      else toast.error(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && !saving && onClose()}>
      <DialogContent
        title={editing ? `Edit the ${editing.currency} rate` : 'Add an exchange rate'}
        description={`A rate says how much of a currency 1 ${base} buys, from its day on.`}
        width="max-w-[32rem]"
      >
        <form onSubmit={(event) => void submit(event)} className="flex min-h-0 flex-col" noValidate>
          <div className={BODY}>
            {!fx.base && !editing && (
              <p className="rounded-lg bg-gray-50 px-4 py-3 text-[0.8125rem] leading-relaxed text-gray-600">
                This is the workspace&apos;s first rate, so it also sets the base: <strong>{base}</strong>, the
                workspace currency. Every rate is then written as 1 {base} = so much of another currency.
              </p>
            )}
            <div>
              <FieldLabel htmlFor="fx-rate-currency">Currency</FieldLabel>
              {editing ? (
                <p id="fx-rate-currency" className="text-[0.9375rem] font-semibold text-gray-900">
                  {editing.currency}
                </p>
              ) : (
                <CurrencySelect
                  id="fx-rate-currency"
                  value={form.currency}
                  onChange={(code) => set('currency', code)}
                  exclude={[base]}
                  invalid={Boolean(shown.currency)}
                  aria-describedby={shown.currency ? 'fx-rate-currency-error' : undefined}
                />
              )}
              <FieldError id="fx-rate-currency-error">{shown.currency}</FieldError>
            </div>
            <div>
              <FieldLabel htmlFor="fx-rate-value">Rate</FieldLabel>
              <TextInput
                id="fx-rate-value"
                inputMode="decimal"
                autoComplete="off"
                value={form.rate}
                onChange={(event) => set('rate', event.target.value)}
                placeholder="0.92"
                invalid={Boolean(shown.rate)}
                aria-describedby="fx-rate-value-note"
              />
              {shown.rate ? (
                <FieldError id="fx-rate-value-note">{shown.rate}</FieldError>
              ) : (
                <FieldHelp id="fx-rate-value-note">
                  {rate !== null && rate > 0 && form.currency
                    ? rateSentence(base, form.currency, rate, locale)
                    : `How much of the currency 1 ${base} buys.`}
                </FieldHelp>
              )}
            </div>
            <div>
              <FieldLabel htmlFor="fx-rate-day">Starts on</FieldLabel>
              <TextInput
                id="fx-rate-day"
                type="date"
                // the global field style leaves date inputs out
                className="rounded-md border border-gray-300 bg-white px-3 text-gray-900 focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none"
                value={form.effective_on}
                onChange={(event) => set('effective_on', event.target.value)}
                invalid={Boolean(shown.effective_on)}
                aria-describedby="fx-rate-day-note"
              />
              {shown.effective_on ? (
                <FieldError id="fx-rate-day-note">{shown.effective_on}</FieldError>
              ) : (
                <FieldHelp id="fx-rate-day-note">The rate counts from this day until the next rate.</FieldHelp>
              )}
            </div>
          </div>
          <div className={FOOTER}>
            <DialogClose asChild>
              <Button variant="outline" disabled={saving}>
                Cancel
              </Button>
            </DialogClose>
            <Button type="submit" loading={saving}>
              {editing ? 'Save rate' : 'Add rate'}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// ── Import a CSV ────────────────────────────────────────────────────────────────────────────────

/** The preview shows this many error lines; the rest are counted. */
const ERRORS_SHOWN = 50;

function Count({ label, value }: { label: string; value: number }): ReactElement {
  return (
    <div className="min-w-0 rounded-lg bg-gray-50 px-3 py-2.5">
      <p className="text-xs font-semibold text-gray-500">{label}</p>
      <p className="mt-0.5 text-lg font-bold text-gray-900 tabular-nums">{value.toLocaleString()}</p>
    </div>
  );
}

export function ImportRatesDialog({ onClose }: { onClose: () => void }): ReactElement {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [preview, setPreview] = useState<IFxImportResult | null>(null);
  const [importing, setImporting] = useState(false);

  const busy = checking || importing;

  // A picked file is checked at once with a dry run, which writes nothing.
  const pick = (event: ChangeEvent<HTMLInputElement>): void => {
    const next = event.target.files?.[0] ?? null;
    event.target.value = '';
    if (!next) return;
    setFile(next);
    setPreview(null);
    const fileProblem = csvFileProblem(next);
    setProblem(fileProblem);
    if (fileProblem) return;
    setChecking(true);
    importRates(next, true)
      .then(setPreview)
      .catch((error: unknown) => setProblem(error instanceof Error ? error.message : String(error)))
      .finally(() => setChecking(false));
  };

  const run = async (): Promise<void> => {
    if (!file || !canImport(preview)) return;
    setImporting(true);
    try {
      const result = await importRates(file, false);
      if (!result.written || result.errors.length) {
        // The rates changed since the dry run: show what the server found now.
        setPreview(result);
        return;
      }
      toast.success(importDone(result));
      void queryClient.invalidateQueries({ queryKey: FX_KEY });
      onClose();
    } catch (error) {
      if (error instanceof ApiError && error.status < 500) setProblem(error.message);
      else toast.error(error);
    } finally {
      setImporting(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && !importing && onClose()}>
      <DialogContent
        title="Import exchange rates"
        description="A CSV file with the columns currency, rate and effective_on (date works too). A row for a day that already has a rate updates it."
        width="max-w-[36rem]"
      >
        <div className="flex min-h-0 flex-col">
          <div className={BODY}>
            <input ref={input} type="file" accept=".csv,text/csv" className="hidden" onChange={pick} />
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-gray-300 px-4 py-4">
              <FileSpreadsheet className="h-6 w-6 flex-none text-gray-500" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-gray-900">{file ? file.name : 'No file chosen'}</p>
                <p className="text-xs text-gray-500">
                  {file
                    ? `${Math.max(1, Math.round(file.size / 1024)).toLocaleString()} KB`
                    : 'A .csv file, up to 2 MB'}
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={() => input.current?.click()} disabled={busy}>
                <Upload className="h-4 w-4" aria-hidden />
                {file ? 'Choose another file' : 'Choose a CSV file'}
              </Button>
            </div>

            {!file && (
              <div>
                <p className="text-xs font-bold tracking-[0.08em] text-gray-500 uppercase">Example</p>
                <pre className="mt-1.5 overflow-x-auto rounded-lg bg-gray-50 px-3 py-2.5 font-mono text-xs text-gray-700">
                  {'currency,rate,effective_on\nEUR,0.92,2026-12-01\nGBP,0.79,2026-12-01'}
                </pre>
              </div>
            )}

            {checking && (
              <p className="flex items-center gap-2 text-sm text-gray-600" aria-live="polite">
                <Spinner className="h-4 w-4" /> Checking the file...
              </p>
            )}
            {problem && <FieldError>{problem}</FieldError>}

            {preview && (
              <div className="space-y-3" aria-live="polite">
                <div className="grid grid-cols-3 gap-2">
                  <Count label="To add" value={preview.added} />
                  <Count label="To update" value={preview.updated} />
                  <Count label="Unchanged" value={preview.unchanged} />
                </div>
                <p
                  className={preview.errors.length ? 'text-[0.8125rem] text-red-600' : 'text-[0.8125rem] text-gray-700'}
                >
                  {importPreview(preview)}
                </p>
                {preview.errors.length > 0 && (
                  <ul className="divide-y divide-gray-100 rounded-lg border border-red-200 text-[0.8125rem]">
                    {preview.errors.slice(0, ERRORS_SHOWN).map((error) => (
                      <li key={`${error.line}-${error.message}`} className="flex gap-3 px-3 py-2">
                        <span className="flex-none font-mono text-xs text-gray-500 tabular-nums">
                          Line {error.line}
                        </span>
                        <span className="min-w-0 text-gray-800">{error.message}</span>
                      </li>
                    ))}
                    {preview.errors.length > ERRORS_SHOWN && (
                      <li className="px-3 py-2 text-gray-500">
                        and {(preview.errors.length - ERRORS_SHOWN).toLocaleString()} more
                      </li>
                    )}
                  </ul>
                )}
              </div>
            )}
          </div>
          <div className={FOOTER}>
            <DialogClose asChild>
              <Button variant="outline" disabled={importing}>
                Cancel
              </Button>
            </DialogClose>
            <Button onClick={() => void run()} disabled={!canImport(preview) || checking} loading={importing}>
              Import rates
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// ── Change the base ─────────────────────────────────────────────────────────────────────────────

export function ChangeBaseDialog({
  fx,
  locale,
  onClose
}: {
  fx: IFxOverview;
  locale?: string;
  onClose: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const old = fx.base ?? fx.workspace_currency;
  const picked = fx.currencies.find((currency) => currency.code === code);

  const submit = async (): Promise<void> => {
    if (!code || saving) return;
    setSaving(true);
    try {
      const next = await saveFxSettings({ base: code });
      queryClient.setQueryData(fxKeys.overview, next);
      void queryClient.invalidateQueries({ queryKey: FX_KEY });
      toast.success(`The base is now ${code}`);
      onClose();
    } catch (failure) {
      const field = failure instanceof ApiError ? failure.fields.base : undefined;
      if (field) setError(field);
      else toast.error(failure);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && !saving && onClose()}>
      <DialogContent
        title="Change the base currency"
        description={`Rates are written against ${old} today: 1 ${old} = so much of each currency.`}
        width="max-w-[32rem]"
      >
        <div className="flex min-h-0 flex-col">
          <div className={BODY}>
            <div>
              <FieldLabel htmlFor="fx-new-base">New base</FieldLabel>
              <CurrencySelect
                id="fx-new-base"
                value={code}
                onChange={(next) => {
                  setCode(next);
                  setError(null);
                }}
                only={fx.currencies.map((currency) => currency.code)}
                invalid={Boolean(error)}
                aria-describedby={error ? 'fx-new-base-error' : undefined}
              />
              <FieldError id="fx-new-base-error">{error}</FieldError>
              {!error && <FieldHelp>Only a currency that already has rates can be the base.</FieldHelp>}
            </div>
            <div className="rounded-lg bg-gray-50 px-4 py-3 text-[0.8125rem] leading-relaxed text-gray-600">
              <p>
                Every stored rate is re-based: each one is worked out again so it reads 1 {code || 'new base'} = so much
                of its currency, instead of 1 {old} = so much. Conversions give the same results; only the way the rates
                are written changes.
              </p>
              {picked && (
                <p className="mt-2">
                  For example, the latest {picked.code} rate,{' '}
                  {rateSentence(old, picked.code, picked.latest_rate, locale)} on {formatDay(picked.latest_on, locale)},
                  becomes {rateSentence(picked.code, old, 1 / picked.latest_rate, locale)}.
                </p>
              )}
            </div>
          </div>
          <div className={FOOTER}>
            <DialogClose asChild>
              <Button variant="outline" disabled={saving}>
                Cancel
              </Button>
            </DialogClose>
            <Button onClick={() => void submit()} disabled={!code} loading={saving}>
              Re-base every rate
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
