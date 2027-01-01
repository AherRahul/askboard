/**
 * Settings > Workspace features, /app/settings/features (plan 07, 3.19 and 4.14): one card with "Search features"
 * and a bordered card per module, each with its switch and its parts' switches in two columns.
 *
 * This page has its own Discard and Save in the card header instead of the bottom bar (the frame still guards
 * leaving with unsaved switches). Save sends PUT /workspace/features with the parts that changed, then re-reads the
 * session (POST /auth/refresh): a part that is off takes its rights out of everyone's effective set on the server,
 * so the sidebar, the Quick Launcher and the pages follow at once. Without Organization Profile (manage) the
 * switches are read-only.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Lock, Search, ToggleRight } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { api, refreshSession, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import {
  ALWAYS_ON,
  featureChanges,
  FEATURES_QUERY,
  FeatureModule,
  FeaturePart,
  Features,
  isSwitchable,
  matchesFeature,
  moduleOn,
  moduleSwitchable,
  NOT_IN_PLAN,
  partOn,
  setModule,
  setPart,
  showsParts,
  Switches,
  switchesFrom
} from './features-logic';
import SectionCard from './section-card';
import { useUnsavedBar } from './settings-frame';
import { hasChanges } from './settings-logic';
import { useWorkspaceFeatures } from './use-features';

/** The small outlined pill after a name: always on, or not in the plan. */
function Pill({ children, locked = false }: { children: string; locked?: boolean }): ReactElement {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-gray-200 px-2 py-0.5 text-[0.6875rem] font-medium text-gray-500">
      {locked && <Lock className="h-3 w-3" aria-hidden />}
      {children}
    </span>
  );
}

function pillFor(item: Pick<FeaturePart, 'essential' | 'plan_off'>): ReactElement | null {
  if (item.essential) return <Pill locked>{ALWAYS_ON}</Pill>;
  if (item.plan_off) return <Pill>{NOT_IN_PLAN}</Pill>;
  return null;
}

/**
 * The plan's own features that aren't parts of the catalogue (Slack, SMTP, public links, PDF export...): listed only
 * when the workspace's plan leaves some out (plan 12, 4.5). There's nothing to switch; the plan decides.
 */
function LeftOutByPlan({ features }: { features: Features['plan_features'] }): ReactElement | null {
  const off = features.filter((feature) => !feature.enabled);
  if (off.length === 0) return null;
  return (
    <section aria-label={NOT_IN_PLAN} className="mt-4 rounded-xl border border-gray-200 bg-gray-50/60 p-4">
      <h3 className="text-[0.9375rem] font-bold text-gray-900">{NOT_IN_PLAN}</h3>
      <p className="mt-0.5 text-[0.8125rem] text-gray-500">
        These come with a larger plan. Nothing set up for them is deleted.
      </p>
      <ul className="mt-3 flex flex-wrap gap-2">
        {off.map((feature) => (
          <li key={feature.key}>
            <Pill>{feature.label}</Pill>
          </li>
        ))}
      </ul>
    </section>
  );
}

function ModuleCard({
  module,
  switches,
  canManage,
  onChange
}: {
  module: FeatureModule;
  switches: Switches;
  canManage: boolean;
  onChange: (switches: Switches) => void;
}): ReactElement {
  const on = moduleOn(module, switches);
  const parts = showsParts(module) ? module.submodules : [];
  return (
    <section
      aria-label={module.name}
      data-feature={module.place}
      className="rounded-xl border border-gray-200 bg-gray-50/60 p-4"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[0.9375rem] font-bold text-gray-900">{module.name}</h3>
            {pillFor(module)}
          </div>
          <p className="mt-0.5 text-[0.8125rem] text-gray-500">{module.description}</p>
        </div>
        <Switch
          label={module.name}
          checked={on}
          onChange={(next) => onChange(setModule(module, switches, next))}
          disabled={!canManage || !moduleSwitchable(module)}
        />
      </div>
      {parts.length > 0 && (
        <ul className="mt-4 grid gap-2 border-t border-gray-200 pt-4 md:grid-cols-2">
          {parts.map((part) => (
            <li
              key={part.place}
              data-feature={part.place}
              className="flex min-w-0 items-center justify-between gap-3 rounded-lg border border-gray-200 bg-white px-3 py-2"
            >
              <span className="flex min-w-0 flex-wrap items-center gap-2">
                <span className="text-[0.8125rem] font-bold text-gray-900">{part.name}</span>
                {pillFor(part)}
              </span>
              <Switch
                label={part.name}
                checked={partOn(part, switches)}
                onChange={(next) => onChange(setPart(switches, part.place, next))}
                // A part waits for its module: switch the module back on first.
                disabled={!canManage || !isSwitchable(part) || !on}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function FeaturesPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('organization.manage');
  const queryClient = useQueryClient();
  const features = useWorkspaceFeatures();
  const [query, setQuery] = useState('');

  const saved = features.data ? switchesFrom(features.data) : null;
  const [draft, setDraft] = useState<Switches | null>(null);
  useEffect(() => {
    if (saved && (!draft || !hasChanges(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [features.data]);

  const save = useMutation({
    mutationFn: (switches: Switches) => unwrap(api.PUT('/api/v2/workspace/features', { body: { switches } })),
    onSuccess: async (next) => {
      queryClient.setQueryData(FEATURES_QUERY, next);
      setDraft(switchesFrom(next));
      toast.success('Workspace features saved.');
      // The session's rights change with the switches: re-read them so the shell follows (4.14).
      try {
        await refreshSession();
      } catch {
        // the client sends the person to sign-in when the session is over
      }
    },
    onError: (error) => toast.error(error)
  });

  const dirty = Boolean(canManage && saved && draft && hasChanges(saved, draft));
  const onSave = (): void => {
    if (saved && draft) save.mutate(featureChanges(saved, draft));
  };
  const onDiscard = (): void => setDraft(saved);
  useUnsavedBar({ dirty, saving: save.isPending, ownButtons: true, onSave, onDiscard });

  const modules = features.data?.modules.filter((module) => matchesFeature(module, query)) ?? [];

  return (
    <SectionCard
      id="setting-features"
      icon={ToggleRight}
      title="Workspace features"
      subtitle="Turn a feature off for the whole workspace, owners and admins too. Nothing is lost: roles keep their rights, and turning the feature on again gives everyone their access back."
      aside={
        canManage && (
          <>
            <Button variant="outline" size="sm" onClick={onDiscard} disabled={!dirty || save.isPending}>
              Discard
            </Button>
            <Button size="sm" onClick={onSave} disabled={!dirty} loading={save.isPending}>
              Save
            </Button>
          </>
        )
      }
    >
      <div className="relative max-w-[24rem]">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
          aria-hidden
        />
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search features"
          aria-label="Search features"
          className="h-10 w-full !pl-9 text-sm"
        />
      </div>

      {features.data && <LeftOutByPlan features={features.data.plan_features} />}

      <div className="mt-4 flex flex-col gap-3">
        {!draft || !features.data ? (
          Array.from({ length: 4 }, (_, index) => <Skeleton key={index} className="h-24 w-full rounded-xl" />)
        ) : modules.length === 0 ? (
          <p className="rounded-xl border border-dashed border-gray-300 px-4 py-8 text-center text-sm text-gray-500">
            No features match.
          </p>
        ) : (
          modules.map((module) => (
            <ModuleCard key={module.place} module={module} switches={draft} canManage={canManage} onChange={setDraft} />
          ))
        )}
      </div>
    </SectionCard>
  );
}
