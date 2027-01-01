/**
 * The ECharts modules the drawn types need, registered once. The SVG renderer keeps text crisp and the
 * bundle carries no canvas renderer. Everything that talks to ECharts imports it from here, so the
 * registration always runs first.
 */
import { BarChart, CustomChart, GaugeChart, LineChart, MapChart, PieChart, ScatterChart } from 'echarts/charts';
import {
  CalendarComponent,
  GraphicComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  VisualMapComponent
} from 'echarts/components';
import { ChordChart, HeatmapChart, LinesChart, ParallelChart } from 'echarts/charts';
import { GeoComponent, ParallelComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { SVGRenderer } from 'echarts/renderers';

echarts.use([
  BarChart,
  CustomChart,
  GaugeChart,
  LineChart,
  MapChart,
  PieChart,
  ScatterChart,
  CalendarComponent,
  GraphicComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  VisualMapComponent,
  SVGRenderer
]);

// Chord, Parallel coordinates and the point maps (a heat layer and flow lines over the geo component).
// Registering a module twice is harmless, so this list stands on its own.
echarts.use([ChordChart, HeatmapChart, LinesChart, ParallelChart, GeoComponent, ParallelComponent]);

export { echarts };
export type EChart = echarts.ECharts;
