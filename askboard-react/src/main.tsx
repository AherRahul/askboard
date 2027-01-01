/**
 * The web app's entry: the query cache, the router for this host, and the toast stack.
 *
 * The router is built before the first render: on the website at once, on a sign-in host once the app's routes
 * (their own chunk) have loaded.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { RouterProvider } from 'react-router-dom';
import './fonts';
import './index.css';
import { createAppRouter } from './router';
import { ApiError } from './shared/api/client';
import { TooltipProvider } from './shared/ui/overlays';
import { Toaster } from './shared/ui/toast';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // A 4xx won't change on a second try; a network blip or a 5xx might, once.
      retry: (failures, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && failures < 1,
      refetchOnWindowFocus: false,
      staleTime: 30_000
    }
  }
});

void createAppRouter().then((router) => {
  createRoot(document.getElementById('root') as HTMLElement).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        {/* Every route gets the tooltip provider, not just the signed-in app: the print page, public links,
            embeds and the TV page draw tiles too, and a tile's description icon is a tooltip. Without it they
            crashed on any board whose tiles had a description (and the PDF timed out waiting for them). */}
        <TooltipProvider delayDuration={150}>
          <RouterProvider router={router} />
        </TooltipProvider>
        <Toaster />
      </QueryClientProvider>
    </StrictMode>
  );
});
