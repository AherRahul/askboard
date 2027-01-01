import { describe, expect, it } from 'vitest';
import {
  changedCount,
  editorParameters,
  fitValue,
  IParameter,
  keyFromLabel,
  newParameter,
  optionsFromText,
  parameterErrors,
  parametersHaveErrors,
  parametersOf,
  paramValues,
  snapToStep,
  tokenOf,
  withControl,
  withParam,
  withType
} from './what-if-logic';

const DISCOUNT: IParameter = {
  key: 'discount',
  label: 'Discount',
  control: 'slider',
  type: 'number',
  default: 0.1,
  min: 0,
  max: 0.5,
  step: 0.05
};
const REGION: IParameter = {
  key: 'region',
  label: 'Region',
  control: 'dropdown',
  type: 'text',
  default: 'Europe',
  options: ['Europe', 'Asia']
};

describe('what-if parameters', () => {
  it('reads the stored definitions and skips broken ones', () => {
    const settings = { parameters: [DISCOUNT, { key: '9x', label: 'Bad' }, { ...REGION }, 'nope'] };
    expect(parametersOf(settings).map((p) => p.key)).toEqual(['discount', 'region']);
    expect(parametersOf({})).toEqual([]);
  });

  it('keeps slider values on the step grid', () => {
    expect(snapToStep(DISCOUNT, 0.1 + 0.1 + 0.1)).toBe(0.3);
    expect(snapToStep({ ...DISCOUNT, step: 1, min: 0 }, 41.99999999)).toBe(42);
    expect(snapToStep({ ...DISCOUNT, step: 0.25, min: 0.5 }, 0.7500000001)).toBe(0.75);
    expect(snapToStep({ ...DISCOUNT, step: 1e-7 }, 0.12345678912)).toBe(0.1234568);
  });

  it('fits values the way the server does', () => {
    expect(fitValue(DISCOUNT, '0.2')).toBe(0.2);
    expect(fitValue(DISCOUNT, 9)).toBe(0.5);
    expect(fitValue(DISCOUNT, -1)).toBe(0);
    expect(fitValue(DISCOUNT, 'lots')).toBeNull();
    expect(fitValue(REGION, 'Asia')).toBe('Asia');
    expect(fitValue(REGION, 'Mars')).toBeNull();
    expect(fitValue({ ...REGION, control: 'input' }, 'O[x]')).toBe('Ox');
  });

  it('keeps only values away from the default', () => {
    const params = [DISCOUNT, REGION];
    expect(paramValues(params, undefined)).toEqual({ discount: 0.1, region: 'Europe' });
    const moved = withParam(params, undefined, 'discount', 0.3);
    expect(moved).toEqual({ discount: 0.3 });
    expect(changedCount(params, moved)).toBe(1);
    expect(withParam(params, moved, 'discount', 0.1)).toBeUndefined();
    expect(withParam(params, moved, 'region', 'Mars')).toEqual({ discount: 0.3 });
  });

  it('names new parameters and keys', () => {
    expect(keyFromLabel('Discount rate %', [])).toBe('discount_rate');
    expect(keyFromLabel('Discount', ['discount', 'Discount_2'])).toBe('discount_3');
    expect(keyFromLabel('2026 target', [])).toBe('p_2026_target');
    expect(keyFromLabel('***', [])).toBe('param');
    const first = newParameter([]);
    expect(first).toMatchObject({ key: 'parameter_1', label: 'Parameter 1', control: 'slider', default: 0 });
    expect(newParameter([first]).key).toBe('parameter_2');
    expect(tokenOf('discount')).toBe('{{param.discount}}');
  });

  it('changes control and type without leaving bad fields behind', () => {
    const dropdown = withControl(DISCOUNT, 'dropdown');
    expect(dropdown.options).toEqual([0.1]);
    expect(dropdown.min).toBeUndefined();
    const slider = withControl({ ...REGION, type: 'number', default: 7, options: [7] }, 'slider');
    expect(slider).toMatchObject({ type: 'number', min: 0, max: 100, step: 1, default: 7 });
    expect(withType(DISCOUNT, 'text')).toMatchObject({ control: 'input', type: 'text', default: '0.1' });
    expect(withType({ ...REGION, options: ['1', 'x'] }, 'number').options).toEqual([1]);
    expect(optionsFromText(' a \n\nb\na', 'text')).toEqual(['a', 'b']);
    expect(optionsFromText('1\nx\n2', 'number')).toEqual([1, 2]);
  });

  it('checks the same rules as the server', () => {
    expect(parameterErrors(DISCOUNT, [REGION])).toEqual({});
    expect(parameterErrors({ ...DISCOUNT, key: 'Region' }, [REGION]).key).toMatch(/already called/);
    expect(parameterErrors({ ...DISCOUNT, max: 0 }, []).max).toMatch(/more than the minimum/);
    expect(parameterErrors({ ...DISCOUNT, step: 2 }, []).step).toBeDefined();
    expect(parameterErrors({ ...DISCOUNT, type: 'text' }, []).type).toMatch(/needs a number/);
    expect(parameterErrors({ ...REGION, options: [] }, []).options).toBeDefined();
    expect(parameterErrors({ ...REGION, default: 'Mars' }, []).default).toBeDefined();
    expect(parameterErrors({ ...REGION, label: ' ' }, []).label).toBeDefined();
    expect(parametersHaveErrors([DISCOUNT, REGION])).toBe(false);
    expect(parametersHaveErrors([DISCOUNT, { ...DISCOUNT }])).toBe(true);
  });

  it('gives the editor the definitions as typed', () => {
    const typed = { ...REGION, label: '' };
    expect(editorParameters({ parameters: [typed, null] })).toEqual([typed]);
    expect(parametersOf({ parameters: [typed] })[0].label).toBe('region');
    expect(editorParameters({})).toEqual([]);
  });
});
