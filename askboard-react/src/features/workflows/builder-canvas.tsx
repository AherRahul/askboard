/**
 * The canvas (plan 10, 3.22): React Flow over a faint dot grid, the three layer bands drawn under the steps, the
 * empty-state card with "Start from a template", dashed links with arrows (moving while a run is active), the zoom bar at
 * the bottom left and the minimap at the bottom right.
 *
 * The graph lives in the builder's store, not in React Flow: React Flow reports drags, sizes and new links, and the
 * store decides. React Flow's own key handling is switched off (it listens on the window and would take Space and
 * Backspace from the Monaco editors); the builder page handles Delete, undo and the arrow keys itself.
 */
import {
  Background,
  BackgroundVariant,
  type Connection,
  type Edge,
  MarkerType,
  MiniMap,
  type NodeChange,
  type OnNodeDrag,
  ReactFlow,
  useReactFlow,
  useViewport,
  ViewportPortal
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import clsx from 'clsx';
import { Maximize2, Minus, Plus } from 'lucide-react';
import { DragEvent, ReactElement, useCallback, useMemo, useRef } from 'react';
import { Button } from '../../shared/ui/button';
import { toast } from '../../shared/ui/toast';
import { useBuilder } from './builder-context';
import { MINIMAP_COLOURS } from './step-icons';
import StepNode, { StepFlowNode } from './step-node';
import { BAND_LABELS } from './workflow-forms';
import { bandLayout, connectionProblem, makeEdge, NODE_WIDTH, newId, nodeHeight } from './workflow-graph';
import type { IWfNode, Layer } from './workflow-types';

/** What a palette item carries while it is dragged onto the canvas. */
export const STEP_MIME = 'application/x-algoinsight-workflow-step';

const NODE_TYPES = { step: StepNode };

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 2;
const BRAND = 'var(--color-blue-600)';

const BAND_PILLS: Record<Layer, string> = {
  input: 'bg-gray-200/80 text-blue-900',
  processing: 'bg-highlight/45 text-blue-800',
  output: 'bg-rose-100 text-rose-700'
};

export interface IMeasured {
  width: number;
  height: number;
}

interface ICanvasProps {
  selectedNode: string | null;
  selectedEdge: string | null;
  onSelectNode: (id: string | null) => void;
  onSelectEdge: (id: string | null) => void;
  measured: Record<string, IMeasured>;
  onMeasured: (id: string, size: IMeasured) => void;
  /** Links move while a run is going. */
  runActive: boolean;
  onAddStep: (type: string, position?: { x: number; y: number }) => void;
  onTemplate: () => void;
}

export default function BuilderCanvas({
  selectedNode,
  selectedEdge,
  onSelectNode,
  onSelectEdge,
  measured,
  onMeasured,
  runActive,
  onAddStep,
  onTemplate
}: ICanvasProps): ReactElement {
  const { graph, dispatch, readOnly } = useBuilder();
  const flow = useReactFlow();
  const dragFrom = useRef<{ id: string; position: { x: number; y: number } } | null>(null);
  // One data object per node object, so unchanged cards keep their props.
  const dataCache = useRef(new WeakMap<IWfNode, { node: IWfNode }>());

  const nodes = useMemo<StepFlowNode[]>(
    () =>
      graph.nodes.map((node) => {
        let data = dataCache.current.get(node);
        if (!data) {
          data = { node };
          dataCache.current.set(node, data);
        }
        return {
          id: node.id,
          type: 'step',
          position: node.position,
          data,
          selected: node.id === selectedNode,
          // React Flow keeps a controlled node's size only when it comes back with the node.
          ...(measured[node.id] ? { measured: measured[node.id] } : {})
        };
      }),
    [graph.nodes, selectedNode, measured]
  );

  const edges = useMemo<Edge[]>(
    () =>
      graph.edges.map((edge) => {
        const selected = edge.id === selectedEdge;
        return {
          id: edge.id,
          source: edge.source,
          target: edge.target,
          selected,
          animated: runActive,
          markerEnd: { type: MarkerType.ArrowClosed, color: BRAND, width: 18, height: 18 },
          style: { stroke: BRAND, strokeWidth: selected ? 2.5 : 1.5, strokeDasharray: selected ? undefined : '6 4' }
        };
      }),
    [graph.edges, selectedEdge, runActive]
  );

  const onNodesChange = useCallback(
    (changes: NodeChange<StepFlowNode>[]) => {
      for (const change of changes) {
        if (change.type === 'position' && change.position && !readOnly)
          dispatch({ type: 'move_node', id: change.id, position: change.position });
        else if (change.type === 'dimensions' && change.dimensions) onMeasured(change.id, change.dimensions);
      }
    },
    [dispatch, onMeasured, readOnly]
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      const problem = connectionProblem(graph, connection.source, connection.target);
      if (problem) {
        toast.error(problem);
        return;
      }
      const id = newId(
        'e',
        graph.edges.map((edge) => edge.id)
      );
      dispatch({ type: 'add_edge', edge: makeEdge(graph, connection.source, connection.target, id) });
    },
    [graph, dispatch]
  );

  const onDragStart: OnNodeDrag<StepFlowNode> = (_event, node) => {
    const stored = graph.nodes.find((item) => item.id === node.id);
    dragFrom.current = stored ? { id: node.id, position: stored.position } : null;
    onSelectNode(node.id);
  };
  const onDragStop: OnNodeDrag<StepFlowNode> = () => {
    if (dragFrom.current) dispatch({ type: 'drag_end', id: dragFrom.current.id, from: dragFrom.current.position });
    dragFrom.current = null;
  };

  const onDragOver = (event: DragEvent): void => {
    if (readOnly || !event.dataTransfer.types.includes(STEP_MIME)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'copy';
  };
  const onDrop = (event: DragEvent): void => {
    const type = event.dataTransfer.getData(STEP_MIME);
    if (readOnly || !type) return;
    event.preventDefault();
    const point = flow.screenToFlowPosition({ x: event.clientX, y: event.clientY });
    onAddStep(type, { x: point.x - NODE_WIDTH / 2, y: point.y - 18 });
  };

  // The bands reach below the lowest step.
  const bands = bandLayout(graph);
  const bandHeight = Math.max(
    1400,
    ...graph.nodes.map((node) => node.position.y + nodeHeight(node.type, measured[node.id]?.height) + 400)
  );

  return (
    <div className="relative h-full min-h-0 w-full bg-gray-50" onDragOver={onDragOver} onDrop={onDrop}>
      <ReactFlow<StepFlowNode, Edge>
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        onNodesChange={onNodesChange}
        onConnect={onConnect}
        onNodeClick={(_event, node) => onSelectNode(node.id)}
        onEdgeClick={(_event, edge) => onSelectEdge(edge.id)}
        onPaneClick={() => {
          onSelectNode(null);
          onSelectEdge(null);
        }}
        onNodeDragStart={onDragStart}
        onNodeDragStop={onDragStop}
        nodesDraggable={!readOnly}
        nodesConnectable={!readOnly}
        elementsSelectable
        selectNodesOnDrag={false}
        defaultViewport={{ x: 32, y: 24, zoom: 1 }}
        minZoom={MIN_ZOOM}
        maxZoom={MAX_ZOOM}
        deleteKeyCode={null}
        selectionKeyCode={null}
        multiSelectionKeyCode={null}
        panActivationKeyCode={null}
        zoomActivationKeyCode={null}
        disableKeyboardA11y
        attributionPosition="top-right"
        aria-label="Automation canvas"
      >
        <Background variant={BackgroundVariant.Dots} gap={18} size={1.2} color="#c9d3e3" />
        <ViewportPortal>
          {bands.map((band) => (
            <div
              key={band.layer}
              aria-hidden
              className="pointer-events-none absolute rounded-2xl border border-white/80 bg-white/35"
              style={{ transform: `translate(${band.x}px, 0px)`, width: band.width, height: bandHeight, zIndex: -1 }}
            >
              <span
                className={clsx(
                  'absolute top-5 left-4 rounded-full px-3 py-1 text-xs font-bold tracking-wide',
                  BAND_PILLS[band.layer]
                )}
              >
                {BAND_LABELS[band.layer]}
              </span>
            </div>
          ))}
        </ViewportPortal>
        <MiniMap
          position="bottom-right"
          pannable
          zoomable
          ariaLabel="Minimap"
          nodeColor={(node) => MINIMAP_COLOURS[(node as StepFlowNode).data.node.layer]}
          nodeStrokeWidth={0}
          maskColor="rgb(240 243 248 / 0.6)"
          maskStrokeColor={BRAND}
          maskStrokeWidth={2}
          style={{ width: 190, height: 130 }}
          className="!rounded-xl !border !border-gray-200 !bg-white !shadow-sm"
        />
      </ReactFlow>

      <ZoomBar />

      {graph.nodes.length === 0 && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center p-6">
          <div className="pointer-events-auto w-full max-w-[26.25rem] rounded-xl border-2 border-dashed border-gray-300 bg-white px-8 py-8 text-center shadow-sm">
            <div className="mx-auto grid h-12 w-12 place-items-center rounded-xl bg-highlight/45 text-blue-800">
              <Plus className="h-6 w-6" aria-hidden />
            </div>
            <h2 className="mt-4 text-base font-bold text-gray-900">The canvas is empty</h2>
            <p className="mt-1.5 text-sm text-gray-600">
              Drop inputs, processing steps and outputs on the canvas, then set each one up in the properties panel.
            </p>
            {!readOnly && (
              <Button variant="outline" className="mt-5" onClick={onTemplate}>
                Start from a template
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

/** The white pill at the bottom left: zoom out, the percentage, zoom in, fit to view (10% steps, 25% to 200%). */
function ZoomBar(): ReactElement {
  const flow = useReactFlow();
  const { zoom } = useViewport();
  const to = (next: number): void => {
    void flow.zoomTo(Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round(next * 10) / 10)), { duration: 150 });
  };
  const button = 'grid h-8 w-8 place-items-center rounded-md text-gray-700 hover:bg-gray-100 disabled:opacity-40';
  return (
    <div className="absolute bottom-4 left-4 z-10 flex items-center gap-1 rounded-xl border border-gray-200 bg-white px-1.5 py-1 shadow-sm">
      <button
        type="button"
        aria-label="Zoom out"
        className={button}
        disabled={zoom <= MIN_ZOOM + 0.001}
        onClick={() => to(zoom - 0.1)}
      >
        <Minus className="h-4 w-4" aria-hidden />
      </button>
      <span className="w-12 text-center font-mono text-xs text-gray-800" aria-live="polite">
        {Math.round(zoom * 100)}%
      </span>
      <button
        type="button"
        aria-label="Zoom in"
        className={button}
        disabled={zoom >= MAX_ZOOM - 0.001}
        onClick={() => to(zoom + 0.1)}
      >
        <Plus className="h-4 w-4" aria-hidden />
      </button>
      <button
        type="button"
        aria-label="Fit to view"
        className={button}
        onClick={() => void flow.fitView({ padding: 0.15, duration: 200, maxZoom: 1.25 })}
      >
        <Maximize2 className="h-4 w-4" aria-hidden />
      </button>
    </div>
  );
}
