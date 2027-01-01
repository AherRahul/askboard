/**
 * Small Team chat pieces used across its screens (plan 13, 3.1 to 3.9): the initials avatar, the stacked avatars of a
 * group, and a message's text drawn from the Markdown subset with mention chips (4.3, 4.4).
 */
import clsx from 'clsx';
import { Fragment, ReactElement } from 'react';
import { parseBody, type InlinePart } from './chat-logic';
import type { IChatPerson } from './chat-types';

const SIZES = {
  xs: 'h-5 w-5 text-[0.5625rem]',
  sm: 'h-6 w-6 text-[0.625rem]',
  md: 'h-8 w-8 text-xs',
  lg: 'h-9 w-9 text-xs',
  xl: 'h-12 w-12 text-sm'
};

/** The initials circle (3.1 "avatar (initials circle)"). */
export function Avatar({
  initials,
  size = 'md',
  className
}: {
  initials: string;
  size?: keyof typeof SIZES;
  className?: string;
}): ReactElement {
  return (
    <span
      aria-hidden
      className={clsx(
        'grid flex-none place-items-center rounded-full bg-highlight/60 font-bold text-blue-800',
        SIZES[size],
        className
      )}
    >
      {initials || '?'}
    </span>
  );
}

// A group's pair of circles, side by side with a small overlap: both sets of initials stay readable. The box is as
// tall as a single avatar of that size and wide enough for both circles.
const PAIR = {
  sm: { box: 'h-6 w-[2.375rem]', circle: 'xs', top: 'top-0.5', front: 'left-[1.125rem]' },
  md: { box: 'h-8 w-11', circle: 'sm', top: 'top-1', front: 'left-5' }
} as const;

/**
 * A DM shows one avatar; a group the first two people's (3.1). The box is a block: as a plain inline span it had no
 * size (both circles are absolute), and the pair sat on top of the name beside it.
 */
export function PeopleAvatar({ people, size = 'sm' }: { people: IChatPerson[]; size?: 'sm' | 'md' }): ReactElement {
  if (people.length <= 1) return <Avatar initials={people[0]?.initials ?? '?'} size={size} />;
  const pair = PAIR[size];
  return (
    <span aria-hidden className={clsx('relative block flex-none', pair.box)}>
      <Avatar initials={people[0].initials} size={pair.circle} className={clsx('absolute left-0', pair.top)} />
      {/* The fill is see-through, so the front circle sits on a white disc that hides the one behind it. */}
      <span className={clsx('absolute rounded-full bg-white ring-2 ring-white', pair.top, pair.front)}>
        <Avatar initials={people[1].initials} size={pair.circle} />
      </span>
    </span>
  );
}

// ── Message text ────────────────────────────────────────────────────────────────────────────────

function Inline({
  part,
  meId,
  nameOf
}: {
  part: InlinePart;
  meId: number;
  nameOf: (id: number) => string;
}): ReactElement {
  switch (part.type) {
    case 'text':
      return <>{part.text}</>;
    case 'bold':
      return <strong className="font-semibold">{part.text}</strong>;
    case 'italic':
      return <em>{part.text}</em>;
    case 'code':
      return (
        <code className="rounded bg-gray-100 px-1 py-0.5 font-mono text-[0.8125rem] text-gray-800">{part.text}</code>
      );
    case 'link':
      return (
        <a
          href={part.href}
          target="_blank"
          rel="noopener noreferrer"
          className="break-all text-blue-600 underline hover:text-blue-700"
        >
          {part.text}
        </a>
      );
    case 'mention': {
      // Mentions are highlight chips; the reader's own is amber (3.2).
      const mine = part.id === meId;
      return (
        <span
          className={clsx(
            'rounded px-1 font-semibold',
            mine ? 'bg-amber-100 text-amber-700' : 'bg-highlight/50 text-blue-800'
          )}
        >
          @{nameOf(part.id)}
        </span>
      );
    }
    case 'all':
      return <span className="rounded bg-amber-100 px-1 font-semibold text-amber-700">@all</span>;
  }
}

/** A message's text: paragraphs with line breaks, code blocks, links, `code`, bold, italic and mention chips. */
export function MessageText({
  text,
  meId,
  nameOf,
  edited = false
}: {
  text: string;
  meId: number;
  nameOf: (id: number) => string;
  edited?: boolean;
}): ReactElement {
  const blocks = parseBody(text);
  return (
    <div className="min-w-0 text-sm leading-relaxed break-words text-gray-900">
      {blocks.map((block, index) =>
        block.type === 'code' ? (
          <pre
            key={index}
            className="my-1 overflow-x-auto rounded-md bg-gray-100 px-3 py-2 font-mono text-[0.8125rem] text-gray-800"
          >
            {block.text}
          </pre>
        ) : (
          <p key={index} className="whitespace-pre-wrap">
            {block.lines.map((line, lineIndex) => (
              <Fragment key={lineIndex}>
                {lineIndex > 0 && <br />}
                {line.map((part, partIndex) => (
                  <Inline key={partIndex} part={part} meId={meId} nameOf={nameOf} />
                ))}
              </Fragment>
            ))}
            {edited && index === blocks.length - 1 && <span className="ml-1 text-xs text-gray-400">(edited)</span>}
          </p>
        )
      )}
      {edited && blocks[blocks.length - 1]?.type !== 'lines' && <span className="text-xs text-gray-400">(edited)</span>}
    </div>
  );
}
