/**
 * Writes the website's machine-readable files into public/ (plan 12, 3.34): llms.txt, llms-full.txt,
 * sitemap.xml, robots.txt, blog/rss.xml and .well-known/security.txt.
 *
 * Usage: `npm run site:files` (also run by `npm run build`, before `vite build`, so the build copies them).
 * Options: `--mode <mode>` picks which .env.<mode> files Vite reads (default "production", as the build does).
 *
 * The text comes from src/site/build/generate.ts, which reads the same content files as the pages (the blog and
 * docs Markdown with its front matter, the features, examples and compare pages, the FAQ). That module uses
 * Vite's import.meta.glob and import.meta.env, so this script loads it through a Vite server in middleware mode:
 * no port is opened, no file is watched, and the app's vite.config.ts (with its dev proxy) is not read.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const publicDir = path.join(root, 'public');

/** `--mode development` or `--mode=development`; the build's mode by default. */
function readMode(argv) {
  const at = argv.findIndex((arg) => arg === '--mode' || arg.startsWith('--mode='));
  if (at < 0) return 'production';
  return argv[at].includes('=') ? argv[at].split('=')[1] : (argv[at + 1] ?? 'production');
}

const server = await createServer({
  root,
  configFile: false,
  mode: readMode(process.argv.slice(2)),
  logLevel: 'error',
  appType: 'custom',
  // Only one module is loaded: nothing to pre-bundle, and no HMR socket or file watcher to start.
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null }
});

try {
  const generate = await server.ssrLoadModule('/src/site/build/generate.ts');
  const files = generate.siteFiles(new Date());
  for (const [name, text] of Object.entries(files)) {
    const target = path.join(publicDir, ...name.split('/'));
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, text, 'utf8');
  }
  console.log(`site:files wrote ${Object.keys(files).length} files to public/ for ${generate.GENERATED_FOR}`);
} finally {
  await server.close();
}
