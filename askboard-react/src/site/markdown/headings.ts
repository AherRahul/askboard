/**
 * Heading ids and plain text for the site's Markdown (plan 12, 4.13).
 *
 * One rule makes every anchor: lower case, apostrophes dropped, every other run of characters that isn't a letter
 * or a digit becomes one hyphen, and no hyphen at either end ("Why can't I invite someone?" ->
 * "why-cant-i-invite-someone"). A second heading with the same text gets "-2", a third "-3".
 *
 * The renderer (markdown.tsx) gives headings their ids while it parses; the docs' "On this page" list and the
 * search index read the same headings straight from the Markdown text with `extractHeadings`, so all three agree.
 * A test renders every docs page and checks that they do.
 */

/** The anchor for a heading's text. */
export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/['\u2019]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

/** Hands out unique anchors within one document, in reading order. */
export function createSlugger(): (text: string) => string {
  const used = new Set<string>();
  return (text: string): string => {
    const base = slugify(text) || 'section';
    let id = base;
    for (let n = 2; used.has(id); n += 1) id = `${base}-${n}`;
    used.add(id);
    return id;
  };
}

export interface IHeading {
  /** 2 for a section (##), 3 for a sub-section (###), 4 for ####. */
  level: number;
  text: string;
  id: string;
}

/** A fence opening or closing line: three or more backticks or tildes, at most three spaces in. */
const FENCE = /^ {0,3}(`{3,}|~{3,})(.*)$/;

/**
 * Walks Markdown line by line and calls `onLine` with each line and whether it is inside a fenced block. Fences
 * close only with the same character, at least as many of them, and nothing after (CommonMark's rule), so a
 * four-backtick ```` block can hold ordinary ``` code inside it.
 */
export function forEachLine(
  markdown: string,
  onLine: (line: string, inFence: boolean, fenceInfo: string) => void
): void {
  let fence: { char: string; size: number; info: string } | null = null;
  for (const line of markdown.split(/\r?\n/)) {
    const match = FENCE.exec(line);
    if (fence) {
      if (match && match[1][0] === fence.char && match[1].length >= fence.size && match[2].trim() === '') {
        onLine(line, true, fence.info);
        fence = null;
      } else {
        onLine(line, true, fence.info);
      }
    } else if (match && !(match[1][0] === '`' && match[2].includes('`'))) {
      fence = { char: match[1][0], size: match[1].length, info: match[2].trim().split(/\s+/)[0] ?? '' };
      onLine(line, true, fence.info);
    } else {
      onLine(line, false, '');
    }
  }
}

/** Inline Markdown to the text a reader sees: links keep their words, code keeps its text, emphasis marks go. */
export function inlineText(markdown: string): string {
  return markdown
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/`([^`]*)`/g, '$1')
    .replace(/(\*\*|__)(.+?)\1/g, '$2')
    .replace(/(^|[^\w*])\*(?!\s)(.+?)\*(?!\w)/g, '$1$2')
    .replace(/(^|\W)_(?!\s)(.+?)_(?!\w)/g, '$1$2')
    .replace(/\\([\\`*_{}[\]()#+\-.!>])/g, '$1')
    .trim();
}

const ATX = /^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$/;

/**
 * The headings of a Markdown document (## to ####), outside fenced blocks, with the ids the renderer gives them.
 * A level-one heading in the body is counted (it takes an id) but rendered as a level two (see markdown.tsx).
 */
export function extractHeadings(markdown: string): IHeading[] {
  const slug = createSlugger();
  const found: IHeading[] = [];
  forEachLine(markdown, (line, inFence) => {
    if (inFence) return;
    const match = ATX.exec(line);
    if (!match) return;
    const level = Math.max(2, match[1].length);
    if (level > 4) return;
    const text = inlineText(match[2]);
    found.push({ level, text, id: slug(text) });
  });
  return found;
}
