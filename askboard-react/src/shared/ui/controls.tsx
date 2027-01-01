/**
 * Choice controls on Radix primitives: select, checkbox, switch.
 */
import * as CheckboxPrimitive from '@radix-ui/react-checkbox';
import * as SelectPrimitive from '@radix-ui/react-select';
import * as SwitchPrimitive from '@radix-ui/react-switch';
import clsx from 'clsx';
import { Check, ChevronDown } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';

// ── Select ──────────────────────────────────────────────────────────────────────────────────────

export interface ISelectOption {
  value: string;
  label: string;
  /** Listed but can't be picked (a connection that can't connect). */
  disabled?: boolean;
}

interface ISelectProps {
  id?: string;
  value: string;
  options: ISelectOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
  placeholder?: string;
  'aria-label'?: string;
  className?: string;
}

/** A white field with a chevron; the list opens under it and scrolls. */
export function Select({
  id,
  value,
  options,
  onChange,
  disabled,
  placeholder,
  className,
  ...rest
}: ISelectProps): ReactElement {
  return (
    <SelectPrimitive.Root value={value} onValueChange={onChange} disabled={disabled}>
      <SelectPrimitive.Trigger
        id={id}
        aria-label={rest['aria-label']}
        className={clsx(
          'flex h-11 w-full items-center justify-between gap-2 rounded-md border border-gray-300 bg-white px-3 text-left text-[0.9375rem] text-gray-900 shadow-xs',
          'focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none disabled:cursor-not-allowed disabled:bg-gray-50 disabled:text-gray-500',
          className
        )}
      >
        <span className="truncate">
          <SelectPrimitive.Value placeholder={placeholder} />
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
            {options.map((option) => (
              <SelectPrimitive.Item
                key={option.value}
                value={option.value}
                disabled={option.disabled}
                className="relative flex cursor-pointer items-center rounded-sm py-2 pr-3 pl-8 text-sm text-gray-800 outline-none select-none data-[disabled]:cursor-not-allowed data-[disabled]:text-gray-400 data-[highlighted]:bg-gray-100 data-[state=checked]:font-semibold"
              >
                <SelectPrimitive.ItemIndicator className="absolute left-2.5">
                  <Check className="h-4 w-4 text-blue-600" />
                </SelectPrimitive.ItemIndicator>
                <SelectPrimitive.ItemText>{option.label}</SelectPrimitive.ItemText>
              </SelectPrimitive.Item>
            ))}
          </SelectPrimitive.Viewport>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}

// ── Checkbox ────────────────────────────────────────────────────────────────────────────────────

interface ICheckboxProps {
  id?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  children?: ReactNode;
  invalid?: boolean;
  /** The round box of the connector forms (SSL row, ADVANCED options). */
  round?: boolean;
  disabled?: boolean;
}

export function Checkbox({
  id,
  checked,
  onChange,
  children,
  invalid = false,
  round = false,
  disabled = false
}: ICheckboxProps): ReactElement {
  return (
    <label
      htmlFor={id}
      className={clsx(
        'inline-flex items-start gap-2.5 text-sm text-gray-700',
        disabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'
      )}
    >
      <CheckboxPrimitive.Root
        id={id}
        checked={checked}
        disabled={disabled}
        onCheckedChange={(state) => onChange(state === true)}
        aria-invalid={invalid || undefined}
        className={clsx(
          'mt-px grid h-5 w-5 flex-none place-items-center border bg-white data-[state=checked]:border-blue-600 data-[state=checked]:bg-blue-600',
          round ? 'rounded-full' : 'rounded-[0.3125rem]',
          invalid ? 'border-red-500' : round ? 'border-blue-600' : 'border-gray-400'
        )}
      >
        <CheckboxPrimitive.Indicator>
          <Check className="h-3.5 w-3.5 text-white" strokeWidth={3} />
        </CheckboxPrimitive.Indicator>
      </CheckboxPrimitive.Root>
      {children && <span className="leading-5">{children}</span>}
    </label>
  );
}

// ── Switch ──────────────────────────────────────────────────────────────────────────────────────

export function Switch({
  id,
  checked,
  onChange,
  disabled,
  label
}: {
  id?: string;
  checked: boolean;
  onChange: (on: boolean) => void;
  disabled?: boolean;
  label: string;
}): ReactElement {
  return (
    <SwitchPrimitive.Root
      id={id}
      checked={checked}
      onCheckedChange={onChange}
      disabled={disabled}
      aria-label={label}
      className="relative h-6 w-11 flex-none rounded-full bg-gray-300 transition-colors data-[state=checked]:bg-blue-600 disabled:opacity-50"
    >
      <SwitchPrimitive.Thumb className="block h-5 w-5 translate-x-0.5 rounded-full bg-white shadow-sm transition-transform data-[state=checked]:translate-x-[1.375rem]" />
    </SwitchPrimitive.Root>
  );
}
