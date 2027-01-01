import { describe, expect, it } from 'vitest';
import { CATALOG } from './workflow-catalog.fixture';
import { IGraph, makeNode } from './workflow-graph';
import type { IWfEdge, IWfNode, StepConfig } from './workflow-types';
import { issuesByNode, NO_INPUT_OR_OUTPUT, parseJsonField, splitList, validateGraph } from './workflow-validate';

const steps = CATALOG.steps;
const step = (type: string) => steps.find((item) => item.type === type)!;

function node(type: string, id: string, config: StepConfig = {}, name?: string): IWfNode {
  const made = makeNode(step(type), id, { x: 0, y: 0 });
  return { ...made, name: name ?? made.name, config: { ...made.config, ...config } };
}
const link = (source: string, target: string, order = 0): IWfEdge => ({
  id: `${source}-${target}`,
  source,
  target,
  order
});
const messages = (graph: IGraph): string[] => validateGraph(graph, steps).issues.map((issue) => issue.message);

/** API -> Visual Transform -> Email, every field filled. */
const goodGraph = (): IGraph => ({
  nodes: [
    node('api', 'a', { url: 'https://api.company.com/orders' }),
    node('visual_transform', 'v', { expression: 'status = Done' }),
    node('email', 'm', { recipients: 'ops@company.com' })
  ],
  edges: [link('a', 'v'), link('v', 'm')]
});

describe('Validate: the shape of the graph', () => {
  it('needs an input and an output', () => {
    expect(messages({ nodes: [], edges: [] })).toEqual([NO_INPUT_OR_OUTPUT]);
    expect(messages({ nodes: [node('api', 'a', { url: 'https://x.io' })], edges: [] })).toContain(
      'An automation needs at least one input step and one output step'
    );
  });

  it('passes a connected, filled graph', () => {
    const result = validateGraph(goodGraph(), steps);
    expect(result).toEqual({ valid: true, issues: [], warnings: [] });
  });

  it('finds inputs that lead nowhere and outputs nothing reaches', () => {
    const graph = goodGraph();
    graph.nodes.push(node('dataset', 'd', { dataset_id: 4 }, 'Orders'));
    expect(messages(graph)).toContain('Connect every input to an output: Orders leads nowhere');

    const dangling: IGraph = {
      nodes: [...goodGraph().nodes, node('sort', 's', { keys: [{ column: 'id', direction: 'asc' }] }, 'Sort Rows')],
      edges: [...goodGraph().edges, link('a', 's')]
    };
    expect(messages(dangling)).toContain('Connect every step to an output: Sort Rows leads nowhere');
  });

  it('counts the links into each step', () => {
    const graph: IGraph = {
      nodes: [
        node('api', 'a', { url: 'https://x.io' }),
        node('join', 'j', { left_key: 'id', right_key: 'id' }),
        node('email', 'm', { recipients: 'ops@company.com' }),
        node('slack', 's', {}, 'Slack')
      ],
      edges: [link('a', 'j'), link('j', 'm')]
    };
    const found = messages(graph);
    expect(found).toContain('Join needs exactly two incoming links');
    expect(found).toContain('Slack needs an incoming link');
  });

  it('finds loops and links that go the wrong way', () => {
    const graph: IGraph = {
      nodes: [
        node('api', 'a', { url: 'https://x.io' }, 'API'),
        node('filter', 'f', { conditions: [{ field: 'x', op: '=', value: '1' }] }, 'Filter'),
        node('sort', 's', { keys: [{ column: 'x', direction: 'asc' }] }, 'Sort Rows'),
        node('email', 'm', { recipients: 'ops@company.com' }, 'Email')
      ],
      edges: [link('a', 'f'), link('f', 's'), link('s', 'f'), link('s', 'm'), link('m', 'a')]
    };
    const found = messages(graph);
    expect(found).toContain('Nothing can link into an input: Email links to API');
    expect(found.some((text) => text.startsWith('The automation has a loop between'))).toBe(true);
  });

  it('finds a link drawn twice', () => {
    const graph = goodGraph();
    graph.edges.push({ ...link('v', 'm'), id: 'again' });
    expect(messages(graph)).toContain('Visual Transform is linked to Email twice');
  });
});

describe('Validate: step fields', () => {
  it('names a missing required field with its label', () => {
    const graph = goodGraph();
    graph.nodes[0].config.url = '';
    graph.nodes[2].config.recipients = null;
    expect(messages(graph)).toEqual(['API: Endpoint URL is required', 'Email: Recipients is required']);
  });

  it('asks for a secret only until one is saved', () => {
    const graph = goodGraph();
    graph.nodes[0].config.auth_type = 'bearer';
    expect(messages(graph)).toEqual(['API: Bearer Token is required']);
    graph.nodes[0].config.secret_ref = { configured: true };
    expect(messages(graph)).toEqual([]);
  });

  it('checks the API address and its JSON fields', () => {
    const graph = goodGraph();
    Object.assign(graph.nodes[0].config, { url: 'ftp://x', headers: '{"Accept": 1}', query: '[1]' });
    expect(messages(graph)).toEqual([
      'API: Use an https:// address.',
      'API: Header values must be text.',
      'API: Query Parameters (JSON format) must be a JSON object.'
    ]);
    graph.nodes[0].config.headers = '{nope';
    expect(messages(graph)).toContain("API: Request Headers (JSON format) isn't valid JSON.");
  });

  it('checks numbers against their range', () => {
    const graph = goodGraph();
    graph.nodes[0].config.timeout_seconds = 500;
    expect(messages(graph)).toEqual(['API: Request Timeout (Seconds) must be 1 to 120.']);
  });

  it('checks recipients one by one', () => {
    const graph = goodGraph();
    graph.nodes[2].config.recipients = 'ops@company.com, not-an-address';
    expect(messages(graph)).toEqual(["Email: not-an-address isn't an email address."]);
  });

  it('wants a table or a query from a Database step', () => {
    const graph = goodGraph();
    graph.nodes[0] = node('database', 'a', { connection_id: 1, read_mode: 'full' }, 'Orders DB');
    expect(messages(graph)).toEqual(['Orders DB: Pick a table or write a SQL query.']);
    graph.nodes[0].config.read_mode = 'incremental';
    graph.nodes[0].config.table = 'orders';
    expect(messages(graph)).toEqual(['Orders DB: Watermark Column is required']);
  });

  it('checks Filter conditions on the card', () => {
    const graph = goodGraph();
    graph.nodes[1] = node('filter', 'v');
    expect(messages(graph)).toEqual(['Filter: Pick a column for each condition.']);
    graph.nodes[1].config.conditions = [{ field: 'status', op: '=', value: '' }];
    expect(messages(graph)).toEqual(['Filter: Give a value for status.']);
    graph.nodes[1].config.conditions = [{ field: 'status', op: 'is_empty', value: '' }];
    expect(messages(graph)).toEqual([]);
  });

  it('checks the Python script and gives no warning for a good one', () => {
    const graph = goodGraph();
    graph.nodes[1] = node('python', 'v');
    const result = validateGraph(graph, steps);
    expect(result.valid).toBe(true);
    expect(result.warnings).toEqual([]);
    graph.nodes[1].config.script = 'print(1)';
    expect(messages(graph)).toEqual(['Python Script: The script must define transform(input_df).']);
  });

  it('checks the target table of Store to Database', () => {
    const graph = goodGraph();
    graph.nodes[2] = node('store_database', 'm', { connection_id: 2, table: 'analytics.sales_ready' });
    expect(messages(graph)).toEqual([]);
    graph.nodes[2].config.table = 'a.b.c';
    expect(messages(graph)).toEqual(['Store to Database: Write the table as table or schema.table, without quotes.']);
    graph.nodes[2].config.table = 'sales"; drop';
    expect(messages(graph)).toHaveLength(1);
  });

  it('groups the messages by step for the cards', () => {
    const graph = goodGraph();
    graph.nodes[0].config.url = null;
    const found = issuesByNode(validateGraph(graph, steps).issues);
    expect(found.get('a')).toEqual(['API: Endpoint URL is required']);
    expect(found.has('v')).toBe(false);
  });
});

describe('small readers', () => {
  it('splits lists and reads JSON fields', () => {
    expect(splitList('a@x.io, b@x.io;\nc@x.io,')).toEqual(['a@x.io', 'b@x.io', 'c@x.io']);
    expect(splitList(['a', ' b '])).toEqual(['a', 'b']);
    expect(parseJsonField('')).toBeNull();
    expect(parseJsonField('{"a":1}')).toEqual({ a: 1 });
    expect(parseJsonField({ a: 1 })).toEqual({ a: 1 });
    expect(() => parseJsonField('{')).toThrow();
  });
});
