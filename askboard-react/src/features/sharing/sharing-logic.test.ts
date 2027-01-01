import { describe, expect, it } from 'vitest';
import { ApiError } from '../../shared/api/client';
import type { DashboardFilter, PublicDashboard } from '../dashboards/dashboards-api';
import type { ShareLink } from './sharing-api';
import {
  chipsOf,
  codeSample,
  expiryChoices,
  fieldError,
  missingWarning,
  opensLine,
  setFilterValues,
  stateOf,
  visitorFilters
} from './sharing-logic';

function link(overrides: Partial<ShareLink> = {}): ShareLink {
  return {
    id: 1,
    kind: 'public',
    name: null,
    url: 'http://app.localhost:5173/s/abc',
    code: null,
    role: { id: 3, name: 'admin', row_rules: [] },
    filters_mode: 'editable',
    filter_state: {},
    has_password: false,
    expires_at: null,
    allow_download: false,
    trusted_origins: [],
    viewer_rows: { enabled: false, columns: [] },
    secret_rotated_at: null,
    is_enabled: true,
    status: 'active',
    count_opens: true,
    open_count: 0,
    last_opened_at: null,
    created_by: null,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    ...overrides
  };
}

describe('expiry choices', () => {
  it('keeps every choice under a long cap and drops longer ones under a short cap', () => {
    expect(expiryChoices(365).map((c) => c.value)).toEqual(['5h', '1d', '5d', '10d', '1m', 'never']);
    expect(expiryChoices(7).map((c) => c.value)).toEqual(['5h', '1d', '5d', 'never']);
  });
});

describe('cards', () => {
  it('counts opens in words', () => {
    expect(opensLine({ open_count: 0, last_opened_at: null })).toBe('Opened 0 times');
    expect(opensLine({ open_count: 1, last_opened_at: '2026-11-28T10:57:00Z' })).toMatch(
      /^Opened once · last Nov 28, 2026, /
    );
    expect(opensLine({ open_count: 1200, last_opened_at: '2026-11-28T10:57:00Z' })).toMatch(
      /^Opened 1,200 times · last /
    );
  });

  it('lists a public link’s chips in order', () => {
    const chips = chipsOf(link({ has_password: true, allow_download: true, filters_mode: 'locked', status: 'off' }));
    expect(chips.map((c) => c.label)).toEqual([
      'admin',
      'Password',
      'Never expires',
      'PDF download',
      'Filters locked',
      'Off'
    ]);
    expect(chips.at(-1)?.tone).toBe('off');
  });

  it('lists an embed’s sites, its expiry and its viewer column', () => {
    const chips = chipsOf(
      link({
        kind: 'embed',
        trusted_origins: ['https://intranet.example'],
        expires_at: '2026-12-28T10:57:00Z',
        viewer_rows: { enabled: true, columns: ['store_id'] },
        status: 'expired'
      })
    );
    expect(chips.map((c) => c.label)).toEqual([
      'https://intranet.example',
      expect.stringMatching(/^Expires Dec 28, 2026, /),
      'Rows by store_id',
      'Expired'
    ]);
  });
});

describe('locked filters', () => {
  it('keeps only the values someone set', () => {
    expect(setFilterValues({ region: ['Europe'], category: [], from: null, q: '', range: {} })).toEqual({
      region: ['Europe']
    });
  });
});

describe('per-viewer rows', () => {
  it('names the charts that lack the column', () => {
    expect(missingWarning({ name: 'store_id', type: 'int64', charts: 2, missing: [] })).toBeNull();
    expect(missingWarning({ name: 'id', type: 'int64', charts: 1, missing: ['Revenue by region'] })).toBe(
      "1 chart doesn't have id: Revenue by region. It shows nothing in this embed."
    );
    expect(missingWarning({ name: 'store_id', type: 'int64', charts: 1, missing: ['A', 'B', 'C'] })).toBe(
      "3 charts don't have store_id: A, B, C. They show nothing in this embed."
    );
  });

  it('fills the column into the server samples', () => {
    expect(codeSample('node', ['store_id'])).toContain('{ rows: { store_id: user.storeId } }');
    expect(codeSample('node', ['store_id'])).toContain('process.env.DATAVIZ_EMBED_SECRET');
    expect(codeSample('python', ['store_id'])).toContain('{"rows": {"store_id": user.store_id}');
    expect(codeSample('php', ['region'])).toContain("['rows' => ['region' => $user->region]");
  });
});

describe('errors', () => {
  it('puts a server error under its field', () => {
    expect(fieldError(new ApiError(422, 'origin_invalid', 'Line 2 isn’t a site address.'))).toEqual({
      field: 'sites',
      message: 'Line 2 isn’t a site address.'
    });
    expect(fieldError(new ApiError(422, 'password_too_short', 'Use at least 6 characters.')).field).toBe('password');
    expect(fieldError(new Error('Network')).field).toBe('form');
  });

  it('turns a refused page into its state', () => {
    expect(stateOf(new ApiError(410, 'link_expired', 'x')).heading).toBe('This link has expired');
    expect(stateOf(new ApiError(404, 'link_not_found', 'x'))).toEqual({
      heading: 'This link no longer works',
      body: 'Ask the person who shared it for a new one.'
    });
    const missing = 'This board needs a sign-in from the site it is shown on.';
    expect(stateOf(new ApiError(401, 'viewer_token_missing', missing))).toEqual({ heading: missing });
  });
});

describe('the public page’s filters', () => {
  const region = { key: 'region', default: null, locked: false } as unknown as DashboardFilter;
  const category = { key: 'category', default: ['Phones'], locked: false } as unknown as DashboardFilter;
  const page = (overrides: Partial<PublicDashboard>): PublicDashboard =>
    ({ filters: [region, category], filters_mode: 'editable', fixed_values: {}, ...overrides }) as PublicDashboard;

  it('leaves an editable link alone', () => {
    expect(visitorFilters(page({}), false, {})).toEqual([region, category]);
  });

  it('locks every filter of a locked link, at the creator’s values', () => {
    const out = visitorFilters(page({ filters_mode: 'locked', fixed_values: { region: ['Europe'] } }), false, {});
    expect(out.map((f) => [f.locked, f.default])).toEqual([
      [true, ['Europe']],
      [true, ['Phones']]
    ]);
  });

  it('keeps a fixed embed’s values from its address, and a viewer token’s filters', () => {
    const fixed = visitorFilters(page({ filters_mode: 'fixed' }), true, { region: ['Asia Pacific'] });
    expect(fixed[0]).toMatchObject({ locked: true, default: ['Asia Pacific'] });
    const pinned = visitorFilters(page({ fixed_values: { category: ['Audio'] } }), true, {});
    expect(pinned[0]).toBe(region);
    expect(pinned[1]).toMatchObject({ locked: true, default: ['Audio'] });
  });
});
