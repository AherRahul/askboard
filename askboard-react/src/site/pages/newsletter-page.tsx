/**
 * The newsletter email links (plan 12, 6.6): `/newsletter/confirm#token=...` and
 * `/newsletter/unsubscribe#token=...`. The token rides in the fragment, so it never reaches a server log; the
 * page reads it, posts it once, and says "You're subscribed." or "You've been unsubscribed.". A missing,
 * used or unknown token says the link is no longer valid. Neither page is indexed.
 *
 * One band on the dot grid with one pinned tile in the middle: the "Product updates" kicker, the H1 (what is
 * happening, then what happened), the line under it, and the way back to the home page.
 */
import { ReactElement, useEffect, useRef, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { BoardTile } from '../components/brand';
import { ButtonLink, Container, PageTitle } from '../components/primitives';
import { confirmNewsletter, newsletterError, unsubscribeNewsletter } from '../site-api';
import { usePageMeta } from '../use-page-meta';

type Action = 'confirm' | 'unsubscribe';

const WORDS: Record<Action, { title: string; working: string; done: string; doneLine: string }> = {
  confirm: {
    title: 'Confirm your subscription',
    working: 'Confirming your subscription...',
    done: "You're subscribed.",
    doneLine: 'We will email you when something new ships. Every email has a link to unsubscribe.'
  },
  unsubscribe: {
    title: 'Unsubscribe',
    working: 'Unsubscribing...',
    done: "You've been unsubscribed.",
    doneLine: "You won't get product update emails from us any more."
  }
};

/** The token from "#token=..." (the fragment), or null. */
function tokenFromHash(): string | null {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  return params.get('token');
}

export default function NewsletterPage({ action }: { action: Action }): ReactElement {
  const words = WORDS[action];
  usePageMeta({
    title: words.title,
    description: 'Manage your product update emails.',
    path: `/newsletter/${action}`,
    noindex: true
  });
  const [state, setState] = useState<{ status: 'working' | 'done' | 'failed'; message?: string }>({
    status: 'working'
  });
  const sent = useRef(false);

  useEffect(() => {
    // once per visit, even when React runs effects twice in development
    if (sent.current) return;
    sent.current = true;
    const token = tokenFromHash();
    if (!token) {
      setState({ status: 'failed', message: 'This link is incomplete. Open it again from the email.' });
      return;
    }
    const request = action === 'confirm' ? confirmNewsletter(token) : unsubscribeNewsletter(token);
    request
      .then(() => setState({ status: 'done' }))
      .catch((error: unknown) => setState({ status: 'failed', message: newsletterError(error) }));
  }, [action]);

  return (
    <section aria-label={words.title} className="dot-grid bg-paper py-20 sm:py-28">
      <Container className="max-w-[680px]">
        <BoardTile caption="Product updates" className="px-6! py-10! text-center sm:px-12! sm:py-14!">
          {state.status === 'working' ? (
            <>
              <PageTitle size="sm">{words.title}</PageTitle>
              <p className="mt-6 inline-flex items-center gap-2 text-[1.0625rem] text-gray-600" role="status">
                <Spinner className="h-4 w-4" />
                {words.working}
              </p>
            </>
          ) : state.status === 'done' ? (
            <>
              <PageTitle size="sm">{words.done}</PageTitle>
              <p className="mt-5 text-[1.0625rem] leading-relaxed text-gray-600">{words.doneLine}</p>
            </>
          ) : (
            <>
              <PageTitle size="sm">{words.title}</PageTitle>
              <p className="mt-5 text-[1.0625rem] leading-relaxed text-gray-600" role="alert">
                {state.message}
              </p>
            </>
          )}
          <div className="mt-8 flex justify-center">
            <ButtonLink href="/" variant="ink">
              Go to the home page
            </ButtonLink>
          </div>
        </BoardTile>
      </Container>
    </section>
  );
}
