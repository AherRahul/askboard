/**
 * What the Python editor's autocomplete reads (plan 11, 3.9): the staged frames with their columns. The page sets
 * it; the lazily loaded editor reads it when Monaco asks. A plain module, so importing it doesn't pull in Monaco.
 */

export interface ICompletionFrame {
  alias: string;
  connection: string;
  columns: string[];
}

let frames: ICompletionFrame[] = [];

export function setCompletionFrames(next: ICompletionFrame[]): void {
  frames = next;
}

export function completionFrames(): ICompletionFrame[] {
  return frames;
}
