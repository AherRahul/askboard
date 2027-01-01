/** The CUSTOMIZE settings: their sections per type, search, the patches they make, and that renderers read them. */
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { controlPatch, controlValue, searchSections, sectionsFor } from './customize-schema';
import { BATCH_A, TYPE_NAMES } from './renderers/chart-types';

describe('CUSTOMIZE settings', () => {
  it('starts every type with GENERAL SETTINGS', () => {
    for (const key of Object.keys(TYPE_NAMES)) expect(sectionsFor(key)[0].title).toBe('GENERAL SETTINGS');
  });

  it('gives a type without settings of its own only the common sections', () => {
    expect(sectionsFor('not_a_type').map((section) => section.title)).toEqual([
      'GENERAL SETTINGS',
      'DISPLAY',
      'VALUE FORMAT'
    ]);
    expect(sectionsFor('pivot_3d')[0].controls[0].placeholder).toBe('Pivot title');
  });

  it('lists the settings of the time and ranking types', () => {
    expect(sectionsFor('waffle').map((section) => section.title)).toEqual([
      'GENERAL SETTINGS',
      'GRID',
      'DISPLAY',
      'VALUE FORMAT'
    ]);
    const legend = sectionsFor('stream')[1].controls.find((control) => control.key === 'legendPosition');
    expect(legend?.options?.map((option) => option.label)).toEqual(['Bottom', 'Right', 'Hidden']);
    // Each Control chart rule is a switch over one list setting.
    const rules = sectionsFor('control').find((section) => section.title === 'RULES')?.controls ?? [];
    expect(rules).toHaveLength(4);
    expect(controlValue(rules[1], {})).toBe(true);
    expect(controlPatch(rules[1], false, {})).toEqual({ controlRules: [1, 3, 4] });
    expect(controlPatch(rules[1], true, { controlRules: [4, 1] })).toEqual({ controlRules: [1, 2, 4] });
  });

  it('lists the plan sections of the drawn types', () => {
    expect(sectionsFor('bar').map((section) => section.title)).toEqual([
      'GENERAL SETTINGS',
      'BAR DISPLAY',
      'SORT AND LIMIT',
      'COLORS & FORMATTING',
      'AXES'
    ]);
    expect(sectionsFor('table')[0].controls[0].placeholder).toBe('Table title');
    expect(sectionsFor('big_number')[0].controls.map((control) => control.label)).toEqual([
      'Metric label override',
      'Sub value text',
      'Footer note'
    ]);
  });

  it('finds settings by label, help or section', () => {
    const found = searchSections(sectionsFor('bar'), 'legend');
    expect(found.map((section) => section.title)).toEqual(['BAR DISPLAY']);
    expect(found[0].controls.map((control) => control.label)).toEqual(['Legend']);
    expect(searchSections(sectionsFor('bar'), 'axes')[0].controls.length).toBeGreaterThan(5);
    expect(searchSections(sectionsFor('bar'), 'nothing like this')).toEqual([]);
  });

  it('reads defaults and writes the keys the renderers read', () => {
    const display = sectionsFor('bar')[1].controls;
    const stack = display.find((control) => control.key === 'stackMode');
    expect(stack && controlValue(stack, { stacked: true })).toBe('stacked');
    expect(stack && controlPatch(stack, 'percent', {})).toEqual({ stackMode: 'percent', stacked: true });
    const width = display.find((control) => control.key === 'barWidth');
    expect(width && controlValue(width, {})).toBe(0.7);
    const totals = sectionsFor('waterfall')[1].controls.find((control) => control.key === 'waterfallTotals');
    expect(totals && controlPatch(totals, 'Opening stock, Gross profit', {})).toEqual({
      waterfallTotals: ['Opening stock', 'Gross profit']
    });
    expect(totals && controlValue(totals, { waterfallTotals: ['A', 'B'] })).toBe('A, B');
    const pageSize = sectionsFor('table')[2].controls.find((control) => control.key === 'tablePageSize');
    expect(pageSize && controlPatch(pageSize, '100', {})).toEqual({ tablePageSize: 100 });
  });

  it('only offers settings that the renderers read', () => {
    // Vitest runs from the app folder.
    const folder = join(process.cwd(), 'src', 'features', 'charts', 'renderers');
    const source = readdirSync(folder)
      .filter((name) => /\.tsx?$/.test(name) && !name.includes('.test.'))
      .map((name) => readFileSync(join(folder, name), 'utf8'))
      .join('\n');
    // Top N is applied by the query on the server, like the sort.
    const serverSide = new Set(['topN']);
    const missing: string[] = [];
    for (const type of BATCH_A) {
      for (const section of sectionsFor(type)) {
        for (const control of section.controls) {
          if (control.kind === 'editor' || serverSide.has(control.key)) continue;
          const read = source.includes(`'${control.key}'`) || new RegExp(`\\.${control.key}\\b`).test(source);
          if (!read) missing.push(`${type}.${control.key}`);
        }
      }
    }
    expect(missing).toEqual([]);
  });
});
