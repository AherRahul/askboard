/**
 * The ask bar's typing: types each question in turn, holds it, clears it and moves on. Shared by the home
 * hero's board, the feature stages and the solutions hero, which light up their answers in step with it.
 */
import { useEffect, useState } from 'react';

/** True when the visitor asked for less motion (read once; the bar then shows each question whole). */
function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const query = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    if (!query) return;
    setReduced(query.matches);
    const onChange = (): void => setReduced(query.matches);
    query.addEventListener?.('change', onChange);
    return () => query.removeEventListener?.('change', onChange);
  }, []);
  return reduced;
}

/**
 * The typed text and the index of the question being typed. Types a question, holds it, clears it and moves
 * on; with reduced motion it shows each question whole and moves on more slowly.
 */
export function useTypedQuestions(
  questions: string[],
  { typeMs = 38, holdMs = 2600 }: { typeMs?: number; holdMs?: number } = {}
): { index: number; text: string; done: boolean } {
  const reduced = useReducedMotion();
  const [index, setIndex] = useState(0);
  const [length, setLength] = useState(0);
  const question = questions[index] ?? '';

  useEffect(() => {
    if (reduced) {
      setLength(question.length);
      const next = window.setTimeout(() => setIndex((i) => (i + 1) % questions.length), holdMs + 2000);
      return () => window.clearTimeout(next);
    }
    if (length < question.length) {
      const tick = window.setTimeout(() => setLength((n) => n + 1), typeMs);
      return () => window.clearTimeout(tick);
    }
    const next = window.setTimeout(() => {
      setLength(0);
      setIndex((i) => (i + 1) % questions.length);
    }, holdMs);
    return () => window.clearTimeout(next);
  }, [reduced, length, question, questions.length, typeMs, holdMs]);

  return { index, text: question.slice(0, length), done: length >= question.length };
}
