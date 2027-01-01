/*
 * The shape of one example chart on the site's example boards: the question, the SQL it became, and the rows
 * it returned. The numbers are made up (each board says "Example data").
 */

export type PreviewChartKind = 'bar' | 'line';

export interface IPreviewPoint {
  label: string;
  value: number;
}

export interface IPreviewExample {
  kind: PreviewChartKind;
  /** the short label on the question chip */
  chip: string;
  /** the question, as a visitor would type it */
  question: string;
  sql: string;
  /** the chart's heading */
  title: string;
  points: IPreviewPoint[];
  /** how a value reads in the tooltip, the legend and the screen-reader summary */
  format: (value: number) => string;
  /** the y axis's top and its gridlines, when the chart's built-in scale doesn't fit the numbers */
  scale?: { max: number; ticks: number[] };
}
