/**
 * The website's identity guard (plan 12, 4.12 and section 8 "Website"): `npm run lint:site`.
 *
 * It reads every text file of the site (src/site/**, the docs included, and public/site/**) and the generated
 * files of 3.34, and fails when one of them:
 *
 * - names the one outside domain the site must never mention;
 * - names the banned product name below anywhere (NAME_ALLOWED is empty, so no file is allowed to);
 * - holds an em dash (U+2014) or an en dash (U+2013): the site writes a hyphen;
 * - holds a word on the private list of names that must never appear. The list is kept as SHA-256 hashes of
 *   the lowercase word, so this file doesn't spell the names out either.
 *
 * A second, separate check: the file uses a feature name Askboard retired on 2026-12-26 (RETIRED_NAMES), when
 * the app's sidebar got its own feature names. The site writes the new names.
 *
 * The domain is matched by hash too. The functions are exported (types in site-guard.d.mts) so the site tests
 * can run the same checks on text they generate.
 */
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

/** Folders scanned in full, and the generated files (paths from the app's root). */
export const SCANNED_DIRS = ['src/site', 'public/site'];
export const GENERATED_FILES = [
  'public/llms.txt',
  'public/llms-full.txt',
  'public/sitemap.xml',
  'public/robots.txt',
  'public/blog/rss.xml',
  'public/.well-known/security.txt'
];

/** Files whose text may name that product: none. Kept as a list so an exception, if ever needed, is one line. */
export const NAME_ALLOWED = [];

/** Text files worth reading; pictures and videos are skipped. */
const TEXT_EXTENSIONS = new Set([
  '.ts',
  '.tsx',
  '.js',
  '.mjs',
  '.md',
  '.css',
  '.json',
  '.txt',
  '.xml',
  '.html',
  '.svg',
  '.vtt'
]);

/** sha256 of each lowercase word that must never appear. */
const BLOCKED_WORDS = new Set([
  '8ca34d599a70135b52c00d507fdde8e2ae0b72c0b5b5e3123a17f59d89c23831',
  '4bc7baf16b7c6e32d54ec145872dffd4bf8ed909ab7e14ec93899aa458533fee',
  'dcd808ec89ea2386e3375b248964bc1bf888542a934701828a48218dc1dbd96e',
  'f45cc074bc2d577d4f0e741cd2ed39c9dab0a8d3ca20475a95bcc977dbb0dfb5'
]);

/** sha256 of the studied product's name written as one word, and of its domain. */
const JOINED_NAME = 'b00226e1b821a6f89faa4df3d07a3949988c0d5bed3a311a428572ba42861a36';
const DOMAIN = '1dbf38ed4ea18ee41d168c89eb98ff9a33293a31aca3c21b9a5b446bd8d59ecb';

/**
 * Feature names retired on 2026-12-26, matched with exactly this capitalization (so "data context" in an
 * ordinary sentence passes). The new names: Ask AI, SQL editor, Python editor, Data glossary, Query library,
 * Run history, Alerts & digests, Access rules, Encryption keys, AI log, Audit trail and Team & roles.
 */
export const RETIRED_NAMES = [
  'Insight AI',
  'SQL Lab',
  'Python Lab',
  'Data Context',
  'Saved Queries',
  'Query History',
  'Alerts & Reports',
  'RLS & CLS',
  'Key Management',
  'AI Activity',
  'Audit Logs',
  'Users & Roles'
];

/** A retired name right after one of these is another product's own feature (a comparison page), so it passes. */
export const RETIRED_ALLOWED_AFTER = ["Superset's "];

const RETIRED_RE = new RegExp(
  `(?<![A-Za-z])(?:${RETIRED_NAMES.map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?![A-Za-z])`,
  'g'
);

/** The banned product name, with or without the space, any case. */
const NAME_RE = /data\s*viz\s*ai\b/gi;
const DASH_RE = /[\u2013\u2014]/g;
const WORD_RE = /[A-Za-z]+/g;
/** Host-like tokens ("docs.example.com"); each one and its parent domains are checked against the hash. */
const HOST_RE = /[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+/g;

const hashes = new Map();
function sha256(text) {
  let hash = hashes.get(text);
  if (!hash) {
    hash = createHash('sha256').update(text).digest('hex');
    hashes.set(text, hash);
  }
  return hash;
}

/** The words of an identifier too: "someNameKit" is read as "some", "name", "kit" as well as the whole. */
function wordsOf(token) {
  const parts = token.split(/(?<=[a-z])(?=[A-Z])/);
  return parts.length > 1 ? [token, ...parts] : [token];
}

/**
 * The problems in one file's text. `file` is its path from the app's root (forward slashes); it decides
 * whether the product's name is allowed. Each problem: { file, line, rule, text }.
 */
export function scanText(text, file) {
  const problems = [];
  const nameAllowed = NAME_ALLOWED.includes(file);
  const lines = text.split(/\r?\n/);
  lines.forEach((line, index) => {
    const report = (rule, found) => problems.push({ file, line: index + 1, rule, text: found });
    for (const match of line.matchAll(DASH_RE)) {
      report('dash', match[0] === '\u2014' ? 'em dash (U+2014)' : 'en dash (U+2013)');
    }
    if (!nameAllowed) {
      for (const match of line.matchAll(NAME_RE)) report('studied-name', match[0]);
    }
    for (const match of line.matchAll(WORD_RE)) {
      for (const word of wordsOf(match[0])) {
        const hash = sha256(word.toLowerCase());
        if (BLOCKED_WORDS.has(hash)) report('blocked-name', 'a name on the private list');
        else if (hash === JOINED_NAME && !nameAllowed) report('studied-name', word);
      }
    }
    for (const match of line.matchAll(RETIRED_RE)) {
      const before = line.slice(0, match.index);
      if (RETIRED_ALLOWED_AFTER.some((prefix) => before.endsWith(prefix))) continue;
      report('retired-name', `"${match[0]}" is a retired feature name: write the new one`);
    }
    for (const match of line.matchAll(HOST_RE)) {
      const labels = match[0].toLowerCase().split('.');
      for (let at = 0; at < labels.length - 1; at += 1) {
        if (sha256(labels.slice(at).join('.')) === DOMAIN) report('studied-domain', "the studied product's domain");
      }
    }
  });
  return problems;
}

function listFiles(dir) {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return listFiles(full);
    return TEXT_EXTENSIONS.has(path.extname(entry.name).toLowerCase()) ? [full] : [];
  });
}

/** Every file the guard reads, as paths from the app's root. Missing generated files are skipped. */
export function guardedFiles(root = ROOT) {
  const files = SCANNED_DIRS.flatMap((dir) => listFiles(path.join(root, dir)));
  for (const file of GENERATED_FILES) {
    const full = path.join(root, file);
    if (fs.existsSync(full)) files.push(full);
  }
  return files.map((full) => path.relative(root, full).split(path.sep).join('/'));
}

/** Runs the guard over the site; returns the problems (empty when it passes) and how many files were read. */
export function runGuard(root = ROOT) {
  const files = guardedFiles(root);
  const problems = files.flatMap((file) => scanText(fs.readFileSync(path.join(root, file), 'utf8'), file));
  return { files: files.length, problems };
}

// Run from the command line: print the problems and fail the build on any.
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { files, problems } = runGuard();
  for (const problem of problems) {
    console.error(`${problem.file}:${problem.line}  ${problem.rule}  ${problem.text}`);
  }
  if (problems.length > 0) {
    console.error(`lint:site found ${problems.length} problem(s) in ${files} files.`);
    process.exit(1);
  }
  console.log(`lint:site passed: ${files} files checked.`);
}
