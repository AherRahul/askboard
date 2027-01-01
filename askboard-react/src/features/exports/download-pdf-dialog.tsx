/**
 * "Download as PDF" (plan 06, 3.12): paper, orientation, colours, the cover page and the filters in words.
 *
 * The PDF shows what the person sees now: their tab, filter picks, cross-filters and currency switcher pick go
 * with the request, and the server renders that state (4.7). "Download PDF" turns into a spinner with "Preparing PDF..."; the file
 * downloads, the dialog closes and the toast says "PDF downloaded". Past 20 seconds the dialog says it will
 * carry on in the background; closing it then doesn't stop the job (the file arrives as a toast).
 *
 * The same dialog serves a public page (`publicToken`): it starts and polls through the link, without the
 * cover page option. The choices are remembered in this browser, per person.
 */
import clsx from 'clsx';
import { FileDown } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Checkbox } from '../../shared/ui/controls';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import type { IFilterLike, IPageState } from '../dashboards/dashboards-logic';
import { useSession } from '../session/session';
import {
  downloadJobFile,
  ExportStarted,
  followJob,
  IFollowed,
  PDF_FAILED,
  PDF_READY,
  QUICK_MS,
  startPdf,
  startPublicPdf
} from './exports-api';
import { choicesKey, exportState, IPdfChoices, readChoices } from './exports-logic';

export const STILL_WORKING = "Still working. We'll keep going in the background and show it in Notifications.";

export interface IDownloadPdfDialogProps {
  /** the dashboard, inside the app; a public page sends `publicToken` instead (its reply has no id) */
  dashboardId?: number;
  /** the subtitle */
  name: string;
  /** the dashboard's cover page is on (`settings.cover.enabled`); ignored on public pages */
  hasCover: boolean;
  /** the tab on screen: null is the first tab (and the cover page) */
  tab: string | null;
  /** the dashboard's filters, so the PDF runs with the same values the tiles do (picks, else defaults) */
  filters: IFilterLike[];
  /** the filter picks and cross-filters on screen */
  state: IPageState;
  /** the time zone the page shows dates in (the "Made" line too) */
  tz: string;
  /** the board's currency switcher pick (`?currency=`), so the PDF shows the same amounts; null: none picked */
  currency?: string | null;
  /** a public page's link token: start and poll the job through the link */
  publicToken?: string | null;
  /** whose choices to remember (left out on public pages) */
  userId?: number | null;
  onClose: () => void;
}

function Choice({
  checked,
  onPick,
  title,
  text
}: {
  checked: boolean;
  onPick: () => void;
  title: string;
  text?: string;
}): ReactElement {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={checked}
      onClick={onPick}
      className={clsx(
        'flex min-h-[2.75rem] items-center gap-2.5 rounded-lg border px-3 py-2 text-left transition-colors',
        checked ? 'border-blue-600 bg-blue-50/60' : 'border-gray-200 bg-white hover:border-gray-300'
      )}
    >
      <span
        aria-hidden
        className={clsx(
          'grid h-4 w-4 flex-none place-items-center rounded-full border',
          checked ? 'border-blue-600' : 'border-gray-400'
        )}
      >
        {checked && <span className="h-2.5 w-2.5 rounded-full bg-blue-600" />}
      </span>
      <span className="min-w-0">
        <span className="block text-sm font-medium text-gray-900">{title}</span>
        {text && <span className="block text-xs text-gray-500">{text}</span>}
      </span>
    </button>
  );
}

function ChoiceRow({ label, children }: { label: string; children: ReactNode }): ReactElement {
  return (
    <div>
      <p className="mb-1.5 text-xs font-semibold text-gray-900">{label}</p>
      <div role="radiogroup" aria-label={label} className="grid grid-cols-2 gap-2">
        {children}
      </div>
    </div>
  );
}

export function DownloadPdfDialog({
  dashboardId,
  name,
  hasCover,
  tab,
  filters,
  state,
  tz,
  currency = null,
  publicToken = null,
  userId = null,
  onClose
}: IDownloadPdfDialogProps): ReactElement {
  const storageKey = choicesKey(publicToken ? null : userId);
  const [choices, setChoices] = useState<IPdfChoices>(() => readChoices(localStorage.getItem(storageKey)));
  const [working, setWorking] = useState(false);
  const [still, setStill] = useState(false);
  const followed = useRef<IFollowed | null>(null);
  const closed = useRef(false);
  const coverOption = !publicToken;
  const withCover = coverOption && hasCover;

  // Closing the dialog (or leaving the page) mid-way hands the job to the background. (Set on mount too:
  // React's development double run unmounts once before the real mount.)
  useEffect(() => {
    closed.current = false;
    return () => {
      closed.current = true;
      followed.current?.detach();
    };
  }, []);

  const set = <K extends keyof IPdfChoices>(key: K, value: IPdfChoices[K]): void =>
    setChoices((current) => ({ ...current, [key]: value }));

  const submit = async (): Promise<void> => {
    localStorage.setItem(storageKey, JSON.stringify(choices));
    setWorking(true);
    setStill(false);
    const body = exportState(tab, filters, state, tz, currency);
    let timer = 0;
    try {
      let started: ExportStarted;
      if (publicToken) started = await startPublicPdf(publicToken, choices, body);
      else if (dashboardId !== undefined) started = await startPdf(dashboardId, choices, body, withCover);
      else throw new Error('A PDF needs a board or a public link.');
      const follow = followJob({ jobId: started.job_id, publicToken }, PDF_FAILED);
      followed.current = follow;
      if (closed.current) follow.detach(); // closed while the job was being started
      timer = window.setTimeout(() => setStill(true), QUICK_MS);
      const job = await follow.done;
      if (closed.current) return; // the dialog closed: the follower takes it from here
      if (job.status !== 'done') {
        toast.error(job.error || PDF_FAILED);
        return;
      }
      await downloadJobFile(job);
      followed.current = null;
      toast.success(PDF_READY);
      onClose();
    } catch (error) {
      if (closed.current) return;
      // A refusal says why (no permission, the link's downloads off, 3 already running); anything else is generic.
      toast.error(error instanceof ApiError && error.status >= 400 && error.status < 500 ? error : PDF_FAILED);
    } finally {
      window.clearTimeout(timer);
      setWorking(false);
      setStill(false);
    }
  };

  const close = (): void => {
    closed.current = true;
    followed.current?.detach();
    onClose();
  };

  return (
    <Dialog open onOpenChange={(open) => !open && close()}>
      <DialogContent title="Download as PDF" description={name} width="max-w-[28rem]">
        <div className="flex min-h-0 flex-col gap-4 overflow-y-auto px-6 pt-4 pb-6">
          <ChoiceRow label="Paper">
            <Choice checked={choices.paper === 'a4'} onPick={() => set('paper', 'a4')} title="A4" />
            <Choice checked={choices.paper === 'letter'} onPick={() => set('paper', 'letter')} title="US Letter" />
          </ChoiceRow>
          <ChoiceRow label="Orientation">
            <Choice
              checked={choices.orientation === 'landscape'}
              onPick={() => set('orientation', 'landscape')}
              title="Landscape"
            />
            <Choice
              checked={choices.orientation === 'portrait'}
              onPick={() => set('orientation', 'portrait')}
              title="Portrait"
            />
          </ChoiceRow>
          <ChoiceRow label="Colors">
            <Choice
              checked={choices.colors === 'theme'}
              onPick={() => set('colors', 'theme')}
              title="As on screen"
              text="The board's theme"
            />
            <Choice
              checked={choices.colors === 'light'}
              onPick={() => set('colors', 'light')}
              title="Printer-friendly"
              text="White pages that save ink"
            />
          </ChoiceRow>
          <div className="flex flex-col gap-2.5">
            {coverOption && (
              <Checkbox
                id="pdf-cover"
                checked={withCover && choices.cover}
                disabled={!withCover}
                onChange={(checked) => set('cover', checked)}
                round
              >
                {withCover ? 'Cover page' : 'Cover page (this board has none)'}
              </Checkbox>
            )}
            <Checkbox
              id="pdf-filters"
              checked={choices.filtersInWords}
              onChange={(checked) => set('filtersInWords', checked)}
              round
            >
              List the active filters on every page
            </Checkbox>
          </div>
          {still && (
            <p role="status" className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-900">
              {STILL_WORKING}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={close}>
              Cancel
            </Button>
            <Button onClick={() => void submit()} loading={working}>
              {!working && <FileDown className="h-4 w-4" aria-hidden />}
              {working ? 'Preparing PDF...' : 'Download PDF'}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/**
 * The dashboard view's printer button (3.12): the caller draws the button, this keeps the dialog's open
 * state and remembers the choices for the signed-in person. Only inside the app (it reads the session).
 */
export function DownloadPdfTrigger({
  children,
  ...dialog
}: Omit<IDownloadPdfDialogProps, 'onClose' | 'userId' | 'publicToken'> & {
  children: (open: () => void) => ReactNode;
}): ReactElement {
  const { me } = useSession();
  const [open, setOpen] = useState(false);
  return (
    <>
      {children(() => setOpen(true))}
      {open && <DownloadPdfDialog {...dialog} userId={me.user.id} onClose={() => setOpen(false)} />}
    </>
  );
}
