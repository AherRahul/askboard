/**
 * A tiny front-matter reader for the site's Markdown (blog posts here, docs pages in the build script), so the
 * site needs no YAML library. It reads the block between the first two `---` lines, one `key: value` per line:
 * a value in double quotes or brackets is read as JSON ("text", ["a", "b"]), true, false and numbers as
 * themselves, anything else as plain text. Indented lines (nested values such as a docs page's `video`) are
 * skipped; nothing on the site needs them.
 */

export type FrontMatterValue = string | number | boolean | string[] | null;

export interface IFrontMatter {
  data: Record<string, FrontMatterValue>;
  /** The Markdown after the closing `---`. */
  body: string;
}

const FENCE = /^---\s*$/;

function readValue(raw: string): FrontMatterValue {
  const text = raw.trim();
  if (text === '') return null;
  if (text === 'true' || text === 'false') return text === 'true';
  if (/^-?\d+(\.\d+)?$/.test(text)) return Number(text);
  if (text.startsWith('"') || text.startsWith('[')) {
    try {
      return JSON.parse(text) as FrontMatterValue;
    } catch {
      return text;
    }
  }
  if (text.startsWith("'") && text.endsWith("'")) return text.slice(1, -1);
  return text;
}

export function parseFrontMatter(source: string): IFrontMatter {
  const lines = source.replace(/^\uFEFF/, '').split(/\r?\n/);
  if (!FENCE.test(lines[0] ?? '')) return { data: {}, body: source };
  const end = lines.findIndex((line, index) => index > 0 && FENCE.test(line));
  if (end < 0) return { data: {}, body: source };
  const data: Record<string, FrontMatterValue> = {};
  for (const line of lines.slice(1, end)) {
    if (/^\s/.test(line) || line.trim() === '' || line.trimStart().startsWith('#')) continue;
    const match = /^([A-Za-z][\w-]*)\s*:(.*)$/.exec(line);
    if (match) data[match[1]] = readValue(match[2]);
  }
  return {
    data,
    body: lines
      .slice(end + 1)
      .join('\n')
      .replace(/^\n+/, '')
  };
}

/** The number of words in Markdown text (code fences and link addresses left out). */
export function wordCount(markdown: string): number {
  const text = markdown
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/\]\([^)]*\)/g, ']')
    .replace(/[#>*_`|[\]-]/g, ' ');
  return text.split(/\s+/).filter((word) => /[A-Za-z0-9]/.test(word)).length;
}

/** Minutes to read at 220 words a minute, rounded up (plan 12, 3.23). */
export function readMinutes(markdown: string): number {
  return Math.max(1, Math.ceil(wordCount(markdown) / 220));
}
