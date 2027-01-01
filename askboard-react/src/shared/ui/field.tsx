/**
 * Form fields: a label, the control, then either the field's error (red) or a helper line (grey).
 * Inputs can carry an icon at the left (mail, lock, building) and something at the right (the eye).
 */
import clsx from 'clsx';
import { AlertCircle, Eye, EyeOff, LucideIcon } from 'lucide-react';
import { forwardRef, InputHTMLAttributes, ReactElement, ReactNode, useId, useState } from 'react';

// ── Label, helper and error lines ───────────────────────────────────────────────────────────────

export function FieldLabel({ htmlFor, children, aside }: { htmlFor?: string; children: ReactNode; aside?: ReactNode }): ReactElement {
  return (
    <div className="mb-1.5 flex items-center justify-between gap-3">
      <label htmlFor={htmlFor} className="text-sm font-medium text-gray-900">
        {children}
      </label>
      {aside}
    </div>
  );
}

export function FieldError({ id, children }: { id?: string; children?: ReactNode }): ReactElement | null {
  if (!children) return null;
  return (
    <p id={id} role="alert" className="mt-1.5 text-[0.8125rem] text-red-600">
      {children}
    </p>
  );
}

export function FieldHelp({ id, children, good = false }: { id?: string; children: ReactNode; good?: boolean }): ReactElement {
  return (
    <p id={id} className={clsx('mt-1.5 text-[0.8125rem] leading-snug', good ? 'text-green-600' : 'text-gray-500')}>
      {children}
    </p>
  );
}

/** The red box above a form ("Invalid email or password"). */
export function FormAlert({ children }: { children?: ReactNode }): ReactElement | null {
  if (!children) return null;
  return (
    <div role="alert" className="mb-4 flex items-start gap-2 rounded-md border border-red-200 bg-red-100/60 px-3 py-2.5 text-sm text-red-700">
      <AlertCircle className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
      <span>{children}</span>
    </div>
  );
}

// ── Inputs ──────────────────────────────────────────────────────────────────────────────────────

export interface ITextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  icon?: LucideIcon;
  right?: ReactNode;
  invalid?: boolean;
}

export const TextInput = forwardRef<HTMLInputElement, ITextInputProps>(function TextInput(
  { icon: Icon, right, invalid = false, className, ...rest },
  ref
): ReactElement {
  return (
    <div className="relative">
      {Icon && <Icon className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-gray-500" aria-hidden />}
      <input
        ref={ref}
        aria-invalid={invalid || undefined}
        className={clsx(
          'h-11 w-full text-[0.9375rem]',
          Icon && '!pl-10',
          right && '!pr-11',
          invalid && '!border-red-500',
          className
        )}
        {...rest}
      />
      {right && <div className="absolute top-1/2 right-2 -translate-y-1/2">{right}</div>}
    </div>
  );
});

/** A password input with the eye button at the right. */
export const PasswordInput = forwardRef<HTMLInputElement, Omit<ITextInputProps, 'right' | 'type'>>(function PasswordInput(props, ref): ReactElement {
  const [shown, setShown] = useState(false);
  return (
    <TextInput
      ref={ref}
      type={shown ? 'text' : 'password'}
      right={
        <button
          type="button"
          onClick={() => setShown((value) => !value)}
          className="grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:text-gray-800"
          aria-label={shown ? 'Hide password' : 'Show password'}
        >
          {shown ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </button>
      }
      {...props}
    />
  );
});

// ── Label + input + error, in one ───────────────────────────────────────────────────────────────

export interface ITextFieldProps extends ITextInputProps {
  label: ReactNode;
  error?: string;
  help?: ReactNode;
  labelAside?: ReactNode;
  password?: boolean;
}

export const TextField = forwardRef<HTMLInputElement, ITextFieldProps>(function TextField(
  { label, error, help, labelAside, password = false, id, ...rest },
  ref
): ReactElement {
  const fallbackId = useId();
  const inputId = id ?? fallbackId;
  const describedBy = error ? `${inputId}-error` : help ? `${inputId}-help` : undefined;
  const Input = password ? PasswordInput : TextInput;
  return (
    <div>
      <FieldLabel htmlFor={inputId} aside={labelAside}>
        {label}
      </FieldLabel>
      <Input ref={ref} id={inputId} invalid={Boolean(error)} aria-describedby={describedBy} {...rest} />
      {error ? <FieldError id={`${inputId}-error`}>{error}</FieldError> : help ? <div id={`${inputId}-help`}>{help}</div> : null}
    </div>
  );
});
