/**
 * What autocomplete can offer (plan 02, 3.4): the schema browser's tables and the columns loaded so
 * far. The page sets it; the editor's one completion provider reads it. Kept apart from the editor so
 * the page can fill it without loading Monaco.
 */

export interface ICompletionColumn {
  name: string;
  type: string;
}

export interface ICompletionSource {
  /** Tables of the selected schema. */
  tables: () => { name: string; type: string }[];
  /** Columns already loaded, by table. */
  loaded: () => { table: string; columns: ICompletionColumn[] }[];
  /** A table's columns, loading them when needed; [] for a table the schema doesn't have. */
  columnsOf: (table: string) => Promise<ICompletionColumn[]>;
}

let source: ICompletionSource | null = null;

export function setCompletionSource(next: ICompletionSource | null): void {
  source = next;
}

export function completionSource(): ICompletionSource | null {
  return source;
}
