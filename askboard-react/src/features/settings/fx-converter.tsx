/**
 * Settings > Currencies & exchange rates, the Converter card: an amount, from, to and an optional day, answered by
 * GET /fx/convert as the person types ("100.00 EUR = 9,010.00 INR", then the rate it used). It offers the currencies
 * a chart or board can show: the workspace currency, the base, and each currency with rates.
 */
import { ArrowLeftRight, Calculator, X } from 'lucide-react';
import { ReactElement, useMemo, useState } from 'react';
import { FieldLabel, TextInput } from '../../shared/ui/field';
import { Spinner } from '../../shared/ui/spinner';
import { useDebounced } from '../../shared/utils/use-debounced';
import { conversionText, isDay, parseDecimal, switchableCodes } from './currencies-logic';
import CurrencySelect from './currency-select';
import { IFxOverview, useConversion, usePreferenceOptions } from './fx-api';
import SectionCard from './section-card';

export default function ConverterCard({ fx, locale }: { fx: IFxOverview; locale?: string }): ReactElement {
  const codes = switchableCodes(fx);
  const options = usePreferenceOptions();
  const [amount, setAmount] = useState('100');
  const [from, setFrom] = useState(() => fx.currencies[0]?.code ?? fx.workspace_currency);
  const [to, setTo] = useState(() =>
    fx.workspace_currency !== from ? fx.workspace_currency : (fx.base ?? fx.workspace_currency)
  );
  const [on, setOn] = useState('');

  const settled = useDebounced(amount, 300);
  const value = parseDecimal(settled);
  const day = isDay(on) ? on : '';
  const ready = fx.currencies.length > 0 && value !== null && Boolean(from && to);
  const conversion = useConversion({ amount: value ?? 0, from, to, on: day }, ready);

  // Each currency's own decimals (JPY 0, KWD 3) from the ISO list; 2 when it isn't listed.
  const minorUnits = useMemo(() => {
    const units = new Map((options.data?.currencies ?? []).map((currency) => [currency.code, currency.minor_units]));
    return (code: string): number => units.get(code) ?? 2;
  }, [options.data]);

  const answer = conversion.data && ready ? conversionText(conversion.data, locale, minorUnits) : null;

  const card = {
    id: 'setting-fx-converter',
    icon: Calculator,
    title: 'Converter',
    subtitle: 'Check a conversion with the rates stored here, at the latest rate or for a given day.'
  };

  if (fx.currencies.length === 0) {
    return (
      <SectionCard {...card}>
        <p className="rounded-lg bg-gray-50 px-4 py-3 text-[0.8125rem] text-gray-600">
          Once there are rates, convert an amount here to check them.
        </p>
      </SectionCard>
    );
  }

  return (
    <SectionCard {...card}>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_auto_minmax(0,1.3fr)_minmax(0,1fr)] xl:items-end">
        <div className="min-w-0">
          <FieldLabel htmlFor="fx-convert-amount">Amount</FieldLabel>
          <TextInput
            id="fx-convert-amount"
            inputMode="decimal"
            autoComplete="off"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            invalid={settled.trim() !== '' && value === null}
          />
        </div>
        <div className="min-w-0">
          <FieldLabel htmlFor="fx-convert-from">From</FieldLabel>
          <CurrencySelect id="fx-convert-from" value={from} onChange={setFrom} only={codes} />
        </div>
        <button
          type="button"
          aria-label="Swap the currencies"
          title="Swap the currencies"
          onClick={() => {
            setFrom(to);
            setTo(from);
          }}
          className="hidden h-11 w-11 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900 xl:grid"
        >
          <ArrowLeftRight className="h-4 w-4" aria-hidden />
        </button>
        <div className="min-w-0">
          <FieldLabel
            htmlFor="fx-convert-to"
            aside={
              <button
                type="button"
                onClick={() => {
                  setFrom(to);
                  setTo(from);
                }}
                className="text-xs font-semibold text-blue-600 hover:text-blue-700 xl:hidden"
              >
                Swap
              </button>
            }
          >
            To
          </FieldLabel>
          <CurrencySelect id="fx-convert-to" value={to} onChange={setTo} only={codes} />
        </div>
        <div className="min-w-0">
          <FieldLabel
            htmlFor="fx-convert-day"
            aside={
              on && (
                <button
                  type="button"
                  onClick={() => setOn('')}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700"
                >
                  <X className="h-3 w-3" aria-hidden />
                  Latest
                </button>
              )
            }
          >
            Day (optional)
          </FieldLabel>
          {/* the global field style leaves date inputs out */}
          <TextInput
            id="fx-convert-day"
            type="date"
            value={on}
            onChange={(event) => setOn(event.target.value)}
            className="rounded-md border border-gray-300 bg-white px-3 text-gray-900 focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none"
          />
        </div>
      </div>

      <div className="mt-5 min-h-[4.5rem] rounded-lg bg-gray-50 px-4 py-3" aria-live="polite">
        {!ready ? (
          <p className="text-sm text-gray-500">Enter an amount to convert.</p>
        ) : conversion.isError ? (
          <p className="text-sm text-red-600">{conversion.error.message}</p>
        ) : !answer ? (
          <p className="flex items-center gap-2 text-sm text-gray-500">
            <Spinner className="h-4 w-4" /> Converting...
          </p>
        ) : 'missing' in answer ? (
          <p className="text-sm text-gray-700">{answer.missing}</p>
        ) : (
          <>
            <p className="text-lg font-bold break-words text-gray-900 tabular-nums">{answer.headline}</p>
            <p className="mt-0.5 text-[0.8125rem] text-gray-600">{answer.detail}</p>
          </>
        )}
      </div>
    </SectionCard>
  );
}
