/**
 * The exports' calls (plan 06 section 6.5): start a PDF (in the app or from a public page), poll its job,
 * fetch the finished file, download a chart's CSV, and the print page's two calls.
 *
 * Jobs: `followJob` polls until the file is ready. The person who asked gets it straight away while they
 * wait; past 20 seconds the wait carries on in the background (closing the dialog doesn't stop it) and the
 * file arrives as a toast with a "Download" button, standing in for Notifications until those exist.
 */
import { api, ApiError, refreshSession, Schemas, unwrap } from '../../shared/api/client';
import { toast } from '../../shared/ui/toast';
import { fileNameFrom, IExportState, IPdfChoices, ROWS_CUT } from './exports-logic';

export type ExportJob = Schemas['ExportJobOut'];
export type ExportStarted = Schemas['ExportStarted'];
export type PrintDocument = Schemas['PrintDocumentOut'];
export type PrintData = Schemas['DashboardDataOut'];

export const PDF_FAILED = "The PDF couldn't be made. Try again.";
export const FILE_FAILED = "The file couldn't be made. Try again.";
export const PDF_READY = 'PDF downloaded';

// ── Starting a PDF ──────────────────────────────────────────────────────────────────────────────

function pdfBody(choices: IPdfChoices, state: IExportState, withCover: boolean) {
  return {
    paper: choices.paper,
    orientation: choices.orientation,
    colors: choices.colors,
    cover: withCover && choices.cover,
    filters_in_words: choices.filtersInWords,
    state
  };
}

export function startPdf(
  dashboardId: number,
  choices: IPdfChoices,
  state: IExportState,
  withCover: boolean
): Promise<ExportStarted> {
  return unwrap(
    api.POST('/api/v2/dashboards/{dashboard_id}/exports/pdf', {
      params: { path: { dashboard_id: dashboardId } },
      body: pdfBody(choices, state, withCover)
    })
  );
}

export function startPublicPdf(token: string, choices: IPdfChoices, state: IExportState): Promise<ExportStarted> {
  return unwrap(
    api.POST('/api/v2/public/dashboards/{token}/exports/pdf', {
      params: { path: { token } },
      body: pdfBody(choices, state, false)
    })
  );
}

// ── Jobs ────────────────────────────────────────────────────────────────────────────────────────

export interface IJobRef {
  jobId: number;
  /** a job started from a public page is polled through its link */
  publicToken?: string | null;
}

export function getJob({ jobId, publicToken }: IJobRef): Promise<ExportJob> {
  if (publicToken) {
    return unwrap(
      api.GET('/api/v2/public/dashboards/{token}/exports/{job_id}', {
        params: { path: { token: publicToken, job_id: jobId } }
      })
    );
  }
  return unwrap(api.GET('/api/v2/exports/{job_id}', { params: { path: { job_id: jobId } } }));
}

function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Give the browser a moment to start the download before the address goes.
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

async function errorOf(response: Response): Promise<ApiError> {
  const body = (await response.json().catch(() => null)) as {
    error?: { code?: string; message?: string; request_id?: string };
  } | null;
  return new ApiError(
    response.status,
    body?.error?.code ?? 'download_failed',
    body?.error?.message ?? FILE_FAILED,
    {},
    body?.error?.request_id ?? null
  );
}

/** Fetch a finished job's signed file and save it (one refresh of the session if the access cookie ran out). */
export async function downloadJobFile(job: ExportJob): Promise<void> {
  if (!job.download_url) throw new ApiError(404, 'not_found', FILE_FAILED);
  const open = () => fetch(job.download_url!, { credentials: 'same-origin' });
  let response = await open();
  if (response.status === 401 && job.download_url.startsWith('/api/v2/exports/')) {
    await refreshSession();
    response = await open();
  }
  if (!response.ok) throw await errorOf(response);
  saveBlob(await response.blob(), fileNameFrom(response.headers.get('content-disposition'), job.file_name ?? 'export'));
}

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

/** Polls 1 s apart for the first 20 s, then every 3 s, for up to 15 minutes (the server fails stuck jobs). */
export const QUICK_MS = 20_000;
const LIMIT_MS = 15 * 60_000;

export async function waitForJob(ref: IJobRef): Promise<ExportJob> {
  const began = Date.now();
  for (;;) {
    const job = await getJob(ref);
    if (job.status === 'done' || job.status === 'failed') return job;
    if (Date.now() - began > LIMIT_MS) return { ...job, status: 'failed', error: null };
    await sleep(Date.now() - began < QUICK_MS ? 1000 : 3000);
  }
}

export interface IFollowed {
  /** settles with the finished (or failed) job */
  done: Promise<ExportJob>;
  /** the caller stopped waiting (the dialog closed): the file will come as a toast */
  detach: () => void;
}

/**
 * Follow a job: while someone waits (`attached`), the caller downloads the result itself; once detached,
 * a finished file comes as a toast with a "Download" button, and a failure as an error toast.
 */
export function followJob(ref: IJobRef, failed: string): IFollowed {
  let attached = true;
  const done = waitForJob(ref);
  done
    .then((job) => {
      if (attached) return;
      if (job.status === 'done') {
        toast.action(`${job.file_name ?? 'Your file'} is ready`, {
          label: 'Download',
          onClick: () =>
            void downloadJobFile(job)
              .then(() => job.truncated && toast.success(ROWS_CUT))
              .catch((error: unknown) => toast.error(error))
        });
      } else toast.error(job.error || failed);
    })
    .catch((error: unknown) => {
      if (!attached) toast.error(error);
    });
  return {
    done,
    detach: () => {
      attached = false;
    }
  };
}

// ── CSV (3.13) ──────────────────────────────────────────────────────────────────────────────────

export interface ICsvRequest {
  chartId: number;
  kind: 'data' | 'rows';
  /** a tile on a dashboard: its page state applies; left out in the chart editor */
  dashboardId?: number | null;
  itemKey?: string | null;
  state?: IExportState | null;
}

/**
 * Download "Chart data" or "Dataset rows". A small file comes straight back; a large one becomes a job that
 * downloads when ready (or arrives as a toast after 20 s). Stopped at the cap, the toast says so.
 */
export async function downloadCsv(request: ICsvRequest): Promise<void> {
  const { chartId, kind, dashboardId = null, itemKey = null, state = null } = request;
  const result = await api.POST('/api/v2/charts/{chart_id}/exports/csv', {
    params: { path: { chart_id: chartId } },
    body: {
      kind,
      dashboard_id: dashboardId,
      item_key: itemKey,
      filters: state?.filters ?? {},
      cross_filters: state?.cross_filters ?? [],
      parameters: state?.parameters ?? {},
      tz: state?.tz ?? null,
      // the board's currency switcher pick: Chart data comes in the currency on screen (Dataset rows stay as stored)
      currency: state?.currency ?? null
    },
    parseAs: 'blob'
  });
  const { response } = result;
  if (!response.ok || !result.data) {
    const error = (result.error ?? null) as {
      error?: { code?: string; message?: string; request_id?: string };
    } | null;
    throw new ApiError(
      response.status,
      error?.error?.code ?? 'download_failed',
      error?.error?.message ?? FILE_FAILED,
      {},
      error?.error?.request_id ?? null
    );
  }
  const blob = result.data as Blob;
  if (response.status !== 202) {
    saveBlob(blob, fileNameFrom(response.headers.get('content-disposition'), 'export.csv'));
    if (response.headers.get('x-export-truncated') === 'true') toast.success(ROWS_CUT);
    return;
  }

  // A big "Dataset rows" file: made in the background.
  const started = (JSON.parse(await blob.text()) as { data: ExportStarted }).data;
  const followed = followJob({ jobId: started.job_id }, FILE_FAILED);
  let handedOff = false;
  const quick = window.setTimeout(() => {
    handedOff = true;
    followed.detach();
  }, QUICK_MS);
  const job = await followed.done;
  window.clearTimeout(quick);
  if (handedOff) return; // the follower shows the "Download" toast, or the error
  if (job.status !== 'done') throw new ApiError(500, 'export_failed', job.error || FILE_FAILED);
  await downloadJobFile(job);
  if (job.truncated) toast.success(ROWS_CUT);
}

// ── The print page (4.7) ────────────────────────────────────────────────────────────────────────

export function fetchPrintDocument(dashboardId: number, jobId: number, token: string): Promise<PrintDocument> {
  return unwrap(
    api.GET('/api/v2/print/dashboards/{dashboard_id}', {
      params: { path: { dashboard_id: dashboardId }, query: { job: jobId }, header: { 'X-Render-Token': token } }
    })
  );
}

export function fetchPrintData(dashboardId: number, jobId: number, token: string, keys: string[]): Promise<PrintData> {
  return unwrap(
    api.POST('/api/v2/print/dashboards/{dashboard_id}/data', {
      params: { path: { dashboard_id: dashboardId }, query: { job: jobId }, header: { 'X-Render-Token': token } },
      body: { tile_keys: keys }
    })
  );
}
