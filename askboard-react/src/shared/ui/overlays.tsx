/**
 * Overlays on Radix primitives: dialog, dropdown menu, popover, tooltip.
 * Radix handles focus trapping, Esc, outside clicks and aria; these wrappers only style them.
 */
import * as DialogPrimitive from '@radix-ui/react-dialog';
import * as MenuPrimitive from '@radix-ui/react-dropdown-menu';
import * as PopoverPrimitive from '@radix-ui/react-popover';
import * as TooltipPrimitive from '@radix-ui/react-tooltip';
import clsx from 'clsx';
import { X } from 'lucide-react';
import { ComponentPropsWithoutRef, forwardRef, ReactElement, ReactNode } from 'react';

// ── Dialog ──────────────────────────────────────────────────────────────────────────────────────

export const Dialog = DialogPrimitive.Root;
export const DialogClose = DialogPrimitive.Close;
/** For a dialog that draws its own header (`bare`): the title and description screen readers announce. */
export const DialogTitle = DialogPrimitive.Title;
export const DialogDescription = DialogPrimitive.Description;

interface IDialogContentProps extends Omit<ComponentPropsWithoutRef<typeof DialogPrimitive.Content>, 'title'> {
  title: ReactNode;
  description?: ReactNode;
  /** Hide the title visually (the launcher has its own header) but keep it for screen readers. */
  hideTitle?: boolean;
  width?: string;
  showClose?: boolean;
  /** Draw no header: the children render their own, with DialogTitle (and DialogDescription). */
  bare?: boolean;
}

/** A centred modal over a dimmed, blurred page; one scroll area; close X at the top right. */
export const DialogContent = forwardRef<HTMLDivElement, IDialogContentProps>(function DialogContent(
  {
    title,
    description,
    hideTitle = false,
    width = 'max-w-[32.5rem]',
    showClose = true,
    bare = false,
    className,
    children,
    ...rest
  },
  ref
): ReactElement {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-scrim/40 backdrop-blur-[2px]" />
      <DialogPrimitive.Content
        ref={ref}
        className={clsx(
          'fixed top-1/2 left-1/2 z-50 flex max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-lg bg-white shadow-xl focus:outline-none',
          width,
          className
        )}
        // Radix wants an explicit undefined when a dialog has no description.
        {...(description ? {} : { 'aria-describedby': undefined })}
        {...rest}
      >
        {bare ? null : hideTitle ? (
          <DialogPrimitive.Title className="sr-only">{title}</DialogPrimitive.Title>
        ) : (
          <div className="flex-none px-6 pt-6 pr-14">
            <DialogPrimitive.Title className="text-lg font-bold text-gray-900">{title}</DialogPrimitive.Title>
            {description && (
              <DialogPrimitive.Description className="mt-1 text-sm text-gray-500">
                {description}
              </DialogPrimitive.Description>
            )}
          </div>
        )}
        {!bare && hideTitle && description && (
          <DialogPrimitive.Description className="sr-only">{description}</DialogPrimitive.Description>
        )}
        {children}
        {showClose && (
          <DialogPrimitive.Close
            aria-label="Close"
            className="absolute top-4 right-4 grid h-8 w-8 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
          >
            <X className="h-4 w-4" />
          </DialogPrimitive.Close>
        )}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
});

// ── Dropdown menu ───────────────────────────────────────────────────────────────────────────────

export const Menu = MenuPrimitive.Root;
export const MenuTrigger = MenuPrimitive.Trigger;

export function MenuContent({
  children,
  className,
  align = 'end'
}: {
  children: ReactNode;
  className?: string;
  align?: 'start' | 'end' | 'center';
}): ReactElement {
  return (
    <MenuPrimitive.Portal>
      <MenuPrimitive.Content
        align={align}
        sideOffset={8}
        className={clsx('z-50 min-w-[13.875rem] rounded-lg border border-gray-200 bg-white p-1.5 shadow-lg', className)}
      >
        {children}
      </MenuPrimitive.Content>
    </MenuPrimitive.Portal>
  );
}

export function MenuLabel({ children }: { children: ReactNode }): ReactElement {
  return <MenuPrimitive.Label className="px-2.5 py-2 text-sm font-bold text-gray-900">{children}</MenuPrimitive.Label>;
}

export function MenuSeparator(): ReactElement {
  return <MenuPrimitive.Separator className="my-1 h-px bg-gray-200" />;
}

export function MenuItem({
  children,
  onSelect,
  danger = false
}: {
  children: ReactNode;
  onSelect?: () => void;
  danger?: boolean;
}): ReactElement {
  return (
    <MenuPrimitive.Item
      onSelect={onSelect}
      className={clsx(
        'flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-2 text-sm outline-none select-none data-[highlighted]:bg-gray-100',
        danger ? 'text-red-600' : 'text-gray-800'
      )}
    >
      {children}
    </MenuPrimitive.Item>
  );
}

// ── Popover ─────────────────────────────────────────────────────────────────────────────────────

export const Popover = PopoverPrimitive.Root;
export const PopoverTrigger = PopoverPrimitive.Trigger;

export function PopoverContent({
  children,
  className,
  align = 'end'
}: {
  children: ReactNode;
  className?: string;
  align?: 'start' | 'end' | 'center';
}): ReactElement {
  return (
    <PopoverPrimitive.Portal>
      <PopoverPrimitive.Content
        align={align}
        sideOffset={8}
        className={clsx('z-50 rounded-lg border border-gray-200 bg-white shadow-lg focus:outline-none', className)}
      >
        {children}
      </PopoverPrimitive.Content>
    </PopoverPrimitive.Portal>
  );
}

// ── Tooltip ─────────────────────────────────────────────────────────────────────────────────────

export const TooltipProvider = TooltipPrimitive.Provider;

/** A small dark label beside its trigger (the sidebar rail names its icons this way). */
export function Tooltip({
  label,
  children,
  side = 'right'
}: {
  label: ReactNode;
  children: ReactElement;
  side?: 'right' | 'top' | 'bottom' | 'left';
}): ReactElement {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          side={side}
          sideOffset={8}
          className="z-50 rounded-md bg-gray-900 px-2.5 py-1.5 text-xs font-medium text-white shadow-md"
        >
          {label}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
