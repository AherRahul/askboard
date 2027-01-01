/**
 * The public, view-only board (plan 05, 3.36; plan 06, 3.10 and 3.11): /s/:token for a public link,
 * /embed/dashboards/:token inside another site's iframe.
 *
 * No session: it makes only the public calls (the page, its tile data, filter options, the password and the
 * open count), so it works on every host and for people who aren't signed in. The link page shows the name,
 * the description, a "Shared board · view only" pill and a footer; the embed shows only the tabs and the
 * board, posts its height to the host page, and for per-viewer embeds sends the host's viewer token with
 * every call (renewed through postMessage).
 *
 * What the link fixes is shown, not just enforced: locked or fixed filters carry a lock and don't open
 * (the server ignores values sent for them anyway). Password, expiry and "no longer works" have their own
 * pages; so do an embed's missing, refused and expired viewer sign-ins.
 *
 * A public link with "Let visitors download a PDF" shows "Download PDF" in the header (3.10, 3.12): the PDF is
 * made through the link, with the tab and filters on screen. Embeds never offer it.
 *
 * Visitors move the what-if controls too (plan 05 4.12): what-if values aren't data rules, so no link locks them.
 *
 * When the workspace has exchange rates, the link page's header has a currency switcher (the reply's
 * `currencies`, starting in its `default_currency`). The pick lives in the address (`?currency=EUR`) and goes
 * with every data call and the PDF; an embed has no switcher but honours `?currency=` in its address.
 */
import { Eye, FileDown } from 'lucide-react';
import { ReactElement, useCallback, useEffect, useMemo, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Skeleton } from '../../shared/ui/spinner';
import { DownloadPdfDialog } from '../exports/download-pdf-dialog';
import { LinkState, PasswordGate } from '../sharing/public-states';
import { stateOf, visitorFilters } from '../sharing/sharing-logic';
import { pageKeyOf } from '../usage/usage-logic';
import {
  useInitialViewerToken,
  useOpenPing,
  useParentOrigin,
  useResizeMessages,
  useViewerToken
} from '../sharing/use-public-page';
import { hasSwitcher, pickedCurrency, publicChoices, shownCurrency, withPickedCurrency } from './board-currency';
import { CurrencySwitcher } from './currency-switcher';
import { DashboardBoard } from './dashboard-board';
import { useBrowserZone } from './dashboard-view-page';
import {
  DataIn,
  fetchPublicData,
  fetchPublicFilterOptions,
  FilterOptionsIn,
  usePublicDashboard
} from './dashboards-api';
import { coverOf, decodeState, encodeState, IPageState } from './dashboards-logic';
import { themeOf, themeStyle } from './themes';
import { COVER, CoverPage, TabBar } from './view-parts';
import { parametersOf } from './what-if-logic';

const TITLE = 'Shared board | Askboard';
const SESSION_RAN_OUT = 'Your session ran out. Reload the page to carry on.';

export default function PublicDashboardPage({ embed = false }: { embed?: boolean }): ReactElement {
  const { token = '' } = useParams();
  const [params, setParams] = useSearchParams();
  const tz = useBrowserZone();
  const initialViewer = useInitialViewerToken(embed);
  const page = usePublicDashboard(token, initialViewer);
  const data = page.data;
  const [content, setContent] = useState<HTMLDivElement | null>(null);
  const [pdfOpen, setPdfOpen] = useState(false);

  const sites = embed ? (data?.embed?.trusted_origins ?? null) : null;
  const parent = useParentOrigin(sites);
  const viewer = useViewerToken(token, initialViewer, sites, parent);
  useResizeMessages(embed ? content : null, parent);

  useEffect(() => {
    document.title = TITLE;
  }, []);

  const viewerRef = viewer.ref;
  const fetcher = useCallback(
    (body: DataIn, signal?: AbortSignal) => fetchPublicData(token, body, signal, viewerRef.current),
    [token, viewerRef]
  );
  const fetchOptions = useCallback(
    (key: string, body: FilterOptionsIn, signal?: AbortSignal) =>
      fetchPublicFilterOptions(token, key, body, signal, viewerRef.current),
    [token, viewerRef]
  );

  const settings = useMemo(() => data?.dashboard.settings ?? {}, [data]);
  const theme = themeOf(settings.theme);
  const cover = coverOf(settings);
  const tabs = data?.dashboard.tabs ?? [];
  const parameters = useMemo(() => parametersOf(settings), [settings]);
  const state = useMemo(() => decodeState(params.get('f')), [params]);
  // The currency switcher: the link's choices, and the visitor's pick from the address.
  const currencyChoices = useMemo(() => publicChoices(data?.currencies), [data?.currencies]);
  const amountsIn = pickedCurrency(params, currencyChoices);
  const shownIn = shownCurrency(amountsIn, null, data?.default_currency ?? data?.currency ?? null);
  const filters = useMemo(() => (data ? visitorFilters(data, embed, state.filters) : []), [data, embed, state.filters]);
  const rawTab = params.get('tab');
  // As in view mode: no `tab` is the cover page when there is one, else the first tab.
  const tab: string | null =
    rawTab === null || rawTab === COVER
      ? cover.enabled
        ? COVER
        : null
      : tabs.some((t) => t.key === rawTab)
        ? rawTab
        : null;
  // Usage (plan 13 4.13): the open, and each page shown for 3 seconds, without the visitor's identity.
  useOpenPing(
    token,
    Boolean(data && data.count_opens && !data.requires_password),
    data ? pageKeyOf(tab, COVER) : undefined
  );

  const setPage = (nextTab: string | null, next: IPageState): void => {
    setParams(
      (current) => {
        const out = new URLSearchParams(current);
        const encoded = encodeState(next);
        if (encoded) out.set('f', encoded);
        else out.delete('f');
        if (nextTab === COVER) out.delete('tab');
        else if (nextTab === null) {
          if (cover.enabled) out.set('tab', '');
          else out.delete('tab');
        } else out.set('tab', nextTab);
        return out;
      },
      { replace: true }
    );
  };

  if (page.isError) return <LinkState {...stateOf(page.error)} embed={embed} />;
  if (embed && viewer.expired) return <LinkState heading={SESSION_RAN_OUT} embed />;

  if (!data) {
    return (
      <div className={embed ? 'flex flex-col gap-4 p-4' : 'flex min-h-dvh flex-col gap-4 bg-gray-50 p-6'} aria-busy>
        {!embed && <Skeleton className="h-9 w-72" />}
        <div className="grid grid-cols-2 gap-4">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </div>
    );
  }

  if (data.requires_password) {
    return <PasswordGate token={token} embed={embed} onUnlocked={() => void page.refetch()} />;
  }

  const name = data.dashboard.name;
  const canDownload = !embed && data.kind === 'public' && data.share.allow_download;
  return (
    <div
      ref={setContent}
      className={embed ? 'flex flex-col bg-[var(--dash-canvas)]' : 'flex min-h-dvh flex-col bg-[var(--dash-canvas)]'}
      style={themeStyle(theme)}
    >
      {!embed && (
        <header className="border-b border-gray-200 bg-white px-4 py-4 sm:px-6">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <h1 className="min-w-0 truncate text-[1.5rem] font-bold text-gray-900 sm:text-[1.75rem]" title={name}>
              {name}
            </h1>
            <span className="inline-flex flex-none items-center gap-1.5 rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-700">
              <Eye className="h-3.5 w-3.5" aria-hidden />
              Shared board · view only
            </span>
            {(canDownload || hasSwitcher(currencyChoices)) && (
              <div className="ml-auto flex flex-none items-center gap-2">
                {hasSwitcher(currencyChoices) && (
                  <CurrencySwitcher
                    variant="header"
                    choices={currencyChoices}
                    value={shownIn}
                    onPick={(code) => setParams((current) => withPickedCurrency(current, code), { replace: true })}
                  />
                )}
                {canDownload && (
                  <Button variant="outline" size="sm" className="flex-none" onClick={() => setPdfOpen(true)}>
                    <FileDown className="h-4 w-4" aria-hidden />
                    Download PDF
                  </Button>
                )}
              </div>
            )}
          </div>
          {data.dashboard.description && (
            <p className="mt-1 max-w-3xl text-sm text-gray-600">{data.dashboard.description}</p>
          )}
        </header>
      )}

      {(tabs.length > 0 || cover.enabled) && (
        <div className="bg-white">
          <TabBar tabs={tabs} current={tab} cover={cover.enabled} onPick={(key) => setPage(key, state)} />
        </div>
      )}

      <main className="min-h-0 flex-1 pb-3">
        {tab === COVER ? (
          <CoverPage
            name={name}
            cover={cover}
            description={data.dashboard.description}
            tabs={tabs}
            onPick={(key) => setPage(key, state)}
          />
        ) : (
          <DashboardBoard
            tiles={data.tiles}
            tab={tab}
            filters={filters}
            theme={theme}
            state={state}
            onState={(next) => setPage(tab, next)}
            fetcher={fetcher}
            fetchOptions={fetchOptions}
            documentKey={`public:${token}:${data.dashboard.version}`}
            tz={tz}
            locale={data.locale}
            currency={data.currency}
            rights={{ refresh: false, openChart: false }}
            parameters={parameters}
            amountsIn={amountsIn}
          />
        )}
      </main>

      {!embed && (
        <footer className="border-t border-gray-200 bg-white px-4 py-3 text-center text-xs text-gray-500">
          Shared with <span className="font-semibold text-gray-700">Askboard</span>
        </footer>
      )}

      {pdfOpen && (
        <DownloadPdfDialog
          name={name}
          hasCover={false}
          tab={tab === COVER ? null : tab}
          filters={filters}
          state={state}
          tz={tz}
          currency={amountsIn}
          publicToken={token}
          onClose={() => setPdfOpen(false)}
        />
      )}
    </div>
  );
}
