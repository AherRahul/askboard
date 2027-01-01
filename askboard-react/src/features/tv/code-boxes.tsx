/**
 * "Code on the TV" (plan 06, 3.17 and 3.19): six boxes, one character each. Typing moves to the next box,
 * Backspace on an empty box goes back, and pasting all six characters fills every box. Letters show in upper
 * case; characters a code never has (0, O, 1, I, L, spaces) are dropped.
 */
import clsx from 'clsx';
import { ClipboardEvent, KeyboardEvent, ReactElement, useRef } from 'react';
import { cleanCode, CODE_LENGTH } from './tv-logic';

export function CodeBoxes({
  id,
  value,
  onChange,
  invalid = false,
  autoFocus = false,
  describedBy
}: {
  /** the first box's id, for the field's label */
  id: string;
  value: string;
  onChange: (code: string) => void;
  invalid?: boolean;
  autoFocus?: boolean;
  describedBy?: string;
}): ReactElement {
  const boxes = useRef<(HTMLInputElement | null)[]>([]);
  const focus = (index: number): void => boxes.current[Math.max(0, Math.min(CODE_LENGTH - 1, index))]?.focus();

  /** Text typed or pasted into a box: it replaces that box and runs on into the next ones. */
  const put = (index: number, text: string): void => {
    const typed = cleanCode(text);
    if (!typed) return;
    const start = Math.min(index, value.length);
    const next = cleanCode(value.slice(0, start) + typed + value.slice(start + typed.length));
    onChange(next);
    focus(start + typed.length);
  };

  const onKeyDown = (index: number, event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'Backspace') {
      event.preventDefault();
      if (value[index]) onChange(value.slice(0, index) + value.slice(index + 1));
      else if (index > 0) {
        onChange(value.slice(0, index - 1) + value.slice(index));
        focus(index - 1);
      }
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault();
      focus(index - 1);
    } else if (event.key === 'ArrowRight') {
      event.preventDefault();
      focus(index + 1);
    }
  };

  const onPaste = (index: number, event: ClipboardEvent<HTMLInputElement>): void => {
    event.preventDefault();
    put(index, event.clipboardData.getData('text'));
  };

  return (
    <div className="flex gap-2" role="group" aria-describedby={describedBy}>
      {Array.from({ length: CODE_LENGTH }, (_, index) => (
        <input
          key={index}
          ref={(element) => {
            boxes.current[index] = element;
          }}
          id={index === 0 ? id : undefined}
          aria-label={index === 0 ? undefined : `Character ${index + 1} of ${CODE_LENGTH}`}
          aria-invalid={invalid || undefined}
          value={value[index] ?? ''}
          autoFocus={autoFocus && index === 0}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          inputMode="text"
          maxLength={CODE_LENGTH}
          onFocus={(event) => event.currentTarget.select()}
          onChange={(event) => put(index, event.target.value)}
          onKeyDown={(event) => onKeyDown(index, event)}
          onPaste={(event) => onPaste(index, event)}
          className={clsx(
            '!h-12 !w-11 !px-0 text-center font-mono text-xl font-bold uppercase',
            invalid && '!border-red-500'
          )}
        />
      ))}
    </div>
  );
}
