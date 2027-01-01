/**
 * Keyboard rules for the site's full-screen layers (the phone menu sheet, an enlarged picture): while open,
 * focus moves into the layer, Tab and Shift+Tab stay inside it, and Escape closes it; when it closes, focus goes
 * back to the button that opened it (plan 12, 4.12 "focus return").
 */
import { RefObject, useEffect, useRef } from 'react';

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function useDialogFocus(
  open: boolean,
  layer: RefObject<HTMLElement | null>,
  trigger: RefObject<HTMLElement | null>,
  onClose: () => void
): void {
  // the latest onClose, without re-running the effect (and re-focusing) every render
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!open) return;
    const root = layer.current;
    const opener = trigger.current;
    const items = (): HTMLElement[] => (root ? Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)) : []);
    items()[0]?.focus();

    const onKey = (event: KeyboardEvent): void => {
      if (event.key === 'Escape') {
        event.preventDefault();
        close.current();
        return;
      }
      if (event.key !== 'Tab') return;
      const list = items();
      if (list.length === 0) return;
      const first = list[0];
      const last = list[list.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      // back to the button that opened the layer, if it is still on the page
      if (opener && document.contains(opener)) opener.focus();
    };
  }, [open, layer, trigger]);
}
