/**
 * What-if parameters (plan 05 4.12, built in plan 13 part E): the rules the editor checks before a save
 * (the server checks them again) and the values a viewer's controls hold.
 *
 * A dashboard keeps its parameters in `settings.parameters`. A chart's calculated field uses one as
 * `{{param.discount}}`; the dashboard's data call sends the viewer's values and the server writes each into the
 * formula as a literal. A value that doesn't fit (out of range, not one of the options) falls back to the
 * default, here and on the server alike.
 */

export type ParamControl = 'slider' | 'dropdown' | 'input';
export type ParamType = 'number' | 'text';
export type ParamValue = number | string;

export interface IParameter {
  key: string;
  label: string;
  control: ParamControl;
  type: ParamType;
  default: ParamValue;
  min?: number;
  max?: number;
  step?: number;
  options?: ParamValue[];
}

export const MAX_PARAMETERS = 20;
export const MAX_OPTIONS = 50;
export const LABEL_MAX = 60;
export const TEXT_MAX = 200;
const KEY = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/;

export const CONTROL_LABELS: Record<ParamControl, string> = {
  slider: 'Slider',
  dropdown: 'Dropdown',
  input: 'Input'
};

function toNumber(value: unknown): number | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value.trim());
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function toText(value: unknown): string | null {
  if (value === null || value === undefined || typeof value === 'object') return null;
  // Square brackets name columns in the formula language; a value never does (as on the server).
  return String(value).replace(/[[\]]/g, '').slice(0, TEXT_MAX);
}

/** The parameters of a document's settings, leaving out anything malformed (never throws). */
export function parametersOf(settings: Record<string, unknown> | null | undefined): IParameter[] {
  const raw = settings?.parameters;
  if (!Array.isArray(raw)) return [];
  const out: IParameter[] = [];
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue;
    const p = item as Record<string, unknown>;
    if (typeof p.key !== 'string' || !KEY.test(p.key)) continue;
    const control = p.control as ParamControl;
    const type = p.type as ParamType;
    if (!(control in CONTROL_LABELS) || (type !== 'number' && type !== 'text')) continue;
    const param: IParameter = {
      key: p.key,
      label: typeof p.label === 'string' && p.label ? p.label : p.key,
      control,
      type,
      default: type === 'number' ? (toNumber(p.default) ?? 0) : (toText(p.default) ?? '')
    };
    for (const side of ['min', 'max', 'step'] as const) {
      const n = toNumber(p[side]);
      if (n !== null) param[side] = n;
    }
    if (Array.isArray(p.options)) param.options = p.options.filter((o): o is ParamValue => typeof o !== 'object');
    out.push(param);
  }
  return out;
}

/** The value as the parameter takes it, or null when it doesn't fit (mirrors the server's check). */
export function fitValue(param: IParameter, value: unknown): ParamValue | null {
  if (param.type === 'number') {
    const n = toNumber(value);
    if (n === null) return null;
    if (param.control === 'dropdown') return (param.options ?? []).some((o) => toNumber(o) === n) ? n : null;
    if (param.min !== undefined && n < param.min) return param.min;
    if (param.max !== undefined && n > param.max) return param.max;
    return n;
  }
  const text = toText(value);
  if (text === null) return null;
  if (param.control === 'dropdown' && !(param.options ?? []).map(String).includes(text)) return null;
  return text;
}

/** Every parameter's current value: the viewer's when it fits, else the default. */
export function paramValues(
  params: IParameter[],
  picked: Record<string, unknown> | undefined
): Record<string, ParamValue> {
  const out: Record<string, ParamValue> = {};
  for (const param of params) {
    const value = picked && param.key in picked ? fitValue(param, picked[param.key]) : null;
    out[param.key] = value ?? param.default;
  }
  return out;
}

/**
 * The page state's what-if values after the viewer sets one: only values that differ from the default are kept,
 * so the address stays short and a dashboard's new default reaches viewers who never moved that control.
 */
export function withParam(
  params: IParameter[],
  picked: Record<string, unknown> | undefined,
  key: string,
  value: unknown
): Record<string, unknown> | undefined {
  const out: Record<string, unknown> = {};
  for (const param of params) {
    const current =
      param.key === key
        ? fitValue(param, value)
        : picked && param.key in picked
          ? fitValue(param, picked[param.key])
          : null;
    if (current !== null && current !== param.default) out[param.key] = current;
  }
  return Object.keys(out).length > 0 ? out : undefined;
}

/** How many controls are away from their default (the badge on "What-if"). */
export function changedCount(params: IParameter[], picked: Record<string, unknown> | undefined): number {
  const values = paramValues(params, picked);
  return params.filter((p) => values[p.key] !== p.default).length;
}

function decimalsOf(n: number | undefined): number {
  if (n === undefined || Number.isInteger(n)) return 0;
  const text = String(n);
  const exp = /e-(\d+)$/.exec(text);
  if (exp) return Number(exp[1]);
  return text.split('.')[1]?.length ?? 0;
}

/**
 * A slider's value on its own grid: a range input steps in floating point (3 × 0.1 can come out as
 * 0.30000000000000004), so the value is rounded to as many decimals as the step and the minimum have.
 */
export function snapToStep(param: IParameter, value: number): number {
  const decimals = Math.min(10, Math.max(decimalsOf(param.step), decimalsOf(param.min)));
  return Number(value.toFixed(decimals));
}

/** `{{param.key}}`, what a calculated field writes to use the parameter. */
export function tokenOf(key: string): string {
  return `{{param.${key}}}`;
}

/** A key from the label: "Discount rate" gives `discount_rate`; taken keys get `_2`, `_3`... */
export function keyFromLabel(label: string, taken: string[]): string {
  let base =
    label
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 36) || 'param';
  if (/^[0-9]/.test(base)) base = `p_${base}`.slice(0, 36);
  const lower = new Set(taken.map((k) => k.toLowerCase()));
  if (!lower.has(base)) return base;
  for (let n = 2; ; n++) if (!lower.has(`${base}_${n}`)) return `${base}_${n}`;
}

/** "+ Add parameter": a 0 to 100 slider with the next free name. */
export function newParameter(existing: IParameter[]): IParameter {
  const taken = existing.map((p) => p.key);
  let n = existing.length + 1;
  while (taken.some((k) => k.toLowerCase() === `parameter_${n}`)) n++;
  const label = `Parameter ${n}`;
  return {
    key: keyFromLabel(label, taken),
    label,
    control: 'slider',
    type: 'number',
    default: 0,
    min: 0,
    max: 100,
    step: 1
  };
}

/** A parameter after its control changes: what the new control needs is filled in, what it can't use goes. */
export function withControl(param: IParameter, control: ParamControl): IParameter {
  const base: IParameter = { key: param.key, label: param.label, control, type: param.type, default: param.default };
  if (control === 'slider') {
    const min = param.min ?? 0;
    const max = param.max !== undefined && param.max > min ? param.max : min + 100;
    const value = toNumber(param.default) ?? min;
    return { ...base, type: 'number', default: Math.min(Math.max(value, min), max), min, max, step: param.step ?? 1 };
  }
  if (control === 'dropdown') {
    const options = param.options && param.options.length > 0 ? param.options : [param.default];
    return { ...base, options, default: options.includes(param.default) ? param.default : options[0] };
  }
  return param.type === 'number' ? { ...base, min: param.min, max: param.max } : base;
}

/** A parameter after its type changes (a slider stays a number, so it becomes an input). */
export function withType(param: IParameter, type: ParamType): IParameter {
  if (type === param.type) return param;
  if (type === 'text') {
    const control = param.control === 'slider' ? 'input' : param.control;
    const options = param.options?.map(String);
    return {
      key: param.key,
      label: param.label,
      control,
      type,
      default: String(param.default),
      ...(options ? { options } : {})
    };
  }
  const options = param.options?.map((o) => toNumber(o)).filter((o): o is number => o !== null);
  return {
    key: param.key,
    label: param.label,
    control: param.control,
    type,
    default: toNumber(param.default) ?? 0,
    ...(options ? { options } : {})
  };
}

/** Dropdown options typed one per line. */
export function optionsFromText(text: string, type: ParamType): ParamValue[] {
  const lines = text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
  const values: ParamValue[] =
    type === 'number' ? lines.map((line) => toNumber(line)).filter((n): n is number => n !== null) : lines;
  return [...new Set(values)].slice(0, MAX_OPTIONS);
}

/** Field -> message for a parameter, the same rules the server checks on save (empty: it can be saved). */
export function parameterErrors(param: IParameter, others: IParameter[]): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!KEY.test(param.key)) errors.key = 'Use letters, digits and _ for the key, starting with a letter (up to 40).';
  else if (others.some((o) => o.key.toLowerCase() === param.key.toLowerCase()))
    errors.key = `Another parameter is already called "${param.key}".`;
  if (!param.label.trim() || param.label.length > LABEL_MAX)
    errors.label = `Give the parameter a label (up to ${LABEL_MAX} characters).`;
  if (param.control === 'slider') {
    if (param.type !== 'number') errors.type = 'A slider needs a number parameter.';
    if (param.min === undefined || param.max === undefined || param.min >= param.max)
      errors.max = 'The maximum must be more than the minimum.';
    else if (param.step === undefined || param.step <= 0 || param.step > param.max - param.min)
      errors.step = 'The step must be more than 0 and fit between min and max.';
  } else if (param.control === 'dropdown') {
    if (!param.options || param.options.length === 0 || param.options.length > MAX_OPTIONS)
      errors.options = `Give the dropdown 1 to ${MAX_OPTIONS} options.`;
  } else if (param.type === 'number' && param.min !== undefined && param.max !== undefined && param.min > param.max) {
    errors.max = 'The maximum must be at least the minimum.';
  }
  if (!errors.options && !errors.max && fitValue(param, param.default) === null)
    errors.default = 'Give a default that fits the parameter.';
  return errors;
}

/**
 * The editor's own copy of `settings.parameters`, exactly as typed (`parametersOf` tidies broken ones away,
 * which would hide what the editor has to point out).
 */
export function editorParameters(settings: Record<string, unknown>): IParameter[] {
  const raw = settings.parameters;
  return Array.isArray(raw) ? raw.filter((p): p is IParameter => !!p && typeof p === 'object') : [];
}

/** Whether any parameter breaks a rule (the editor won't save until it's fixed). */
export function parametersHaveErrors(params: IParameter[]): boolean {
  return params.some(
    (param, index) =>
      Object.keys(
        parameterErrors(
          param,
          params.filter((_, i) => i !== index)
        )
      ).length > 0
  );
}

/** A value as the control shows it: numbers in the workspace's locale. */
export function formatParam(param: IParameter, value: ParamValue, locale?: string): string {
  if (param.type === 'number' && typeof value === 'number')
    return value.toLocaleString(locale, { maximumFractionDigits: 6 });
  return String(value);
}
