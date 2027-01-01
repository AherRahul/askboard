/**
 * The editor's edits as pure functions over the document (plan 05, 3.8 and 3.11 to 3.16): add, move, resize,
 * duplicate and remove tiles; tabs; filters; and the Board panel's settings. Each returns a new
 * document, so undo keeps the old one. Kept pure so Vitest covers them.
 */
import {
  BLOCK_SIZES,
  COLUMNS,
  freeSpot,
  IBox,
  IEditorDoc,
  IEditorFilter,
  IEditorItem,
  ItemKind,
  MAX_H,
  minSize,
  nearestFree,
  newKey,
  newTabName
} from './dashboards-logic';

/** A new block's starting content (3.13). */
export function blockDefaults(kind: string): Record<string, unknown> {
  switch (kind) {
    case 'header':
      return { title: 'Header', subtitle: '', size: 'large', align: 'left', border: false };
    case 'text':
      return { markdown: '' };
    case 'section':
      return { title: 'Section', description: '', color: 'accent', border: false };
    case 'kpi':
      return { title: '', dataset_id: null, chart: {} };
    case 'divider':
      return { style: 'line', label: '', border: false };
    case 'spacer':
      return { border: false };
    default:
      return {};
  }
}

const onTab = (doc: IEditorDoc, tab: string | null): IEditorItem[] => doc.items.filter((item) => item.tab === tab);

/** A box kept inside the grid and the size limits of its kind. */
export function clampBox(kind: string, box: IBox): IBox {
  const min = minSize(kind);
  const w = Math.min(Math.max(Math.round(box.w), min.w), COLUMNS);
  const h = Math.min(Math.max(Math.round(box.h), min.h), MAX_H);
  const x = Math.min(Math.max(Math.round(box.x), 0), COLUMNS - w);
  const y = Math.max(Math.round(box.y), 0);
  return { x, y, w, h };
}

/** Adds a chart or a block on a tab: at the next free spot, or where it was dropped (nearest free cell). */
export function addItem(
  doc: IEditorDoc,
  tab: string | null,
  kind: ItemKind,
  chartId: number | null = null,
  at: { x: number; y: number } | null = null
): { doc: IEditorDoc; key: string } {
  const size = BLOCK_SIZES[kind] ?? BLOCK_SIZES.chart;
  const others = onTab(doc, tab);
  const spot = at ? nearestFree(others, clampBox(kind, { ...size, ...at })) : freeSpot(others, size.w, size.h);
  const key = newKey(doc.items.map((item) => item.item_key));
  const item: IEditorItem = {
    item_key: key,
    tab,
    kind,
    chart_id: kind === 'chart' ? chartId : null,
    title_override: null,
    x: spot.x,
    y: spot.y,
    w: size.w,
    h: size.h,
    config: blockDefaults(kind)
  };
  return { doc: { ...doc, items: [...doc.items, item] }, key };
}

/** The Selected panel's Column / Row / Width / Height: if the tile would overlap, it moves to the nearest free space. */
export function placeItem(doc: IEditorDoc, key: string, box: IBox): IEditorDoc {
  const item = doc.items.find((i) => i.item_key === key);
  if (!item) return doc;
  const others = onTab(doc, item.tab).filter((i) => i.item_key !== key);
  const clamped = clampBox(item.kind, box);
  const spot = nearestFree(others, clamped);
  return {
    ...doc,
    items: doc.items.map((i) => (i.item_key === key ? { ...i, ...clamped, ...spot } : i))
  };
}

/** The grid's boxes after a drag or a resize (the grid already kept them apart). */
export function applyBoxes(doc: IEditorDoc, boxes: Record<string, IBox>): IEditorDoc {
  return {
    ...doc,
    items: doc.items.map((item) => {
      const box = boxes[item.item_key];
      return box ? { ...item, ...clampBox(item.kind, box) } : item;
    })
  };
}

export function removeItem(doc: IEditorDoc, key: string): IEditorDoc {
  return {
    ...doc,
    items: doc.items.filter((item) => item.item_key !== key),
    // A filter that named the tile no longer does.
    filters: doc.filters.map((f) =>
      f.targets.includes(key) ? { ...f, targets: f.targets.filter((t) => t !== key) } : f
    )
  };
}

/** A copy of the tile (same chart, same settings) at the next free spot. */
export function duplicateItem(doc: IEditorDoc, key: string): { doc: IEditorDoc; key: string } {
  const item = doc.items.find((i) => i.item_key === key);
  if (!item) return { doc, key };
  const spot = freeSpot(onTab(doc, item.tab), item.w, item.h);
  const copyKey = newKey(doc.items.map((i) => i.item_key));
  const copy: IEditorItem = { ...item, item_key: copyKey, x: spot.x, y: spot.y, config: structuredClone(item.config) };
  return { doc: { ...doc, items: [...doc.items, copy] }, key: copyKey };
}

export function updateItem(doc: IEditorDoc, key: string, patch: Partial<IEditorItem>): IEditorDoc {
  return { ...doc, items: doc.items.map((item) => (item.item_key === key ? { ...item, ...patch } : item)) };
}

export function updateItemConfig(doc: IEditorDoc, key: string, patch: Record<string, unknown>): IEditorDoc {
  return {
    ...doc,
    items: doc.items.map((item) => (item.item_key === key ? { ...item, config: { ...item.config, ...patch } } : item))
  };
}

/** Arrow keys move a tile one cell; Shift+arrow resizes it (3.11). */
export function nudgeItem(doc: IEditorDoc, key: string, dx: number, dy: number, resize: boolean): IEditorDoc {
  const item = doc.items.find((i) => i.item_key === key);
  if (!item) return doc;
  const box = resize
    ? { x: item.x, y: item.y, w: item.w + dx, h: item.h + dy }
    : { x: item.x + dx, y: item.y + dy, w: item.w, h: item.h };
  const clamped = clampBox(item.kind, box);
  const others = onTab(doc, item.tab).filter((i) => i.item_key !== key);
  if (
    others.some(
      (o) =>
        o.x < clamped.x + clamped.w && clamped.x < o.x + o.w && o.y < clamped.y + clamped.h && clamped.y < o.y + o.h
    )
  )
    return doc; // no room there: stay put
  return updateItem(doc, key, clamped);
}

// ── Tabs (3.8) ──────────────────────────────────────────────────────────────────────────────────

export function addTab(doc: IEditorDoc): { doc: IEditorDoc; key: string } {
  const key = newKey(doc.tabs.map((tab) => tab.key));
  const name = newTabName(doc.tabs.map((tab) => tab.name));
  return { doc: { ...doc, tabs: [...doc.tabs, { key, name }] }, key };
}

export function renameTab(doc: IEditorDoc, key: string, name: string): IEditorDoc {
  const clean = name.trim().slice(0, 60);
  if (!clean) return doc;
  return { ...doc, tabs: doc.tabs.map((tab) => (tab.key === key ? { ...tab, name: clean } : tab)) };
}

/** Deleting a tab deletes its tiles. */
export function deleteTab(doc: IEditorDoc, key: string): IEditorDoc {
  const gone = new Set(doc.items.filter((item) => item.tab === key).map((item) => item.item_key));
  return {
    ...doc,
    tabs: doc.tabs.filter((tab) => tab.key !== key),
    items: doc.items.filter((item) => item.tab !== key),
    filters: doc.filters.map((f) => ({ ...f, targets: f.targets.filter((t) => !gone.has(t)) }))
  };
}

export function moveTab(doc: IEditorDoc, key: string, by: -1 | 1): IEditorDoc {
  const index = doc.tabs.findIndex((tab) => tab.key === key);
  const to = index + by;
  if (index < 0 || to < 0 || to >= doc.tabs.length) return doc;
  const tabs = [...doc.tabs];
  [tabs[index], tabs[to]] = [tabs[to], tabs[index]];
  return { ...doc, tabs };
}

/** A copy of a tab and its tiles, right after it ("Sales (copy)"). */
export function duplicateTab(doc: IEditorDoc, key: string | null, firstName: string): { doc: IEditorDoc; key: string } {
  const source = key === null ? { key: null, name: firstName } : doc.tabs.find((tab) => tab.key === key);
  if (!source) return { doc, key: key ?? '' };
  const tabKey = newKey(doc.tabs.map((tab) => tab.key));
  const taken = doc.items.map((item) => item.item_key);
  const copies = doc.items
    .filter((item) => item.tab === key)
    .map((item) => {
      const copyKey = newKey(taken);
      taken.push(copyKey);
      return { ...item, item_key: copyKey, tab: tabKey, config: structuredClone(item.config) };
    });
  const tabs = [...doc.tabs];
  const index = key === null ? -1 : tabs.findIndex((tab) => tab.key === key);
  tabs.splice(index + 1, 0, { key: tabKey, name: `${source.name} (copy)`.slice(0, 60) });
  return { doc: { ...doc, tabs, items: [...doc.items, ...copies] }, key: tabKey };
}

// ── Filters (3.15 and 3.16) ─────────────────────────────────────────────────────────────────────

/** A filter key from its column: "region", "region_2"... */
export function filterKeyFor(column: string, taken: string[]): string {
  const base =
    column
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 40) || 'filter';
  if (!taken.includes(base)) return base;
  for (let n = 2; ; n += 1) if (!taken.includes(`${base}_${n}`)) return `${base}_${n}`;
}

export function saveFilter(doc: IEditorDoc, filter: IEditorFilter, replacing: string | null): IEditorDoc {
  if (replacing) return { ...doc, filters: doc.filters.map((f) => (f.key === replacing ? filter : f)) };
  return { ...doc, filters: [...doc.filters, filter] };
}

export function removeFilter(doc: IEditorDoc, key: string): IEditorDoc {
  return {
    ...doc,
    filters: doc.filters
      .filter((f) => f.key !== key)
      .map((f) => (f.dependency === key ? { ...f, dependency: null } : f))
  };
}

export function moveFilter(doc: IEditorDoc, key: string, by: -1 | 1): IEditorDoc {
  const index = doc.filters.findIndex((f) => f.key === key);
  const to = index + by;
  if (index < 0 || to < 0 || to >= doc.filters.length) return doc;
  const filters = [...doc.filters];
  [filters[index], filters[to]] = [filters[to], filters[index]];
  return { ...doc, filters };
}

/** Would `child` depending on `parent` close a loop? */
export function makesLoop(doc: IEditorDoc, child: string, parent: string | null): boolean {
  let at = parent;
  const seen = new Set<string>();
  while (at) {
    if (at === child || seen.has(at)) return true;
    seen.add(at);
    at = doc.filters.find((f) => f.key === at)?.dependency ?? null;
  }
  return false;
}

/** "North, South, East, West" -> the options list (empty: the column's own values). */
export function parseOptions(text: string): string[] {
  return [
    ...new Set(
      text
        .split(',')
        .map((part) => part.trim())
        .filter(Boolean)
    )
  ].slice(0, 500);
}

// ── Settings (3.15) ─────────────────────────────────────────────────────────────────────────────

export function setSetting(doc: IEditorDoc, key: string, value: unknown): IEditorDoc {
  return { ...doc, settings: { ...doc.settings, [key]: value } };
}

export function setNested(doc: IEditorDoc, key: string, patch: Record<string, unknown>): IEditorDoc {
  const current = doc.settings[key];
  const base =
    current && typeof current === 'object' && !Array.isArray(current) ? (current as Record<string, unknown>) : {};
  return setSetting(doc, key, { ...base, ...patch });
}

/**
 * The board's default currency (`settings.currency`, currencies and exchange rates): a three-letter code, or
 * null to take it away (the key is removed, so the board goes back to each chart's own currency).
 */
export function setBoardCurrency(doc: IEditorDoc, currency: string | null): IEditorDoc {
  const code = typeof currency === 'string' ? currency.trim().toUpperCase() : '';
  if (/^[A-Z]{3}$/.test(code)) return setSetting(doc, 'currency', code);
  if (!('currency' in doc.settings)) return doc;
  const settings = { ...doc.settings };
  delete settings.currency;
  return { ...doc, settings };
}

/** Restore merges by tile key (3.21): the stored edits win, tiles only the server has are kept. */
export function mergeDraft(server: IEditorDoc, stored: IEditorDoc): IEditorDoc {
  const keys = new Set(stored.items.map((item) => item.item_key));
  const tabs = new Set([null, ...stored.tabs.map((tab) => tab.key)]);
  const items = [...stored.items];
  for (const item of server.items) {
    if (keys.has(item.item_key) || !tabs.has(item.tab)) continue;
    // Placed where there's room, so the merged layout never overlaps.
    const spot = freeSpot(
      items.filter((i) => i.tab === item.tab),
      item.w,
      item.h
    );
    items.push({ ...item, ...spot });
  }
  return { ...stored, items };
}
