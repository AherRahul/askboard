/**
 * The board's currency switcher (currencies and exchange rates): a small "INR" button in the header that
 * opens "Show amounts in" with every currency the workspace can convert into. The view page and the public
 * link page draw it; they keep the pick in the address (`?currency=`) and send it with the data calls
 * (board-currency.ts). The caller draws it only when there is more than one choice.
 */
import clsx from 'clsx';
import { Check, ChevronDown, Coins } from 'lucide-react';
import { ReactElement } from 'react';
import { Menu, MenuContent, MenuItem, MenuLabel, MenuTrigger, Tooltip } from '../../shared/ui/overlays';
import type { ICurrencyChoice } from './board-currency';

export interface ICurrencySwitcherProps {
  choices: ICurrencyChoice[];
  /** the currency shown as chosen (the pick, else the board's or the workspace's) */
  value: string;
  onPick: (code: string) => void;
  /** 'toolbar' sits beside the view page's tool buttons; 'header' is an outline button for the public page */
  variant?: 'toolbar' | 'header';
}

export function CurrencySwitcher({
  choices,
  value,
  onPick,
  variant = 'toolbar'
}: ICurrencySwitcherProps): ReactElement {
  const label = value ? `Show amounts in: ${value}` : 'Show amounts in';
  return (
    <Menu>
      <Tooltip label="Show amounts in" side="bottom">
        <MenuTrigger asChild>
          <button
            type="button"
            aria-label={label}
            className={clsx(
              'inline-flex flex-none items-center gap-1.5 border border-gray-200 bg-white px-2.5 text-sm font-semibold text-gray-700 transition-colors hover:bg-gray-100 hover:text-gray-900',
              variant === 'toolbar' ? 'h-9 rounded-lg' : 'h-8 rounded-md'
            )}
          >
            <Coins className="h-4 w-4 flex-none text-gray-500" aria-hidden />
            <span>{value || 'Currency'}</span>
            <ChevronDown className="h-3.5 w-3.5 flex-none text-gray-500" aria-hidden />
          </button>
        </MenuTrigger>
      </Tooltip>
      <MenuContent className="max-h-[min(24rem,70dvh)] overflow-y-auto">
        <MenuLabel>Show amounts in</MenuLabel>
        {choices.map((choice) => (
          <MenuItem key={choice.code} onSelect={() => onPick(choice.code)}>
            <span className="grid w-4 flex-none place-items-center">
              {choice.code === value && <Check className="h-4 w-4 text-blue-600" aria-hidden />}
            </span>
            <span className="w-10 flex-none font-semibold text-gray-900">{choice.code}</span>
            <span className="min-w-0 truncate text-gray-500">{choice.name}</span>
            {choice.code === value && <span className="sr-only">(shown now)</span>}
          </MenuItem>
        ))}
        <p className="max-w-[16rem] px-2.5 pt-1.5 pb-1 text-xs text-gray-500">
          Money columns tagged with a currency are converted at the workspace&apos;s exchange rates.
        </p>
      </MenuContent>
    </Menu>
  );
}
