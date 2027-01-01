/**
 * Front matter for the docs (plan 12, 4.13): the block between the first two "---" lines of a page, kept to simple
 * YAML (one "key: value" per line, strings in double quotes, numbers bare) so the site's build scripts (sitemap,
 * llms.txt) can read the same files with a few lines of code.
 */

export interface IFrontMatter {
  data: Record<string, string | number>;
  /** The Markdown after the front matter. */
  body: string;
}

const BLOCK = /^\uFEFF?---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/;

/** Splits a file into its front matter and body; a file without front matter has empty data. */
export function parseFrontMatter(raw: string): IFrontMatter {
  const match = BLOCK.exec(raw);
  if (!match) return { data: {}, body: raw };
  const data: Record<string, string | number> = {};
  for (const line of match[1].split(/\r?\n/)) {
    const pair = /^([A-Za-z][\w-]*)\s*:\s*(.*?)\s*$/.exec(line);
    if (!pair) continue;
    const [, key, value] = pair;
    if (/^".*"$/.test(value) || /^'.*'$/.test(value)) data[key] = value.slice(1, -1);
    else if (/^-?\d+(\.\d+)?$/.test(value)) data[key] = Number(value);
    else data[key] = value;
  }
  return { data, body: raw.slice(match[0].length) };
}
