/**
 * Validate in the browser (plan 10, 4.15 and 3.28): the same rules and the same sentences as the server's validation
 * service, so the toast after "Validate" reads the same whichever side found the problem. The graph rules come first
 * (the missing input or output issue leads), then each step's settings in canvas order.
 *
 * What only the server can check (the SQL checker, connections and datasets the person may use, uploaded files, the
 * Visual Transform expression) is asked of `POST /workflows/validate` once these pass.
 */
import type { IGraph } from './workflow-graph';
import { isShown } from './workflow-forms';
import type { ICatalogField, ICatalogStep, IIssue, IValidation, IWfNode, StepConfig } from './workflow-types';

export const NO_INPUT_OR_OUTPUT = 'An automation needs at least one input step and one output step';
export const LEADS_NOWHERE = 'Connect every input to an output: {node} leads nowhere';
export const STEP_LEADS_NOWHERE = 'Connect every step to an output: {node} leads nowhere';
export const NOT_REACHED = 'Connect {node} to an input: nothing reaches it';
export const INTO_INPUT = 'Nothing can link into an input: {a} links to {b}';
export const OUT_OF_OUTPUT = "An output can't link onward: {a} links to {b}";
export const LOOP = 'The automation has a loop between {a} and {b}';
export const DUPLICATE_LINK = '{a} is linked to {b} twice';
export const JOIN_LINKS = '{node} needs exactly two incoming links';
export const ONE_LINK = '{node} needs exactly one incoming link';
export const OUTPUT_LINK = '{node} needs an incoming link';
export const REQUIRED = '{node}: {field} is required';
export const INVALID = '{node}: {problem}';
export const VALID = 'Automation is valid';

const EMAIL_RE = /^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$/;
const PHONE_RE = /^\+[1-9]\d{6,14}$/;
const CHANNEL_RE = /^(#[\w.-]{1,80}|[CGDU][A-Z0-9]{6,})$/;
/** A schema or table name part: 1 to 63 characters, no quotes, semicolons, backslashes or control characters. */
const tablePartOk = (part: string): boolean =>
  part.length >= 1 && part.length <= 63 && ![...part].some((ch) => '"\'`;\\'.includes(ch) || ch.charCodeAt(0) < 32);
const MAX_EMAILS = 50;
const MAX_PHONES = 20;
const MAX_CHANNELS = 20;

const FILTER_OPS = [
  '=',
  '!=',
  '>',
  '>=',
  '<',
  '<=',
  'contains',
  'starts_with',
  'is_empty',
  'is_not_empty',
  'in_last_days'
];
const NO_VALUE_OPS = ['is_empty', 'is_not_empty'];
const AGG_FUNCTIONS = ['sum', 'avg', 'min', 'max', 'count', 'count_distinct'];

const fill = (text: string, values: Record<string, string>): string =>
  text.replace(/\{(\w+)\}/g, (whole, key: string) => values[key] ?? whole);

/** Empty as the server reads it: null, blank text, an empty list or object. */
export function isEmpty(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  if (typeof value === 'string') return !value.trim();
  if (Array.isArray(value)) return value.length === 0;
  if (typeof value === 'object') return Object.keys(value).length === 0;
  return false;
}

/** "a@x.com, b@x.com" or a list, as separate trimmed items. */
export function splitList(value: unknown): string[] {
  const items = Array.isArray(value) ? value.map(String) : String(value ?? '').split(/[,;\n]/);
  return items.map((item) => item.trim()).filter(Boolean);
}

/** A JSON field as stored: text the person typed, or already an object. Empty text is null; bad JSON throws. */
export function parseJsonField(value: unknown): unknown {
  if (value === null || value === undefined || typeof value === 'object') return value ?? null;
  const text = String(value).trim();
  return text ? JSON.parse(text) : null;
}

class Checker {
  readonly issues: IIssue[] = [];
  readonly warnings: IIssue[] = [];

  constructor(
    private readonly graph: IGraph,
    private readonly steps: Map<string, ICatalogStep>
  ) {}

  private issue(nodeId: string | null, field: string | null, code: string, message: string): void {
    this.issues.push({ node_id: nodeId, field, code, message });
  }

  private name(id: string): string {
    return this.graph.nodes.find((node) => node.id === id)?.name ?? id;
  }

  private incoming(id: string): number {
    return this.graph.edges.filter((edge) => edge.target === id).length;
  }

  private reachable(starts: string[]): Set<string> {
    const seen = new Set<string>();
    const todo = [...starts];
    while (todo.length) {
      const current = todo.pop()!;
      if (seen.has(current)) continue;
      seen.add(current);
      for (const edge of this.graph.edges) if (edge.source === current) todo.push(edge.target);
    }
    return seen;
  }

  /** Two neighbouring steps on a loop, or null. */
  private loop(): [string, string] | null {
    const state = new Map<string, number>();
    const visit = (id: string): [string, string] | null => {
      state.set(id, 1);
      for (const edge of this.graph.edges) {
        if (edge.source !== id) continue;
        if (state.get(edge.target) === 1) return [id, edge.target];
        if (!state.has(edge.target)) {
          const found = visit(edge.target);
          if (found) return found;
        }
      }
      state.set(id, 2);
      return null;
    };
    for (const node of this.graph.nodes) {
      if (state.has(node.id)) continue;
      const found = visit(node.id);
      if (found) return found;
    }
    return null;
  }

  graphRules(): void {
    const { nodes, edges } = this.graph;
    const inputs = nodes.filter((node) => node.layer === 'input');
    const outputs = nodes.filter((node) => node.layer === 'output');
    if (!inputs.length || !outputs.length) this.issue(null, null, 'NO_INPUT_OR_OUTPUT', NO_INPUT_OR_OUTPUT);

    const pairs = new Set<string>();
    for (const edge of edges) {
      const source = nodes.find((node) => node.id === edge.source);
      const target = nodes.find((node) => node.id === edge.target);
      if (!source || !target) continue;
      const names = { a: source.name, b: target.name };
      if (edge.source === edge.target) {
        this.issue(edge.source, null, 'LOOP', fill(LOOP, names));
        continue;
      }
      if (target.layer === 'input') this.issue(target.id, null, 'BAD_LINK', fill(INTO_INPUT, names));
      else if (source.layer === 'output') this.issue(source.id, null, 'BAD_LINK', fill(OUT_OF_OUTPUT, names));
      const pair = `${edge.source}>${edge.target}`;
      if (pairs.has(pair)) this.issue(target.id, null, 'DUPLICATE_LINK', fill(DUPLICATE_LINK, names));
      pairs.add(pair);
    }

    const loop = this.loop();
    if (loop && loop[0] !== loop[1])
      this.issue(loop[1], null, 'LOOP', fill(LOOP, { a: this.name(loop[0]), b: this.name(loop[1]) }));

    for (const node of nodes) {
      const count = this.incoming(node.id);
      if (node.type === 'join' && count !== 2)
        this.issue(node.id, null, 'LINK_COUNT', fill(JOIN_LINKS, { node: node.name }));
      else if (node.layer === 'processing' && node.type !== 'join' && count !== 1)
        this.issue(node.id, null, 'LINK_COUNT', fill(ONE_LINK, { node: node.name }));
      else if (node.layer === 'output' && count < 1)
        this.issue(node.id, null, 'LINK_COUNT', fill(OUTPUT_LINK, { node: node.name }));
    }

    if (inputs.length && outputs.length) {
      const outputIds = new Set(outputs.map((node) => node.id));
      const leadsOut = (id: string): boolean => [...this.reachable([id])].some((item) => outputIds.has(item));
      for (const node of inputs)
        if (!leadsOut(node.id)) this.issue(node.id, null, 'LEADS_NOWHERE', fill(LEADS_NOWHERE, { node: node.name }));
      const reached = this.reachable(inputs.map((node) => node.id));
      for (const node of outputs)
        if (!reached.has(node.id) && this.incoming(node.id) >= 1)
          this.issue(node.id, null, 'NOT_REACHED', fill(NOT_REACHED, { node: node.name }));
      for (const node of nodes.filter((item) => item.layer === 'processing'))
        if (!leadsOut(node.id) && this.incoming(node.id) >= 1)
          this.issue(node.id, null, 'LEADS_NOWHERE', fill(STEP_LEADS_NOWHERE, { node: node.name }));
    }
  }

  private required(node: IWfNode, field: ICatalogField): void {
    this.issue(node.id, field.key, 'FIELD_REQUIRED', fill(REQUIRED, { node: node.name, field: field.label }));
  }

  private invalid(node: IWfNode, field: string | null, problem: string, code = 'FIELD_INVALID'): void {
    this.issue(node.id, field, code, fill(INVALID, { node: node.name, problem }));
  }

  private common(node: IWfNode, step: ICatalogStep, config: StepConfig): void {
    for (const field of step.fields) {
      const value = config[field.key];
      if (!isShown(field, config) || isEmpty(value)) continue;
      if (field.kind === 'number') {
        const number = Number(value);
        if (!Number.isInteger(number)) {
          this.invalid(node, field.key, `${field.label} must be a whole number.`);
          continue;
        }
        const low = field.min;
        const high = field.max;
        if ((low !== undefined && number < low) || (high !== undefined && number > high)) {
          const span = high !== undefined ? `${low} to ${high}` : `at least ${low}`;
          this.invalid(node, field.key, `${field.label} must be ${span}.`);
        }
      } else if (field.kind === 'select' && field.options.length) {
        if (!field.options.some((option) => option.value === value))
          this.invalid(node, field.key, `Pick one of the ${field.label} options.`);
      }
    }
  }

  stepRules(): void {
    for (const node of this.graph.nodes) {
      const step = this.steps.get(node.type);
      if (!step) continue;
      const config = node.config ?? {};
      for (const field of step.fields) {
        if (!isShown(field, config) || !field.required) continue;
        if (field.kind === 'secret') {
          const ref = config.secret_ref as { configured?: boolean } | null | undefined;
          if (isEmpty(config[field.key]) && !ref?.configured) this.required(node, field);
          continue;
        }
        if (isEmpty(config[field.key]) && !(node.type === 'database' && field.key === 'sql'))
          this.required(node, field);
      }
      this.common(node, step, config);
      this.typeRules(node, config);
    }
  }

  private typeRules(node: IWfNode, config: StepConfig): void {
    switch (node.type) {
      case 'api':
        return this.api(node, config);
      case 'database':
        if (isEmpty(config.sql) && isEmpty(config.table))
          this.invalid(node, 'table', 'Pick a table or write a SQL query.', 'FIELD_REQUIRED');
        return;
      case 'python':
        return this.python(node, config);
      case 'filter':
        return this.filter(node, config);
      case 'aggregate':
        return this.aggregate(node, config);
      case 'field_mapper': {
        const fields = Array.isArray(config.fields) ? (config.fields as Record<string, unknown>[]) : [];
        if (fields.length && fields.every((field) => field && field.keep === false))
          this.invalid(node, 'fields', 'Keep at least one column.');
        return;
      }
      case 'sort': {
        const keys = (Array.isArray(config.keys) ? config.keys : []) as Record<string, unknown>[];
        if (keys.some((key) => isEmpty(key?.column)))
          this.invalid(node, 'keys', 'Pick a column for each sort key.', 'FIELD_REQUIRED');
        return;
      }
      case 'email':
        return this.list(
          node,
          'recipients',
          EMAIL_RE,
          MAX_EMAILS,
          (bad) => `${bad} isn't an email address.`,
          (max) => `Send to at most ${max} addresses.`
        );
      case 'slack':
        return this.list(
          node,
          'channel',
          CHANNEL_RE,
          MAX_CHANNELS,
          (bad) => `${bad} isn't a channel (#name or C0123) or a user (U0123).`,
          (max) => `Post to at most ${max} channels.`
        );
      case 'whatsapp':
        return this.list(
          node,
          'phones',
          PHONE_RE,
          MAX_PHONES,
          (bad) => `${bad} isn't a phone number in international format (+14155550123).`,
          (max) => `Send to at most ${max} numbers.`,
          (item) => item.replace(/[\s\-()]/g, '')
        );
      case 'store_database': {
        const table = String(config.table ?? '').trim();
        if (!table) return;
        const parts = table.split('.').map((part) => part.trim());
        const schema = parts.length > 1 ? parts.slice(0, -1).join('.') : null;
        const checked = [schema, parts[parts.length - 1]].filter((part): part is string => part !== null);
        if (!checked.every(tablePartOk) || (schema !== null && schema.includes('.')))
          this.invalid(node, 'table', 'Write the table as table or schema.table, without quotes.');
        return;
      }
    }
  }

  private api(node: IWfNode, config: StepConfig): void {
    const url = String(config.url ?? '').trim();
    if (url) {
      let ok = false;
      try {
        const parsed = new URL(url);
        ok = (parsed.protocol === 'https:' || parsed.protocol === 'http:') && Boolean(parsed.hostname);
      } catch {
        ok = false;
      }
      if (!ok) this.invalid(node, 'url', 'Use an https:// address.');
    }
    const labels: Record<string, string> = {
      headers: 'Request Headers (JSON format)',
      query: 'Query Parameters (JSON format)',
      body: 'Request Body (JSON format)'
    };
    for (const [key, wantObject] of [
      ['headers', true],
      ['query', true],
      ['body', false]
    ] as const) {
      let value: unknown;
      try {
        value = parseJsonField(config[key]);
      } catch {
        this.invalid(node, key, `${labels[key]} isn't valid JSON.`);
        continue;
      }
      const isObject = typeof value === 'object' && value !== null && !Array.isArray(value);
      if (wantObject && value !== null && !isObject) this.invalid(node, key, `${labels[key]} must be a JSON object.`);
      if (key === 'headers' && isObject && !Object.values(value as object).every((item) => typeof item === 'string'))
        this.invalid(node, key, 'Header values must be text.');
    }
  }

  private python(node: IWfNode, config: StepConfig): void {
    const script = String(config.script ?? '');
    if (script.trim() && !/^def\s+transform\s*\(/m.test(script)) {
      this.invalid(node, 'script', 'The script must define transform(input_df).');
    }
  }

  private filter(node: IWfNode, config: StepConfig): void {
    const conditions = (Array.isArray(config.conditions) ? config.conditions : []) as Record<string, unknown>[];
    for (const item of conditions) {
      if (!item || isEmpty(item.field))
        return this.invalid(node, 'conditions', 'Pick a column for each condition.', 'FIELD_REQUIRED');
      const op = String(item.op ?? '');
      if (!FILTER_OPS.includes(op)) return this.invalid(node, 'conditions', 'Pick an operator for each condition.');
      if (!NO_VALUE_OPS.includes(op) && isEmpty(item.value))
        return this.invalid(node, 'conditions', `Give a value for ${String(item.field)}.`, 'FIELD_REQUIRED');
      if (op === 'in_last_days' && !/^\d+$/.test(String(item.value).trim()))
        return this.invalid(node, 'conditions', 'The number of days must be a whole number.');
    }
  }

  private aggregate(node: IWfNode, config: StepConfig): void {
    const metrics = (Array.isArray(config.metrics) ? config.metrics : []) as Record<string, unknown>[];
    const names = new Set<string>();
    for (const metric of metrics) {
      if (!metric || !AGG_FUNCTIONS.includes(String(metric.fn)))
        return this.invalid(node, 'metrics', 'Pick a function for each metric.');
      if (metric.fn !== 'count' && isEmpty(metric.column))
        return this.invalid(node, 'metrics', 'Pick a column for each metric.', 'FIELD_REQUIRED');
      const name = String(metric.as ?? '')
        .trim()
        .toLowerCase();
      if (name && names.has(name)) return this.invalid(node, 'metrics', `Two metrics are called ${String(metric.as)}.`);
      names.add(name);
    }
  }

  private list(
    node: IWfNode,
    key: string,
    pattern: RegExp,
    max: number,
    badText: (bad: string) => string,
    maxText: (max: number) => string,
    clean: (item: string) => string = (item) => item
  ): void {
    const found = splitList(node.config[key]);
    const bad = found.find((item) => !pattern.test(clean(item)));
    if (bad !== undefined) this.invalid(node, key, badText(bad));
    else if (found.length > max) this.invalid(node, key, maxText(max));
  }
}

/** The browser's Validate: issues block publishing and running; warnings don't. */
export function validateGraph(graph: IGraph, steps: ICatalogStep[]): IValidation {
  const checker = new Checker(graph, new Map(steps.map((step) => [step.type, step])));
  checker.graphRules();
  checker.stepRules();
  return { valid: checker.issues.length === 0, issues: checker.issues, warnings: checker.warnings };
}

/** The messages per step, for the red border and the red dot's tooltip (3.28). */
export function issuesByNode(issues: IIssue[]): Map<string, string[]> {
  const found = new Map<string, string[]>();
  for (const issue of issues) {
    if (!issue.node_id) continue;
    found.set(issue.node_id, [...(found.get(issue.node_id) ?? []), issue.message]);
  }
  return found;
}
