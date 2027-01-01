/**
 * The app's route trees (plan 00, 3.0): the root host (sign-up, sign-in, find your workspaces) and a workspace's
 * host (sign-in and the app under /app). A chunk of its own: the website never loads it, so no app page, provider
 * or chart library reaches a site page (plan 12, 4.12 "Bundle").
 */
import { lazy, Suspense } from 'react';
import { Navigate, RouteObject } from 'react-router-dom';
import {
  ContinuePage,
  FindWorkspacePage,
  ForgotPasswordPage,
  MagicLinkPage,
  ResetPasswordPage
} from './features/auth/link-pages';
import LoginPage from './features/auth/login-page';
import SignupPage, { VerifyPage } from './features/auth/signup-page';
import ChartsPage from './features/charts/charts-page';
import DatabasesPage from './features/databases/databases-page';
import DatasetPage from './features/datasets/dataset-page';
import DatasetsPage from './features/datasets/datasets-page';
import HomePage from './features/home/home-page';
import AiActivityPage from './features/ai-activity/ai-activity-page';
import ApprovalPage from './features/ai-approvals/approval-page';
import DataContextPage from './features/data-context/data-context-page';
import InsightAiPage from './features/insight-ai/insight-ai-page';
import AuditLogsPage from './features/audit/audit-page';
import KeyManagementPage from './features/keys/keys-page';
import QueryHistoryPage from './features/query-history/query-history-page';
import SavedQueriesPage from './features/saved-queries/saved-queries-page';
import { SessionGate } from './features/session/session';
import AppearancePage from './features/settings/appearance-page';
import CurrenciesPage from './features/settings/currencies-page';
import DangerPage from './features/settings/danger-page';
import FeaturesPage from './features/settings/features-page';
import GeneralPage from './features/settings/general-page';
import GovernancePage from './features/settings/governance-page';
import IntegrationsPage from './features/settings/integrations-page';
import ConnectAiPage from './features/mcp/connect-ai-page';
import McpSettingsPage from './features/mcp/mcp-settings-page';
import SectionPlaceholder from './features/settings/section-placeholder';
import TeamChatSettingsPage from './features/chat/team-chat-settings-page';
import SecurityPage from './features/settings/security-page';
import SettingsFrame from './features/settings/settings-frame';
import AppLayout from './features/shell/app-layout';
import RlsPage from './features/security/rls-page';
import SqlLabPage from './features/sqllab/sqllab-page';
import RoleEditorPage from './features/roles/role-editor-page';
import RolesPage from './features/roles/roles-page';
import AcceptInvitePage from './features/users/accept-invite-page';
import UsersPage from './features/users/users-page';
import { ComingSoon, NavPlaceholder, PageLoading, RequirePage, RequirePermission } from './features/shell/state-pages';

import { PUBLIC_ROUTES } from './public-routes';
import { Spinner } from './shared/ui/spinner';
import { GoToRoot, Lazy } from './route-parts';

// The chart editor carries ECharts and the world map: it loads when a chart opens, not with the app.
const ChartEditorPage = lazy(() => import('./features/charts/chart-editor'));
// The board pages carry the same renderers and the grid: they load when a board opens.
const DashboardsPage = lazy(() => import('./features/dashboards/dashboards-page'));
const DashboardViewPage = lazy(() => import('./features/dashboards/dashboard-view-page'));
const DashboardEditorPage = lazy(() => import('./features/dashboards/dashboard-editor-page'));
const DashboardUsagePage = lazy(() => import('./features/usage/usage-page'));
// The page that manages TVs (plan 06, 3.16).
const TvScreensPage = lazy(() => import('./features/tv/tv-screens-page'));
// Alerts & digests and Automations (plan 10). The automation builder carries React Flow and Monaco: it loads when an
// automation opens.
const AlertsPage = lazy(() => import('./features/alerts/alerts-page'));
const WorkflowsPage = lazy(() => import('./features/workflows/workflows-page'));
const WorkflowBuilderPage = lazy(() => import('./features/workflows/workflow-builder-page'));
// The Python editor (plan 11): Monaco, the Python grammar and (when a run draws one) Plotly load with the page.
const PythonLabPage = lazy(() => import('./features/pythonlab/pythonlab-page'));
// Team chat (plan 13, 3.1 and 3.2): its chart cards bring the chart renderers, so it loads when Team chat opens.
const ChatPage = lazy(() => import('./features/chat/chat-page'));

// Pages every sign-in host has.
const SHARED_AUTH: RouteObject[] = [
  { path: '/login', element: <LoginPage /> },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  { path: '/reset-password', element: <ResetPasswordPage /> },
  { path: '/magic-link', element: <MagicLinkPage /> }
];

const ROOT_ROUTES: RouteObject[] = [
  { path: '/', element: <Navigate to="/login" replace /> },
  ...SHARED_AUTH,
  ...PUBLIC_ROUTES,
  { path: '/signup', element: <SignupPage /> },
  { path: '/signup/verify', element: <VerifyPage /> },
  { path: '/find-workspace', element: <FindWorkspacePage /> },
  // The app runs on a workspace's own address; sign in to get there.
  { path: '*', element: <Navigate to="/login" replace /> }
];

const WORKSPACE_ROUTES: RouteObject[] = [
  { path: '/', element: <Navigate to="/app" replace /> },
  ...SHARED_AUTH,
  { path: '/continue', element: <ContinuePage /> },
  // Accept an invitation (plan 07, 3.5): public, on the workspace's own address; the token is in the fragment.
  { path: '/invite', element: <AcceptInvitePage /> },
  ...PUBLIC_ROUTES,
  { path: '/signup', element: <GoToRoot path="/signup" /> },
  { path: '/find-workspace', element: <GoToRoot path="/find-workspace" /> },
  {
    // Connect an AI app (plan 09, 3.18): the OAuth consent page an AI client opens. Signed in, but no sidebar.
    path: '/app/connect-ai',
    element: (
      <SessionGate>
        <ConnectAiPage />
      </SessionGate>
    )
  },
  {
    path: '/app',
    element: (
      <SessionGate>
        <AppLayout />
      </SessionGate>
    ),
    children: [
      { index: true, element: <HomePage /> },
      {
        path: 'databases',
        element: (
          <RequirePage>
            <DatabasesPage />
          </RequirePage>
        )
      },
      {
        path: 'datasets',
        element: (
          <RequirePage>
            <DatasetsPage />
          </RequirePage>
        )
      },
      {
        path: 'datasets/:id',
        element: (
          <RequirePage>
            <DatasetPage />
          </RequirePage>
        )
      },
      {
        path: 'charts',
        element: (
          <RequirePage>
            <ChartsPage />
          </RequirePage>
        )
      },
      {
        // One route for new and saved charts, so the editor stays mounted when a first save moves
        // `/app/charts/new/edit` to `/app/charts/<id>/edit`.
        path: 'charts/:id/edit',
        handle: { fullBleed: true },
        element: (
          <RequirePage>
            <Suspense
              fallback={
                <div className="grid flex-1 place-items-center">
                  <Spinner className="h-6 w-6 text-blue-600" />
                </div>
              }
            >
              <ChartEditorPage />
            </Suspense>
          </RequirePage>
        )
      },
      {
        path: 'dashboards',
        element: (
          <RequirePage>
            <Lazy>
              <DashboardsPage />
            </Lazy>
          </RequirePage>
        )
      },
      {
        // Before dashboards/:slug in meaning too: no dashboard gets the slug "tv" (the server reserves it).
        path: 'dashboards/tv',
        element: (
          <RequirePage>
            <Lazy>
              <TvScreensPage />
            </Lazy>
          </RequirePage>
        )
      },
      {
        // Phase 13: the workspace's dashboard usage (the server reserves the slug "usage" too).
        path: 'dashboards/usage',
        element: (
          <RequirePage>
            <Lazy>
              <DashboardUsagePage />
            </Lazy>
          </RequirePage>
        )
      },
      {
        path: 'dashboards/:slug',
        handle: { fullBleed: true },
        element: (
          <RequirePage>
            <Lazy>
              <DashboardViewPage />
            </Lazy>
          </RequirePage>
        )
      },
      {
        path: 'dashboards/:slug/edit',
        handle: { fullBleed: true },
        element: (
          <RequirePage>
            <Lazy>
              <DashboardEditorPage />
            </Lazy>
          </RequirePage>
        )
      },
      {
        path: 'sqllab',
        // The SQL editor fills the area under the top bar; its panels scroll on their own.
        handle: { fullBleed: true },
        element: (
          <RequirePage>
            <SqlLabPage />
          </RequirePage>
        )
      },
      {
        path: 'savedqueries',
        element: (
          <RequirePage>
            <SavedQueriesPage />
          </RequirePage>
        )
      },
      {
        // Ask AI (plan 08, 3.3): a workspace that switched the feature off shows the switched-off page. One
        // route with an optional id, so the page (and the answer streaming in it) stays mounted when a first
        // question moves /app/insight-ai to /app/insight-ai/<id>.
        path: 'insight-ai/:conversationId?',
        handle: { fullBleed: true },
        element: (
          <RequirePermission anyOf={['insight_ai.use']} page="Ask AI" feature="insight_ai.insight_ai">
            <InsightAiPage />
          </RequirePermission>
        )
      },
      {
        // Team chat (plan 13, 3.1 and 3.2): Read Team chat; a workspace that switched it off shows the switched-off page.
        // One route with an optional id, so the page (and its live list) stays mounted between conversations.
        path: 'chat/:conversationId?',
        handle: { fullBleed: true },
        element: (
          <RequirePermission anyOf={['chat.read']} page="Team chat" feature="chat.chat">
            <Suspense fallback={<PageLoading />}>
              <ChatPage />
            </Suspense>
          </RequirePermission>
        )
      },
      {
        // Approve AI action (plan 08, 3.16): the server decides who may see it (the member the AI acted for).
        path: 'ai-approvals/:token',
        element: <ApprovalPage />
      },
      {
        // Data glossary (plan 08, 3.17 to 3.19).
        path: 'data-context',
        element: (
          <RequirePage>
            <DataContextPage />
          </RequirePage>
        )
      },
      {
        path: 'queryhistory',
        element: (
          <RequirePage>
            <QueryHistoryPage />
          </RequirePage>
        )
      },
      {
        // Access rules (plan 07, 3.11).
        path: 'security-policies',
        element: (
          <RequirePermission anyOf={['security_policies.read']} page="Access rules">
            <RlsPage />
          </RequirePermission>
        )
      },
      {
        // Alerts & digests (plan 10, 3.1): alerts read.
        path: 'alerts-reports',
        element: (
          <RequirePage>
            <Suspense fallback={<PageLoading />}>
              <AlertsPage />
            </Suspense>
          </RequirePage>
        )
      },
      {
        // Automations (plan 10, 3.15): workflows read.
        path: 'workflows',
        element: (
          <RequirePage>
            <Suspense fallback={<PageLoading />}>
              <WorkflowsPage />
            </Suspense>
          </RequirePage>
        )
      },
      {
        // The automation builder (plan 10, 3.17): the canvas fills the page.
        path: 'workflows/:id',
        handle: { fullBleed: true },
        element: (
          <RequirePage>
            <Suspense fallback={<PageLoading />}>
              <WorkflowBuilderPage />
            </Suspense>
          </RequirePage>
        )
      },
      {
        // The Python editor (plan 11, 3.1): run.execute or script.view. The editor and results fill the page.
        path: 'pythonlab',
        handle: { fullBleed: true },
        element: (
          <RequirePage>
            <Suspense fallback={<PageLoading />}>
              <PythonLabPage />
            </Suspense>
          </RequirePage>
        )
      },
      {
        // Audit trail (plan 07, 3.14): audit read, or roles read (docs).
        path: 'audit-logs',
        element: (
          <RequirePermission anyOf={['audit_logs.read', 'roles.read']} page="the Audit trail">
            <AuditLogsPage />
          </RequirePermission>
        )
      },
      {
        // AI log (plan 08, 3.22): AI connectors manage, or audit read (docs).
        path: 'ai-activity',
        element: (
          <RequirePermission anyOf={['mcp.manage', 'audit_logs.read']} page="the AI log">
            <AiActivityPage />
          </RequirePermission>
        )
      },
      {
        // Encryption keys (plan 07, 3.16); a part Workspace features can switch off (3.25).
        path: 'key-management',
        element: (
          <RequirePermission anyOf={['key_management.read']} page="Encryption keys" feature="roles.key_management">
            <KeyManagementPage />
          </RequirePermission>
        )
      },
      {
        // Team & roles (plan 07, 3.1): the sidebar item "Team & roles" (members read).
        path: 'users',
        element: (
          <RequirePage>
            <UsersPage />
          </RequirePage>
        )
      },
      {
        // Roles (plan 07, 3.6 to 3.8) need roles read, not the sidebar item's members read.
        path: 'users/roles',
        element: (
          <RequirePermission anyOf={['roles.read']} page="Roles">
            <RolesPage />
          </RequirePermission>
        )
      },
      {
        path: 'users/roles/new',
        element: (
          <RequirePermission anyOf={['roles.manage']} page="New role">
            <RoleEditorPage />
          </RequirePermission>
        )
      },
      {
        path: 'users/roles/:id',
        element: (
          <RequirePermission anyOf={['roles.read']} page="Roles">
            <RoleEditorPage />
          </RequirePermission>
        )
      },
      {
        path: 'settings',
        element: <SettingsFrame />,
        children: [
          { index: true, element: <Navigate to="general" replace /> },
          { path: 'general', element: <GeneralPage /> },
          // Currencies & exchange rates: the rates that convert tagged money columns, the base, the daily feed.
          { path: 'currencies', element: <CurrenciesPage /> },
          { path: 'security', element: <SecurityPage /> },
          { path: 'governance', element: <GovernancePage /> },
          // Plan 08 builds the page with its AI services card; phase 10 adds the other cards.
          { path: 'integrations', element: <IntegrationsPage /> },
          // AI connectors (plan 09, 3.1): the page decides which sections the member's rights show.
          { path: 'mcp', element: <McpSettingsPage /> },
          // Team chat (plan 13, 3.8): Manage Team chat; organization managers too, to switch a switched-off chat back on.
          { path: 'chat', element: <TeamChatSettingsPage /> },
          { path: 'features', element: <FeaturesPage /> },
          { path: 'appearance', element: <AppearancePage /> },
          { path: 'danger', element: <DangerPage /> },
          { path: ':section', element: <SectionPlaceholder /> }
        ]
      },
      { path: 'help/quick-reference', element: <ComingSoon title="Quick Reference" phase={12} /> },
      { path: '*', element: <NavPlaceholder /> }
    ]
  },
  { path: '*', element: <Navigate to="/app" replace /> }
];

/** The trees router.tsx picks from on a sign-in host. */
export const APP_ROUTES = { root: ROOT_ROUTES, workspace: WORKSPACE_ROUTES };
