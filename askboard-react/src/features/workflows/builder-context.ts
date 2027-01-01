/**
 * What the builder's parts share (plan 10, 3.17 to 3.28): the catalogue, the graph and its dispatch, the last
 * Validate's problems per step, the active run's step states, and the connections and datasets the step forms pick
 * from. React Flow hands node components only their own data, so the cards read the rest from here.
 */
import { useQuery } from '@tanstack/react-query';
import { createContext, Dispatch, useContext, useMemo } from 'react';
import { useDebounced } from '../../shared/utils/use-debounced';
import { GraphAction, IGraph, stableStringify } from './workflow-graph';
import type { ICatalogMeta, ICatalogStep, IColumn, IColumnsReply, IWorkflowFile, StepStatus } from './workflow-types';
import { columnsAt } from './workflows-api';

export interface IPickOption {
  id: number;
  name: string;
}

export interface IBuilderContext {
  workflowId: number;
  steps: Map<string, ICatalogStep>;
  meta: ICatalogMeta;
  graph: IGraph;
  dispatch: Dispatch<GraphAction>;
  readOnly: boolean;
  /** Validate's messages per step (red border, red dot). */
  issues: Map<string, string[]>;
  /** The open run's state per step (the card's badge). */
  runSteps: Map<string, StepStatus>;
  connections: IPickOption[] | undefined;
  datasets: IPickOption[] | undefined;
  /** The workflow's uploaded files by id, as the last load or save returned them (the Upload step's name and size). */
  files: Map<number, IWorkflowFile>;
  selectNode: (id: string | null) => void;
  removeNode: (id: string) => void;
}

export const BuilderContext = createContext<IBuilderContext | null>(null);

export function useBuilder(): IBuilderContext {
  const found = useContext(BuilderContext);
  if (!found) throw new Error('useBuilder() needs the workflow builder around it');
  return found;
}

/** The steps a step reads from, and the links between them: all that decides the columns arriving at it. */
export function upstreamOf(graph: IGraph, nodeId: string): IGraph {
  const keep = new Set<string>();
  const todo = [nodeId];
  while (todo.length) {
    const current = todo.pop()!;
    for (const edge of graph.edges) {
      if (edge.target === current && !keep.has(edge.source)) {
        keep.add(edge.source);
        todo.push(edge.source);
      }
    }
  }
  keep.add(nodeId);
  return {
    nodes: graph.nodes.filter((node) => keep.has(node.id)),
    edges: graph.edges.filter((edge) => keep.has(edge.source) && keep.has(edge.target))
  };
}

export interface IStepColumns {
  /** Columns from the first (left) input. */
  columns: IColumn[];
  /** Per incoming link, left first (a Join's two sides). */
  inputs: IColumnsReply['inputs'];
  /** True once every incoming step's columns are known. */
  known: boolean;
  loading: boolean;
}

/**
 * The columns arriving at a step (`POST /workflows/{id}/columns` with the unsaved graph), for the Filter, Join,
 * Aggregate and other column pickers. Asked again half a second after anything upstream changes.
 */
export function useStepColumns(nodeId: string, enabled = true): IStepColumns {
  const { workflowId, graph } = useBuilder();
  const upstream = useMemo(() => upstreamOf(graph, nodeId), [graph, nodeId]);
  const hasInputs = upstream.edges.some((edge) => edge.target === nodeId);
  // Positions don't change columns: leave them out of the key.
  const signature = useMemo(
    () =>
      stableStringify({
        nodes: upstream.nodes.map((node) => ({ ...node, position: null, name: null, description: null })),
        edges: upstream.edges
      }),
    [upstream]
  );
  const settled = useDebounced(signature, 500);
  const query = useQuery({
    queryKey: ['workflows', workflowId, 'columns', nodeId, settled],
    queryFn: () => columnsAt(workflowId, nodeId, upstream.nodes, upstream.edges),
    enabled: enabled && hasInputs && settled === signature,
    staleTime: 60_000,
    retry: false
  });
  const inputs = hasInputs ? (query.data?.inputs ?? []) : [];
  return {
    columns: hasInputs ? (query.data?.columns ?? []) : [],
    inputs,
    known: inputs.length > 0 && inputs.every((input) => input.known && input.columns.length > 0),
    loading: hasInputs && (query.isFetching || settled !== signature)
  };
}
