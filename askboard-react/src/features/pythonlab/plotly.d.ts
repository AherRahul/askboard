/**
 * plotly.js-dist-min ships no types. The Python editor only calls newPlot and purge (plotly-view.tsx), so the module is
 * declared loosely here instead of adding @types/plotly.js.
 */
declare module 'plotly.js-dist-min' {
  const Plotly: {
    newPlot: (root: HTMLElement, data: unknown[], layout?: unknown, config?: unknown) => Promise<unknown>;
    purge: (root: HTMLElement) => void;
  };
  export default Plotly;
}
