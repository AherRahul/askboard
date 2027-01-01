/**
 * Contact `/contact` (plan 12, 3.27), a split page:
 *
 * 1. On the dot grid, left: the H1 and the four routes (Sales, Support, Feedback, Security), each with its
 *    address as a mail link, and the privacy address under them. Right: a short composer pinned as a tile: pick
 *    who it is for, add your name and message, and "Open in your email app" opens a new email to that team with
 *    the subject and message filled in. Nothing is sent from the page itself (there is no contact endpoint, and
 *    a plain address works in any mail app); the note under the button says so.
 * 2. Quicker answers (white): the troubleshooting guide, the status page, the live boards and pricing.
 *
 * The addresses come from shared/brand.ts and the site settings (VITE_ keys with local defaults). Feedback goes
 * to the support address.
 */
import clsx from 'clsx';
import { ArrowUpRight, Mail } from 'lucide-react';
import { ReactElement, SyntheticEvent, useId, useRef, useState } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { Band, BoardTile } from '../components/brand';
import { SiteIcon } from '../components/icons';
import { Container, Eyebrow, PageTitle, SectionHeading, SiteLink } from '../components/primitives';
import { PAGES } from '../content/pages';
import { EMAILS } from '../content/site-config';
import { IconName } from '../content/types';
import { usePageMeta } from '../use-page-meta';

interface IRoute {
  key: string;
  icon: IconName;
  title: string;
  text: string;
  email: string;
  /** The subject line the composer starts with. */
  subject: string;
}

const ROUTES: IRoute[] = [
  {
    key: 'sales',
    icon: 'building',
    title: 'Sales',
    text: 'Prices, plans and help choosing the right one for your team.',
    email: EMAILS.sales,
    subject: `${PRODUCT_NAME} for our team`
  },
  {
    key: 'support',
    icon: 'message',
    title: 'Support',
    text: 'Something not working, or a question about your account.',
    email: EMAILS.support,
    subject: `Help with ${PRODUCT_NAME}`
  },
  {
    key: 'feedback',
    icon: 'lightbulb',
    title: 'Feedback',
    text: 'An idea, a rough edge, or something you wish it did.',
    email: EMAILS.support,
    subject: `Feedback on ${PRODUCT_NAME}`
  },
  {
    key: 'security',
    icon: 'shield',
    title: 'Security',
    text: 'Report a vulnerability privately.',
    email: EMAILS.security,
    subject: 'Security report'
  }
];

const QUICKER: { icon: IconName; title: string; text: string; href: string }[] = [
  {
    icon: 'book',
    title: 'Troubleshooting',
    text: 'The most common problems and their fixes.',
    href: '/docs/troubleshooting'
  },
  { icon: 'activity', title: 'System status', text: 'Whether the app and API are answering now.', href: '/status' },
  { icon: 'layout-dashboard', title: 'Live boards', text: 'Click around real boards, no sign-up.', href: '/examples' },
  { icon: 'scale', title: 'Pricing', text: 'The Team and Enterprise plans, priced in rupees.', href: '/pricing' }
];

/** The composer: who it is for, a name and a message; it opens the visitor's own mail app. */
function Composer(): ReactElement {
  const [routeKey, setRouteKey] = useState(ROUTES[0].key);
  const [name, setName] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState<string | null>(null);
  const messageField = useRef<HTMLTextAreaElement>(null);
  const ids = useId();
  const route = ROUTES.find((item) => item.key === routeKey) ?? ROUTES[0];

  const open = (event: SyntheticEvent): void => {
    event.preventDefault();
    if (!message.trim()) {
      setError('Write a short message first.');
      messageField.current?.focus();
      return;
    }
    setError(null);
    const body = name.trim() ? `${message.trim()}\n\n${name.trim()}` : message.trim();
    const query = `subject=${encodeURIComponent(route.subject)}&body=${encodeURIComponent(body)}`;
    window.location.href = `mailto:${route.email}?${query}`;
  };

  const field =
    'mt-2 w-full rounded-xl border border-ink/15 bg-white px-4 py-3 text-[0.95rem] text-ink placeholder:text-gray-400 focus:border-ink focus:ring-2 focus:ring-saffron/40 focus:outline-none';

  return (
    <BoardTile caption="Write to us" className="p-6! shadow-md! sm:p-8!">
      <form onSubmit={open} noValidate>
        <fieldset>
          <legend className="text-sm font-semibold text-ink">Who is it for?</legend>
          <div className="mt-3 flex flex-wrap gap-2">
            {ROUTES.map((item) => (
              <label
                key={item.key}
                className={clsx(
                  'inline-flex min-h-10 cursor-pointer items-center rounded-full border px-4 text-sm font-semibold transition-colors',
                  'has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ink has-[:focus-visible]:ring-offset-2',
                  item.key === routeKey ? 'border-ink bg-ink text-white' : 'border-ink/15 text-ink hover:border-ink/40'
                )}
              >
                <input
                  type="radio"
                  name={`${ids}-route`}
                  value={item.key}
                  checked={item.key === routeKey}
                  onChange={() => setRouteKey(item.key)}
                  className="sr-only"
                />
                {item.title}
              </label>
            ))}
          </div>
        </fieldset>
        <label htmlFor={`${ids}-name`} className="mt-6 block text-sm font-semibold text-ink">
          Your name <span className="font-normal text-gray-500">(optional)</span>
        </label>
        <input
          id={`${ids}-name`}
          type="text"
          autoComplete="name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          className={field}
        />
        <label htmlFor={`${ids}-message`} className="mt-5 block text-sm font-semibold text-ink">
          Your message
        </label>
        <textarea
          ref={messageField}
          id={`${ids}-message`}
          rows={5}
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${ids}-error` : undefined}
          placeholder="What can we help with?"
          className={clsx(field, 'resize-y aria-[invalid=true]:border-red-600')}
        />
        {error ? (
          <p id={`${ids}-error`} role="alert" className="mt-2 text-sm text-red-700">
            {error}
          </p>
        ) : null}
        <button
          type="submit"
          className="mt-6 inline-flex w-full items-center justify-center gap-2 rounded-full bg-ink px-6 py-3.5 text-[0.95rem] font-semibold text-white transition-colors hover:bg-ink-soft focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:outline-none"
        >
          <Mail className="h-4 w-4" aria-hidden="true" />
          Open in your email app
        </button>
        <p className="mt-3 text-center text-xs leading-relaxed text-gray-500">
          Nothing is sent from this page. Your email app opens a new message to {route.email}, ready to send.
        </p>
      </form>
    </BoardTile>
  );
}

export default function ContactPage(): ReactElement {
  usePageMeta(PAGES.contact);
  return (
    <>
      {/* 1. the routes and the composer */}
      <section aria-label="Contact us" className="dot-grid bg-paper pt-14 pb-20 sm:pt-20 sm:pb-28">
        <Container className="grid gap-14 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-16">
          <div className="min-w-0">
            <Eyebrow>Contact</Eyebrow>
            <PageTitle className="mt-5" accent="A person reads it.">
              Write to us.
            </PageTitle>
            <p className="mt-6 max-w-[560px] text-[1.125rem] leading-relaxed text-gray-600">
              Pick the team that fits and email them directly, or use the form to start the email for you.
            </p>
            <ul className="mt-10 border-t-2 border-ink">
              {ROUTES.map((route) => (
                <li key={route.key} className="flex gap-4 border-b border-ink/10 py-5">
                  <span className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-ink text-white">
                    <SiteIcon name={route.icon} className="h-[1.1rem] w-[1.1rem]" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <h2 className="font-brand text-lg font-bold text-ink">{route.title}</h2>
                    <p className="mt-0.5 text-[0.9375rem] text-gray-600">{route.text}</p>
                    <a
                      href={`mailto:${route.email}`}
                      className="mt-1.5 inline-block font-semibold break-all text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink"
                    >
                      {route.email}
                    </a>
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-6 text-sm text-gray-600">
              For questions about your personal data, write to{' '}
              <a
                href={`mailto:${EMAILS.privacy}`}
                className="font-semibold break-all text-ink underline decoration-saffron decoration-2 underline-offset-2 hover:decoration-ink"
              >
                {EMAILS.privacy}
              </a>
              .
            </p>
          </div>
          <div className="min-w-0 lg:pt-6">
            <Composer />
          </div>
        </Container>
      </section>

      {/* 2. quicker answers */}
      <Band tone="white" labelledBy="quicker">
        <SectionHeading
          id="quicker"
          eyebrow="Before you write"
          title="Quicker answers"
          lead="The answer might already be a click away."
        />
        <ul className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {QUICKER.map((item) => (
            <li key={item.href} className="min-w-0">
              <SiteLink
                href={item.href}
                className="group flex h-full flex-col rounded-xl border border-ink/10 bg-white p-6 transition-shadow hover:shadow-md focus-visible:ring-2 focus-visible:ring-ink focus-visible:outline-none"
              >
                <span className="flex items-start justify-between gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-ink text-white">
                    <SiteIcon name={item.icon} className="h-[1.1rem] w-[1.1rem]" />
                  </span>
                  <ArrowUpRight
                    className="h-4 w-4 text-gray-400 transition-colors group-hover:text-ink"
                    aria-hidden="true"
                  />
                </span>
                <span className="mt-5 font-brand text-lg font-bold text-ink">{item.title}</span>
                <span className="mt-1 text-[0.9375rem] text-gray-600">{item.text}</span>
              </SiteLink>
            </li>
          ))}
        </ul>
      </Band>
    </>
  );
}
