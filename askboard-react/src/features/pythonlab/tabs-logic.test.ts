import { describe, expect, it } from 'vitest';
import { STARTER_SCRIPT } from './pythonlab-logic';
import {
  activeTab,
  addTab,
  cleanTitle,
  closeTab,
  hasUnsavedChanges,
  initialState,
  inputsKey,
  isUntouched,
  makeTab,
  MAX_TABS,
  mergeInputs,
  nextTitle,
  parseInputs,
  parseTabs,
  tabsKey,
  updateTab
} from './tabs-logic';

describe('script tabs', () => {
  it('keeps them per workspace and member', () => {
    expect(tabsKey(3, 7)).toBe('pythonlab:3:7');
    expect(inputsKey(3, 7)).toBe('pythonlab:3:7:inputs');
  });

  it('starts with Python 1 holding the starter script', () => {
    const state = initialState();
    expect(state.tabs).toHaveLength(1);
    expect(activeTab(state).title).toBe('Python 1');
    expect(activeTab(state).code).toBe(STARTER_SCRIPT);
    expect(state.formCollapsed).toBe(false);
  });

  it('numbers a new tab with the lowest free number and makes it active', () => {
    expect(nextTitle([{ title: 'Python 1' }, { title: 'Python 3' }])).toBe('Python 2');
    const state = addTab(addTab(initialState()));
    expect(state.tabs.map((tab) => tab.title)).toEqual(['Python 1', 'Python 2', 'Python 3']);
    expect(activeTab(state).title).toBe('Python 3');
  });

  it(`stops at ${MAX_TABS} tabs`, () => {
    let state = initialState();
    for (let i = 0; i < MAX_TABS + 3; i += 1) state = addTab(state);
    expect(state.tabs).toHaveLength(MAX_TABS);
  });

  it('closes a tab and selects the one before it, but never the last tab', () => {
    const three = addTab(addTab(initialState()));
    const [first, second, third] = three.tabs;
    const closed = closeTab({ ...three, activeId: second.id }, second.id);
    expect(closed.tabs.map((tab) => tab.id)).toEqual([first.id, third.id]);
    expect(closed.activeId).toBe(first.id);
    // Closing a tab that isn't active keeps the active one.
    expect(closeTab(three, first.id).activeId).toBe(third.id);
    const one = initialState();
    expect(closeTab(one, one.tabs[0].id)).toBe(one);
  });

  it('updates one tab', () => {
    const state = addTab(initialState());
    const id = state.tabs[0].id;
    const next = updateTab(state, id, { code: 'print(1)' });
    expect(next.tabs[0].code).toBe('print(1)');
    expect(next.tabs[1]).toBe(state.tabs[1]);
  });

  it('cleans a renamed title', () => {
    expect(cleanTitle('  Revenue   by region ', 'Python 1')).toBe('Revenue by region');
    expect(cleanTitle('   ', 'Python 1')).toBe('Python 1');
    expect(cleanTitle('x'.repeat(100), 'Python 1')).toHaveLength(80);
  });

  it('tells an untouched tab and unsaved changes apart', () => {
    expect(isUntouched(makeTab({ title: 'Python 1' }))).toBe(true);
    expect(isUntouched(makeTab({ title: 'Python 1', code: '' }))).toBe(true);
    expect(isUntouched(makeTab({ title: 'Python 1', code: 'x = 1' }))).toBe(false);
    expect(isUntouched(makeTab({ title: 'Saved', scriptId: 4 }))).toBe(false);

    const saved = makeTab({ title: 'Saved', scriptId: 4, scriptVersion: 2, code: 'x = 1', savedCode: 'x = 1' });
    expect(hasUnsavedChanges(saved)).toBe(false);
    expect(hasUnsavedChanges({ ...saved, code: 'x = 2' })).toBe(true);
    // A tab that was never saved has nothing to lose to a script.
    expect(hasUnsavedChanges(makeTab({ title: 'Python 2', code: 'x = 2' }))).toBe(false);
  });
});

describe('stored state', () => {
  it('reads the stored tabs back and drops what is not ours', () => {
    const state = addTab(initialState());
    const raw = JSON.stringify({ ...state, formCollapsed: true });
    expect(parseTabs(raw)).toEqual({ ...state, formCollapsed: true });
    expect(parseTabs(null)).toBeNull();
    expect(parseTabs('not json')).toBeNull();
    expect(parseTabs(JSON.stringify({ tabs: [] }))).toBeNull();
    expect(parseTabs(JSON.stringify({ tabs: [{ id: 'a', title: 'A' }] }))).toBeNull();
    const restored = parseTabs(JSON.stringify({ tabs: [{ id: 'a', title: 'A', code: 'x' }], activeId: 'gone' }));
    expect(restored?.activeId).toBe('a');
    expect(restored?.tabs[0]).toEqual({
      id: 'a',
      title: 'A',
      code: 'x',
      scriptId: null,
      scriptVersion: null,
      savedCode: null,
      environmentId: null,
      lastJobId: null
    });
  });

  it('reads the staged frames back, dropping broken and repeated ones', () => {
    const raw = JSON.stringify([
      {
        alias: 'sales',
        connection_id: 4,
        connection_name: 'demo sales',
        schema: 'main',
        sql: 'SELECT 1',
        columns: ['a']
      },
      { alias: 'sales', connection_id: 4, sql: 'SELECT 2' },
      { alias: 'nosql', connection_id: 4 },
      { alias: 'orders', connection_id: 'x', sql: 'SELECT 3' },
      'junk'
    ]);
    expect(parseInputs(raw)).toEqual([
      {
        alias: 'sales',
        type: 'sql',
        connection_id: 4,
        connection_name: 'demo sales',
        schema: 'main',
        sql: 'SELECT 1',
        row_limit: 10_000,
        columns: ['a']
      }
    ]);
    expect(parseInputs('{')).toEqual([]);
  });

  it("adds a saved script's inputs whose names are free", () => {
    const staged = parseInputs(JSON.stringify([{ alias: 'sales', connection_id: 4, sql: 'SELECT 1' }]));
    const merged = mergeInputs(
      staged,
      [
        { alias: 'sales', type: 'sql', connection_id: 9, sql: 'SELECT 9' },
        { alias: 'orders', type: 'sql', connection_id: 9, schema: null, sql: 'SELECT 2', row_limit: 500 }
      ],
      (id) => (id === 9 ? 'Orders DB' : '')
    );
    expect(merged.map((item) => [item.alias, item.connection_name, item.sql, item.row_limit])).toEqual([
      ['sales', '', 'SELECT 1', 10_000],
      ['orders', 'Orders DB', 'SELECT 2', 500]
    ]);
    expect(mergeInputs(staged, null, () => '')).toEqual(staged);
  });
});
