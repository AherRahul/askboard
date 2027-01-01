# Askboard - web app

The React front end of Askboard: the website and docs, sign-up and sign-in, and the whole app under `/app` - Ask AI, boards, charts, team chat, sources, datasets, the SQL and Python editors, automations, alerts, team, access rules and settings. The [main README](../README.md) describes each feature.

Stack: React 18, TypeScript, Vite 6, Tailwind v4, React Router 7 (data router), TanStack Query 5, openapi-fetch with types generated from the API, Radix primitives, ECharts 6, Vitest and Playwright.

## Run it locally

1. Start the API stack first (see [../askboard-server/README.md](../askboard-server/README.md)): FastAPI on port 8000, Redis, and Mailpit on http://localhost:8025. Seed the sample workspaces with `python -m app.cli seed` inside the api container.
2. Copy `.env.example` to `.env` (every value has a default, so this is optional).
3. Install and start:

   ```
   npm install
   npm run dev
   ```

Vite serves on port 5173 and sends `/api` to the API, keeping the `Host` header so the API knows which workspace a request is for.

## Hosts

The app runs on three kinds of host. Browsers send every `*.localhost` name to this machine by themselves, so nothing needs adding to the hosts file.

| Address | What it is |
|---|---|
| http://localhost:5173 | The website (landing page) |
| http://app.localhost:5173 | Sign up, sign in, find your workspaces |
| http://&lt;slug&gt;.localhost:5173 | A workspace: its sign-in page and the app under `/app` |

Sample workspaces from the seed: `bluebird-traders` and `kestrel-labs`, each with `admin@<name>.example` and `member@<name>.example`, password `Sample-Pass-2026` (local sample data only). Emails (codes, reset links, magic links) land in Mailpit.

Signing in on the root host hands the session over to the workspace's own address with a one-time code (`/continue#code=...`). The app allows one signed-in device per account: a second sign-in signs the first one out.

## Everyday commands

| Command | What it does |
|---|---|
| `npm run dev` | Start Vite on port 5173 |
| `npm run typecheck` | TypeScript (`tsc -b`) |
| `npm run lint` | ESLint |
| `npm test` | Vitest unit tests (`src/**/*.test.ts`) |
| `npm run e2e` | Playwright end-to-end tests, desktop and a 390 px phone (needs the API stack and the seed) |
| `npm run api:types` | Regenerate `src/shared/api/schema.d.ts` from the running API's OpenAPI document |
| `npm run build` | Type-check and build to `build/` |

Playwright needs a Chromium: `npx playwright install chromium`, or set `PW_CHROMIUM_PATH` to one you already have. The suite runs one test at a time (one device per account) and clears the local API's rate-limit counters in Redis before each test, since it signs in far more often than a person would.

## Where things are

| Folder | What it holds |
|---|---|
| `src/router.tsx` | One route tree per kind of host |
| `src/shared/api/` | The API client: typed requests, the `{success, data}` envelope, CSRF, refresh-and-retry, `ApiError` |
| `src/shared/hosts.ts`, `src/shared/brand.ts` | Which host a page is on, addresses of the others, product name and support address |
| `src/shared/ui/` | Buttons, fields, select, checkbox, switch, dialogs, menus, popovers, tooltips, toasts |
| `src/features/auth/` | Sign-up, the email code step, sign-in, reset, find workspaces, magic link, handoff |
| `src/features/session/` | The session gate around `/app` and the "Loading Workspace" screen |
| `src/features/shell/` | Sidebar, top bar, phone drawer, Quick Launcher, User Settings, banners, placeholder pages |
| `src/features/home/` | Home: counts, query activity chart, query health, members, access and roles |
| `src/features/settings/` | The Settings frame (search, sections, Unsaved changes bar, leave guard) and General & regional |
| `src/features/landing/` | The website's landing page |
| `e2e/` | Playwright tests and their helpers |

Rules each page follows (the numbers, the greeting, the address preview, the unsaved state) live in small `*-logic.ts` files next to the page, with their tests beside them.

## Theme

- `src/index.css` - the Askboard theme: Tailwind's colour scales rebuilt around paper, ink `#0b1222` and saffron `#f5a524` (the same system as the website), Bricolage Grotesque / Inter / JetBrains Mono, and helper classes (`dv-*` for the app). `src/features/appearance/appearance-logic.ts` holds the other themes and accents a workspace can pick.
- `src/shared/utils/chart-theme.ts` - chart colours. The series palette was validated for colour blindness as a set; take its slots in order.
- `src/shared/components/brand-logo.tsx` - the logo: the Askboard icon (`public/brand/askboard-icon.svg`, also the favicon) and the wordmark. Names in `src/shared/brand.ts`; "by AlgoInsight" appears only in the footers.
