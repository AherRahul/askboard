/**
 * Filtering for the searchable pickers (shared/ui/search-select.tsx): which options match what was typed, best
 * match first. Kept apart from the component so it can be tested.
 */

/** One choice of a searchable picker. */
export interface ISearchOption {
  value: string;
  /** What the list and the closed field show ("EUR (€ - Euro)"). */
  label: string;
  /** Extra words that find the option without being shown (a currency's name and symbol). */
  keywords?: string;
  /** Grey text at the right of the row. */
  hint?: string;
  disabled?: boolean;
}

/** Lower case without accents, so "zloty" finds "Złoty" and "real" finds "Réal". */
export function foldText(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ł/g, 'l')
    .replace(/Ł/g, 'L')
    .toLowerCase();
}

/** Words are split at spaces and punctuation, but a symbol ("$", "€") stays a word of its own. */
const WORD_BREAK = /[\s()[\],./:;'"-]+/;

function wordsOf(text: string): string[] {
  return foldText(text).split(WORD_BREAK).filter(Boolean);
}

/**
 * The options where every word typed starts a word of the value, label, hint or keywords, in any order ("us dollar"
 * finds USD, not the Australian dollar). Best first: the exact value ("eur" finds EUR first), then values that start
 * with the text, then the rest; ties keep the list's order. Empty text keeps the whole list.
 */
export function searchOptions<T extends ISearchOption>(options: T[], query: string): T[] {
  const typed = wordsOf(query);
  if (typed.length === 0) return options;
  const text = typed.join(' ');
  const scored: { option: T; rank: number; index: number }[] = [];
  options.forEach((option, index) => {
    const words = wordsOf(`${option.value} ${option.label} ${option.hint ?? ''} ${option.keywords ?? ''}`);
    if (!typed.every((part) => words.some((word) => word.startsWith(part)))) return;
    const value = foldText(option.value);
    const rank = value === text ? 0 : value.startsWith(text) ? 1 : 2;
    scored.push({ option, rank, index });
  });
  return scored.sort((a, b) => a.rank - b.rank || a.index - b.index).map((entry) => entry.option);
}
