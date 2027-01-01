/**
 * Reading the site Markdown's custom fenced blocks into parts (the syntax is described in markdown.tsx).
 * Kept apart from the components so tests and the docs search can use them without React.
 */
import { forEachLine } from './headings';

export interface IParsedCard {
  title: string;
  href: string;
  description: string;
}

export interface IParsedVideo {
  title: string;
  length?: string;
  poster?: string;
  src?: string;
  shows?: string;
}

/** A ```steps block: a step per "## " line (outside code fences inside it), its text up to the next one. */
export function parseSteps(raw: string): { title: string; body: string }[] {
  const steps: { title: string; lines: string[] }[] = [];
  forEachLine(raw, (line, inFence) => {
    const title = !inFence ? /^##[ \t]+(.+?)[ \t]*$/.exec(line) : null;
    if (title) steps.push({ title: title[1], lines: [] });
    else if (steps.length > 0) steps[steps.length - 1].lines.push(line);
  });
  return steps.map((step) => ({ title: step.title, body: step.lines.join('\n').trim() }));
}

/** A ```cards block: "[Title](/path): description" per line (a leading "- " is allowed). */
export function parseCards(raw: string): IParsedCard[] {
  const cards: IParsedCard[] = [];
  for (const line of raw.split(/\r?\n/)) {
    const match = /^\s*(?:[-*]\s+)?\[([^\]]+)\]\(([^)\s]+)\)\s*:?\s*(.*)$/.exec(line);
    if (match) cards.push({ title: match[1].trim(), href: match[2], description: match[3].trim() });
  }
  return cards;
}

/** A ```video block: "key: value" lines (title, length, poster, src, shows). */
export function parseVideo(raw: string): IParsedVideo {
  const fields: Record<string, string> = {};
  for (const line of raw.split(/\r?\n/)) {
    const match = /^\s*(\w+)\s*:\s*(.*)$/.exec(line);
    if (match) fields[match[1].toLowerCase()] = match[2].trim();
  }
  return {
    title: fields.title ?? 'Video',
    length: fields.length,
    poster: fields.poster,
    src: fields.src,
    shows: fields.shows
  };
}
