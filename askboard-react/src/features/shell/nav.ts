/**
 * The app's pages, in the sidebar's order (plan 00, 3.13). The sidebar, the phone drawer and the
 * Quick Launcher's PAGES group all read this table. A page shows only when the session holds one of
 * its permission codes (none listed = everyone).
 */
import {
  Bell,
  BookOpen,
  Bookmark,
  ChartColumn,
  Code,
  Database,
  History,
  House,
  LayoutDashboard,
  LucideIcon,
  MessagesSquare,
  Settings,
  Shield,
  Sparkles,
  Table,
  Terminal,
  Users,
  Workflow
} from 'lucide-react';

export interface INavItem {
  label: string;
  icon: LucideIcon;
  path: string;
  /** Shown when the session holds any of these; empty = always. */
  anyOf: string[];
  /** The phase that builds the page; pages from later phases open a placeholder. */
  phase: number;
  /**
   * Other pages under the same item (the Access rules tabs): when the viewer can't open the item's own
   * page, it still shows and opens the first of these they can.
   */
  alsoOpens?: INavTab[];
}

export interface INavTab {
  label: string;
  path: string;
  /** Shown when the session holds any of these. */
  anyOf: string[];
}

/**
 * The security frame's four tabs (plan 07, 3.10), each its own route. The sidebar item "Access rules"
 * stands for all four and stays active on each of them.
 */
export const DATA_SECURITY_TABS: INavTab[] = [
  { label: 'Access rules', path: '/app/security-policies', anyOf: ['security_policies.read'] },
  // Reading the audit trail or reading roles is enough to open it.
  { label: 'Audit trail', path: '/app/audit-logs', anyOf: ['audit_logs.read', 'roles.read'] },
  // Docs (plan 08, 4.16): AI connectors manage, or audit read.
  { label: 'AI log', path: '/app/ai-activity', anyOf: ['mcp.manage', 'audit_logs.read'] },
  { label: 'Encryption keys', path: '/app/key-management', anyOf: ['key_management.read'] }
];

export interface INavGroup {
  heading: string;
  /** "Ask & see": how the launcher names the group next to a page. */
  title: string;
  items: INavItem[];
}

export const NAV_GROUPS: INavGroup[] = [
  {
    heading: 'ASK & SEE',
    title: 'Ask & see',
    items: [
      { label: 'Home', icon: House, path: '/app', anyOf: [], phase: 0 },
      { label: 'Ask AI', icon: Sparkles, path: '/app/insight-ai', anyOf: ['insight_ai.use'], phase: 8 },
      { label: 'Boards', icon: LayoutDashboard, path: '/app/dashboards', anyOf: ['dashboards.read'], phase: 5 },
      { label: 'Team chat', icon: MessagesSquare, path: '/app/chat', anyOf: ['chat.read'], phase: 13 },
      { label: 'Charts', icon: ChartColumn, path: '/app/charts', anyOf: ['charts.read'], phase: 4 }
    ]
  },
  {
    heading: 'DATA',
    title: 'Data',
    items: [
      // Where the data comes from first, then what is made of it.
      { label: 'Sources', icon: Database, path: '/app/databases', anyOf: ['databases.read'], phase: 1 },
      { label: 'Datasets', icon: Table, path: '/app/datasets', anyOf: ['datasets.read'], phase: 3 },
      { label: 'SQL editor', icon: Terminal, path: '/app/sqllab', anyOf: ['sqllab.execute'], phase: 2 },
      {
        label: 'Python editor',
        icon: Code,
        path: '/app/pythonlab',
        anyOf: ['python_lab.run.execute', 'python_lab.script.view'],
        phase: 11
      }
    ]
  },
  {
    heading: 'AUTOMATE',
    title: 'Automate',
    items: [
      { label: 'Automations', icon: Workflow, path: '/app/workflows', anyOf: ['workflows.read'], phase: 10 },
      { label: 'Query library', icon: Bookmark, path: '/app/savedqueries', anyOf: ['saved_queries.read'], phase: 2 },
      {
        label: 'Data glossary',
        icon: BookOpen,
        path: '/app/data-context',
        anyOf: ['datasets.read', 'databases.read'],
        phase: 8
      },
      { label: 'Run history', icon: History, path: '/app/queryhistory', anyOf: ['query_history.read'], phase: 2 },
      { label: 'Alerts & digests', icon: Bell, path: '/app/alerts-reports', anyOf: ['alerts.read'], phase: 10 }
    ]
  },
  {
    heading: 'TEAM & SECURITY',
    title: 'Team & security',
    items: [
      { label: 'Team & roles', icon: Users, path: '/app/users', anyOf: ['members.read'], phase: 7 },
      {
        label: 'Access rules',
        icon: Shield,
        path: '/app/security-policies',
        anyOf: ['security_policies.read'],
        phase: 7,
        // With access rules switched off (or not granted) the Audit trail and Encryption keys are still reached
        // from here.
        alsoOpens: DATA_SECURITY_TABS.slice(1)
      },
      {
        label: 'Settings',
        icon: Settings,
        path: '/app/settings/general',
        // Connect AI Clients and Manage Team chat each open their own section (the frame sends them there).
        anyOf: ['organization.read', 'organization.manage', 'mcp.execute', 'mcp.manage', 'chat.manage'],
        phase: 0
      }
    ]
  }
];

export function canSee(item: Pick<INavItem, 'anyOf'>, can: (permission: string) => boolean): boolean {
  return item.anyOf.length === 0 || item.anyOf.some(can);
}

/**
 * The item as this session sees it: itself, pointed at the first of its other pages the viewer can open,
 * or nothing.
 */
function reachable(item: INavItem, can: (permission: string) => boolean): INavItem | null {
  if (canSee(item, can)) return item;
  const other = item.alsoOpens?.find((tab) => canSee(tab, can));
  return other ? { ...item, path: other.path } : null;
}

/** The groups with only the pages this session may open; empty groups dropped. */
export function visibleGroups(can: (permission: string) => boolean): INavGroup[] {
  return NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.flatMap((item) => reachable(item, can) ?? [])
  })).filter((group) => group.items.length > 0);
}

/** The nav item a path belongs to (for the active style and the "You can't open" page). */
export function navItemFor(pathname: string): INavItem | undefined {
  const items = NAV_GROUPS.flatMap((group) => group.items);
  if (pathname === '/app' || pathname === '/app/') return items[0];
  if (pathname.startsWith('/app/settings')) return items.find((item) => item.label === 'Settings');
  // The security tabs (plan 07, 3.10) all keep "Access rules" active.
  if (DATA_SECURITY_TABS.slice(1).some((tab) => pathname.startsWith(tab.path))) {
    return items.find((item) => item.path === '/app/security-policies');
  }
  return items.find((item) => item.path !== '/app' && (pathname === item.path || pathname.startsWith(`${item.path}/`)));
}
