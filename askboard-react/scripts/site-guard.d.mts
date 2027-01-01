/** Types for site-guard.mjs, so the site tests (TypeScript) can import the guard. */

export interface IGuardProblem {
  /** Path from the app's root, with forward slashes. */
  file: string;
  line: number;
  rule: 'dash' | 'studied-name' | 'studied-domain' | 'blocked-name' | 'retired-name';
  text: string;
}

export const SCANNED_DIRS: string[];
export const GENERATED_FILES: string[];
export const NAME_ALLOWED: string[];
export const RETIRED_NAMES: string[];
export const RETIRED_ALLOWED_AFTER: string[];

export function scanText(text: string, file: string): IGuardProblem[];
export function guardedFiles(root?: string): string[];
export function runGuard(root?: string): { files: number; problems: IGuardProblem[] };
