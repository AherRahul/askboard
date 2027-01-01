/**
 * Filled map (plan 04, section 3.13.19): the world map, matching the data's regions to it, and the option.
 *
 * The map is Natural Earth's 1:110m countries from the `world-atlas` package (ISC licence), loaded on first
 * use (about 100 KB) and turned into GeoJSON with `topojson-client`. A region value matches a country by
 * its name as Natural Earth writes it ("Dem. Rep. Congo"), a common name ("DR Congo", "USA"), or its ISO
 * code: two letters ("DE"), three letters ("DEU") or the number ("276"). Case, accents and punctuation are
 * ignored. Values that match nothing are listed under the map rather than dropped quietly; when nothing
 * matches, the map gives way to a message saying so.
 *
 * The India map ("India (states and union territories)") is not bundled: no permissively licensed source
 * was added, so that choice shows a message instead.
 */
import type { FeatureCollection } from 'geojson';
import type { GeometryCollection } from 'topojson-specification';
import { categoryLabel, formatValue, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  baseOption,
  nameOf,
  pxOf,
  readBool,
  readNumber,
  readString,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';

export const WORLD_MAP = 'algoinsight-world';

// ISO 3166 codes of the countries on the map: numeric, alpha-2, alpha-3.
const CODES =
  '242FJFJI 834TZTZA 732EHESH 124CACAN 840USUSA 398KZKAZ 860UZUZB 598PGPNG 360IDIDN 032ARARG 152CLCHL ' +
  '180CDCOD 706SOSOM 404KEKEN 729SDSDN 148TDTCD 332HTHTI 214DODOM 643RURUS 044BSBHS 238FKFLK 578NONOR ' +
  '304GLGRL 260TFATF 626TLTLS 710ZAZAF 426LSLSO 484MXMEX 858UYURY 076BRBRA 068BOBOL 604PEPER 170COCOL ' +
  '591PAPAN 188CRCRI 558NINIC 340HNHND 222SVSLV 320GTGTM 084BZBLZ 862VEVEN 328GYGUY 740SRSUR 250FRFRA ' +
  '218ECECU 630PRPRI 388JMJAM 192CUCUB 716ZWZWE 072BWBWA 516NANAM 686SNSEN 466MLMLI 478MRMRT 204BJBEN ' +
  '562NENER 566NGNGA 120CMCMR 768TGTGO 288GHGHA 384CICIV 324GNGIN 624GWGNB 430LRLBR 694SLSLE 854BFBFA ' +
  '140CFCAF 178CGCOG 266GAGAB 226GQGNQ 894ZMZMB 454MWMWI 508MZMOZ 748SZSWZ 024AOAGO 108BIBDI 376ILISR ' +
  '422LBLBN 450MGMDG 275PSPSE 270GMGMB 788TNTUN 012DZDZA 400JOJOR 784AEARE 634QAQAT 414KWKWT 368IQIRQ ' +
  '512OMOMN 548VUVUT 116KHKHM 764THTHA 418LALAO 104MMMMR 704VNVNM 408KPPRK 410KRKOR 496MNMNG 356ININD ' +
  '050BDBGD 064BTBTN 524NPNPL 586PKPAK 004AFAFG 762TJTJK 417KGKGZ 795TMTKM 364IRIRN 760SYSYR 051AMARM ' +
  '752SESWE 112BYBLR 804UAUKR 616PLPOL 040ATAUT 348HUHUN 498MDMDA 642ROROU 440LTLTU 428LVLVA 233EEEST ' +
  '276DEDEU 100BGBGR 300GRGRC 792TRTUR 008ALALB 191HRHRV 756CHCHE 442LULUX 056BEBEL 528NLNLD 620PTPRT ' +
  '724ESESP 372IEIRL 540NCNCL 090SBSLB 554NZNZL 036AUAUS 144LKLKA 156CNCHN 158TWTWN 380ITITA 208DKDNK ' +
  '826GBGBR 352ISISL 031AZAZE 268GEGEO 608PHPHL 458MYMYS 096BNBRN 705SISVN 246FIFIN 703SKSVK 203CZCZE ' +
  '232ERERI 392JPJPN 600PYPRY 887YEYEM 682SASAU 196CYCYP 504MAMAR 818EGEGY 434LYLBY 231ETETH 262DJDJI ' +
  '800UGUGA 646RWRWA 070BABIH 807MKMKD 688RSSRB 499MEMNE 780TTTTO 728SSSSD';

// Other ways people write the countries whose map names are short or unusual.
const ALIASES: Record<string, string[]> = {
  'United States of America': ['united states', 'usa', 'us', 'u s a', 'u s', 'america'],
  'United Kingdom': ['uk', 'u k', 'great britain', 'britain'],
  Russia: ['russian federation'],
  'South Korea': ['korea', 'republic of korea', 'korea republic of', 'korea rep'],
  'North Korea': ['dprk', 'democratic peoples republic of korea', 'korea democratic peoples republic of'],
  Czechia: ['czech republic'],
  "Côte d'Ivoire": ['ivory coast'],
  'Dem. Rep. Congo': [
    'democratic republic of the congo',
    'dr congo',
    'drc',
    'congo democratic republic of the',
    'congo kinshasa'
  ],
  Congo: ['republic of the congo', 'congo brazzaville', 'congo republic'],
  'Bosnia and Herz.': ['bosnia and herzegovina', 'bosnia'],
  Macedonia: ['north macedonia'],
  eSwatini: ['swaziland'],
  'S. Sudan': ['south sudan'],
  'Central African Rep.': ['central african republic'],
  'Dominican Rep.': ['dominican republic'],
  'Eq. Guinea': ['equatorial guinea'],
  'Solomon Is.': ['solomon islands'],
  'Falkland Is.': ['falkland islands'],
  'Fr. S. Antarctic Lands': ['french southern and antarctic lands', 'french southern territories'],
  'W. Sahara': ['western sahara'],
  'Timor-Leste': ['east timor'],
  Vietnam: ['viet nam'],
  Laos: ['lao pdr', 'lao peoples democratic republic'],
  Iran: ['iran islamic republic of', 'islamic republic of iran'],
  Syria: ['syrian arab republic'],
  Tanzania: ['united republic of tanzania', 'tanzania united republic of'],
  Bolivia: ['bolivia plurinational state of'],
  Venezuela: ['venezuela bolivarian republic of'],
  Moldova: ['republic of moldova', 'moldova republic of'],
  Brunei: ['brunei darussalam'],
  Myanmar: ['burma'],
  Turkey: ['turkiye'],
  Palestine: ['state of palestine', 'palestine state of', 'palestinian territories'],
  'United Arab Emirates': ['uae'],
  Taiwan: ['taiwan province of china'],
  'N. Cyprus': ['northern cyprus'],
  Kosovo: ['xk', 'xkx']
};

/** A region value as a lookup key: lower case, no accents or punctuation, "&" read as "and", no leading "the". */
export function regionKey(value: unknown): string {
  return String(value ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/&/g, ' and ')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/^the /, '');
}

/** Finds the map's name for a region written out in words (the map's spelling or a common one), or null. */
export function regionMatcher(names: string[]): (value: unknown) => string | null {
  const index = new Map<string, string>();
  const known = new Set(names);
  for (const name of names) index.set(regionKey(name), name);
  for (const [name, aliases] of Object.entries(ALIASES)) {
    if (!known.has(name)) continue;
    for (const alias of aliases) index.set(regionKey(alias), name);
  }
  return (value: unknown) => index.get(regionKey(value)) ?? null;
}

export interface IWorldMap {
  geoJson: FeatureCollection;
  names: string[];
  /** ISO numeric code -> map name */
  byNumber: Record<string, string>;
}

let loading: Promise<IWorldMap> | null = null;

/** The world map as GeoJSON (Antarctica left out), loaded once. */
export function loadWorldMap(): Promise<IWorldMap> {
  loading ??= Promise.all([import('world-atlas/countries-110m.json'), import('topojson-client')]).then(
    ([atlas, topojson]) => {
      const world = atlas.default;
      const countries = world.objects.countries as GeometryCollection;
      const collection = topojson.feature(world, countries) as FeatureCollection;
      collection.features = collection.features.filter((item) => item.properties?.name !== 'Antarctica');
      const byNumber: Record<string, string> = {};
      for (const item of collection.features) {
        const name = String(item.properties?.name ?? '');
        if (item.id !== undefined) byNumber[String(item.id).padStart(3, '0')] = name;
      }
      const names = collection.features.map((item) => String(item.properties?.name ?? ''));
      return { geoJson: collection, names, byNumber };
    }
  );
  loading.catch(() => {
    loading = null;
  });
  return loading;
}

/** The matcher for the loaded map: names, aliases and ISO codes (two letters, three letters, number). */
export function worldMatcher(map: Pick<IWorldMap, 'names' | 'byNumber'>): (value: unknown) => string | null {
  const byName = regionMatcher(map.names);
  const byCode = new Map<string, string>();
  for (const entry of CODES.split(' ')) {
    const name = map.byNumber[entry.slice(0, 3)];
    if (!name) continue;
    byCode.set(entry.slice(0, 3), name);
    byCode.set(entry.slice(3, 5).toLowerCase(), name);
    byCode.set(entry.slice(5, 8).toLowerCase(), name);
  }
  return (value: unknown) => {
    const key = regionKey(value);
    if (!key) return null;
    if (/^\d{1,3}$/.test(key)) return byCode.get(key.padStart(3, '0')) ?? null;
    // Two- and three-letter values are codes first ("IN" is India, not a name).
    if (/^[a-z]{2,3}$/.test(key) && byCode.has(key)) return byCode.get(key) ?? null;
    return byName(value);
  };
}

// ── Colour scales ───────────────────────────────────────────────────────────────────────────────

/** Sequential ramps, lightest first (the light theme's order; the dark theme reads them reversed). */
export const RAMPS: Record<string, string[]> = {
  blue: ['#dbe5fd', '#9cb5f6', '#5b84f0', '#1d4fe3', '#0b2f9e'],
  green: ['#def7ec', '#84e1bc', '#31c48d', '#0e9f6e', '#03543f'],
  orange: ['#feecdc', '#fdba8c', '#ff8a4c', '#d03801', '#8a2c0d'],
  red: ['#fde8e8', '#f8b4b4', '#f05252', '#c81e1e', '#771d1d'],
  purple: ['#edebfe', '#cabffd', '#ac94fa', '#7e3af2', '#4a1d96'],
  teal: ['#e0f7f4', '#8fdcd0', '#22b3a2', '#127f9a', '#1e3a8a'],
  warm: ['#fff7c2', '#fdd36b', '#f59e0b', '#e8590c', '#b91c1c'],
  viridis: ['#fde725', '#5ec962', '#21918c', '#3b528b', '#440154']
};

export function rampOf(config: Record<string, unknown>, mode: 'light' | 'dark'): string[] {
  const scheme = readString(config, 'geoColorScheme', 'blue');
  let ramp = RAMPS[scheme] ?? RAMPS.blue;
  if (scheme === 'custom') {
    const low = readString(config, 'geoColorLow', RAMPS.blue[0]);
    const high = readString(config, 'geoColorHigh', RAMPS.blue[4]);
    ramp = [low, high];
  }
  if (mode === 'dark') ramp = [...ramp].reverse();
  if (readBool(config, 'geoReverse', false)) ramp = [...ramp].reverse();
  return ramp;
}

/** The value the colour follows: as it is, its square root, or its logarithm (keeping the sign). */
export function scaleValue(value: number, scale: string): number {
  if (scale === 'sqrt') return Math.sign(value) * Math.sqrt(Math.abs(value));
  if (scale === 'log') return value > 0 ? Math.log10(value) : 0;
  return value;
}

export function unscaleValue(value: number, scale: string): number {
  if (scale === 'sqrt') return Math.sign(value) * value * value;
  if (scale === 'log') return 10 ** value;
  return value;
}

/** "Brazil, Chile, Peru, Japan and 2 more": the first few names, then how many are left. */
export function someNames(names: string[], shown = 4): string {
  const head = names.slice(0, shown).join(', ');
  const more = names.length - shown;
  return more > 0 ? `${head} and ${more} more` : head;
}

const MAP_NAMES: Record<string, string> = {
  world: 'World (countries)',
  india_states: 'India (states and union territories)'
};

/**
 * The Filled map option. `match` turns a region value into the map's name (worldMatcher for the loaded
 * map). Reads: x (region), y, geoMap, geoColorScheme, geoColorLow, geoColorHigh, geoColorMode (continuous,
 * stepped, quantile), geoSteps, geoScale (linear, sqrt, log), geoMin, geoMax, geoReverse, geoLabels (none,
 * names, values, both), geoShowLegend, geoShowBorders, geoZoomControls, geoLandColor, geoBorderColor,
 * tooltipEnabled and the value format.
 */
export function geoOption(ctx: IRenderContext, match: (value: unknown) => string | null): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const regionColumn = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!regionColumn || !measure) return { option: null, message: { title: 'Add a region column and a value.' } };
  const mapKey = readString(config, 'geoMap', 'world');
  if (mapKey !== 'world') {
    return {
      option: null,
      message: {
        title: "The India map isn't bundled yet.",
        lines: ['Choose World (countries) under MAP in Customize, or show this data as a Bar or a Table for now.']
      }
    };
  }

  const format = valueFormatter(ctx, measure.column);
  const totals = new Map<string, number>();
  const shownAs = new Map<string, string>();
  const missing: string[] = [];
  const seen = new Set<string>();
  for (const row of ctx.rows) {
    const raw = row[regionColumn];
    if (raw === null || raw === undefined || raw === '') continue;
    const text = categoryLabel(raw);
    const name = match(raw);
    if (!name) {
      if (!seen.has(text)) missing.push(text);
      seen.add(text);
      continue;
    }
    seen.add(text);
    const value = toNumber(row[measure.alias]);
    if (value === null) continue;
    totals.set(name, (totals.get(name) ?? 0) + value);
    shownAs.set(name, text);
  }
  if (totals.size === 0) {
    const count = seen.size;
    return {
      option: null,
      message: {
        title:
          count === 1
            ? "This map doesn't have the one region in your data."
            : `This map has none of the ${count} regions in your data.`,
        lines: [
          someNames(missing),
          `Make sure ${MAP_NAMES[mapKey]} is the right map for this data, and check how the region column spells its values.`
        ].filter(Boolean)
      }
    };
  }
  const note = missing.length
    ? `${missing.length} ${missing.length === 1 ? 'region is' : 'regions are'} not on this map: ${someNames(missing, 8)}.`
    : null;

  const scale = readString(config, 'geoScale', 'linear');
  const values = [...totals.values()];
  const rawMin = readNumber(config, 'geoMin') ?? Math.min(...values);
  const rawMax = readNumber(config, 'geoMax') ?? Math.max(...values);
  const low = scaleValue(rawMin, scale);
  const high = scaleValue(rawMax, scale) === low ? low + 1 : scaleValue(rawMax, scale);
  const ramp = rampOf(config, theme.mode);
  const colorMode = readString(config, 'geoColorMode', 'continuous');
  const steps = Math.round(Math.min(9, Math.max(2, readNumber(config, 'geoSteps') ?? 5)));
  const legendText = (value: number) =>
    formatValue(unscaleValue(value, scale), config, { locale: ctx.locale, currency: ctx.currency, style: 'compact' });
  const showLegend = readBool(config, 'geoShowLegend', true);
  const legendBase = {
    show: showLegend,
    left: px(8),
    bottom: px(8),
    itemWidth: px(12),
    itemHeight: px(12),
    textStyle: { color: theme.muted, fontSize: px(11) },
    seriesIndex: 0
  };
  let visualMap: Record<string, unknown>;
  if (colorMode === 'continuous') {
    visualMap = {
      ...legendBase,
      type: 'continuous',
      min: low,
      max: high,
      orient: 'horizontal',
      itemHeight: px(140),
      calculable: false,
      text: [legendText(high), legendText(low)],
      inRange: { color: ramp }
    };
  } else {
    const scaled = values.map((value) => scaleValue(value, scale)).sort((a, b) => a - b);
    const edges: number[] = [];
    for (let i = 0; i <= steps; i += 1) {
      if (colorMode === 'quantile')
        edges.push(scaled[Math.min(scaled.length - 1, Math.round((i / steps) * (scaled.length - 1)))]);
      else edges.push(low + ((high - low) * i) / steps);
    }
    const colorAt = (i: number) => {
      const position = steps === 1 ? 0 : (i / (steps - 1)) * (ramp.length - 1);
      return ramp[Math.round(position)];
    };
    visualMap = {
      ...legendBase,
      type: 'piecewise',
      orient: 'vertical',
      pieces: Array.from({ length: steps }, (_, i) => ({
        min: edges[i],
        max: edges[i + 1],
        color: colorAt(i),
        label: `${legendText(edges[i])} - ${legendText(edges[i + 1])}`
      }))
    };
  }

  const labels = readString(config, 'geoLabels', 'none');
  const borders = readBool(config, 'geoShowBorders', true);
  const pick = (key: string, fallback: string) => {
    const value = readString(config, key);
    return /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
  };
  const data = [...totals].map(([name, value]) => ({
    name,
    value: scaleValue(value, scale),
    raw: value,
    shown: shownAs.get(name)
  }));

  return {
    note,
    option: {
      ...baseOption(ctx),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { name: string; data?: { raw: number; shown?: string } }) => {
          if (!item.data) return tooltipHtml(item.name, [{ name: nameOf(ctx, measure.column), value: 'No data' }]);
          const title =
            item.data.shown && regionKey(item.data.shown) !== regionKey(item.name)
              ? `${item.name} (${item.data.shown})`
              : item.name;
          return tooltipHtml(title, [{ name: nameOf(ctx, measure.column), value: format(item.data.raw) }]);
        }
      }),
      visualMap,
      series: [
        {
          type: 'map',
          id: 'filled-map',
          map: WORLD_MAP,
          roam: readBool(config, 'geoZoomControls', true),
          scaleLimit: { min: 1, max: 16 },
          layoutCenter: ['50%', '50%'],
          layoutSize: '100%',
          aspectScale: 1,
          itemStyle: {
            areaColor: pick('geoLandColor', theme.empty),
            borderColor: pick('geoBorderColor', theme.surface),
            borderWidth: borders ? 0.6 : 0
          },
          emphasis: {
            itemStyle: { areaColor: undefined, borderColor: theme.ink, borderWidth: 1 },
            label: { show: labels !== 'none', color: theme.ink }
          },
          select: { disabled: true },
          label: {
            show: labels !== 'none',
            color: theme.ink,
            fontSize: px(10),
            formatter: (item: { name: string; data?: { raw: number } }) => {
              if (!item.data) return '';
              if (labels === 'names') return item.name;
              if (labels === 'values') return format(item.data.raw);
              return `${item.name}\n${format(item.data.raw)}`;
            }
          },
          labelLayout: { hideOverlap: true },
          data
        }
      ]
    }
  };
}
