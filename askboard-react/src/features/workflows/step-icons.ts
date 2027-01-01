/**
 * The icon of each step type (plan 10, 3.21), by the catalogue's lucide names, and the colours of the three layers:
 * input and processing tiles highlight with brand icons, outputs light pink with pink-red icons.
 */
import {
  ArrowUpDown,
  Calculator,
  CloudUpload,
  Code,
  Columns3,
  Copy,
  Database,
  FileUp,
  Filter,
  GitMerge,
  GlobeLock,
  LucideIcon,
  Mail,
  MessageCircle,
  Slack,
  Sparkles,
  Table,
  WandSparkles,
  Workflow
} from 'lucide-react';
import type { Layer } from './workflow-types';

const ICONS: Record<string, LucideIcon> = {
  'globe-lock': GlobeLock,
  'file-up': FileUp,
  database: Database,
  table: Table,
  'wand-sparkles': WandSparkles,
  code: Code,
  filter: Filter,
  'git-merge': GitMerge,
  calculator: Calculator,
  copy: Copy,
  columns: Columns3,
  sparkles: Sparkles,
  'arrow-up-down': ArrowUpDown,
  mail: Mail,
  slack: Slack,
  'message-circle': MessageCircle,
  'cloud-upload': CloudUpload
};

export const iconFor = (name: string | undefined): LucideIcon => (name && ICONS[name]) || Workflow;

/** The 36 px palette tile and the card's layer pill. */
export const TILE: Record<Layer, string> = {
  input: 'bg-highlight/45 text-blue-800',
  processing: 'bg-highlight/30 text-blue-700',
  output: 'bg-rose-100 text-rose-600'
};

export const LAYER_PILL: Record<Layer, string> = {
  input: 'bg-highlight/45 text-blue-800',
  processing: 'bg-highlight/45 text-blue-800',
  output: 'bg-rose-100 text-rose-700'
};

/** The minimap's blocks: input strong, processing lighter, output pink (3.22). */
export const MINIMAP_COLOURS: Record<Layer, string> = {
  input: '#5b84f0',
  processing: '#94b0f7',
  output: '#f08aa0'
};
