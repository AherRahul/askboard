/**
 * Unsaved changes (plan 00, section 3 item 4): a bar that rises from the foot of a page with
 * "Discard" and "Save changes", and the guard that asks "Leave without saving?" before a link inside
 * the app leaves the page (useBlocker); closing or reloading the tab gets the browser's own prompt.
 *
 * Settings sections and the dataset page (phase 03) use both.
 */
import { ReactElement, useEffect } from 'react';
import { useBlocker } from 'react-router-dom';
import { Button } from './button';
import { Dialog, DialogClose, DialogContent } from './overlays';

export interface IUnsavedBar {
  dirty: boolean;
  saving: boolean;
  onSave: () => void;
  onDiscard: () => void;
  /** False while a value is out of range (Save stays disabled; the field says why). */
  canSave?: boolean;
}

export function UnsavedChangesBar({ bar }: { bar: IUnsavedBar }): ReactElement {
  return (
    <div
      role="region"
      aria-label="Unsaved changes"
      className="dv-slide-up fixed inset-x-0 bottom-0 z-30 border-t border-gray-200 bg-white/95 backdrop-blur"
    >
      <div className="mx-auto flex max-w-[87.5rem] items-center justify-between gap-3 px-4 py-3 md:pl-[5.5rem]">
        <p className="text-sm font-semibold text-gray-900">Unsaved changes</p>
        <div className="flex gap-2">
          <Button variant="outline" onClick={bar.onDiscard} disabled={bar.saving}>
            Discard
          </Button>
          <Button onClick={bar.onSave} loading={bar.saving} disabled={bar.canSave === false}>
            Save changes
          </Button>
        </div>
      </div>
    </div>
  );
}

/** Blocks in-app navigation to another path while `dirty`, and asks the browser to confirm a tab close. */
export function useLeaveGuard(dirty: boolean): ReturnType<typeof useBlocker> {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname
  );
  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (event: BeforeUnloadEvent): void => {
      event.preventDefault();
      // Older browsers need a return value to show their prompt.
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [dirty]);
  return blocker;
}

export function LeaveDialog({ blocker }: { blocker: ReturnType<typeof useBlocker> }): ReactElement {
  return (
    <Dialog open={blocker.state === 'blocked'} onOpenChange={(open) => !open && blocker.reset?.()}>
      <DialogContent
        title="Leave without saving?"
        description="Your changes on this page haven't been saved."
        width="max-w-[26.25rem]"
      >
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <DialogClose asChild>
            <Button variant="outline">Stay</Button>
          </DialogClose>
          <Button variant="danger" onClick={() => blocker.proceed?.()}>
            Leave
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
