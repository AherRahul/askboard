/** The world-atlas TopoJSON files are plain JSON; this says what the Filled map reads from them. */
declare module 'world-atlas/countries-110m.json' {
  import type { Topology } from 'topojson-specification';

  const topology: Topology;
  export default topology;
}
