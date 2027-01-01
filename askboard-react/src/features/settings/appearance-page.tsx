/**
 * Settings > Appearance & branding, /app/settings/appearance (plan 07, 3.20 and 4.15): one card with the theme
 * (four preview cards), the accent colour (eight swatches), the density, a live preview, the logo address and the
 * footer line for emailed digests.
 *
 * The values come from GET /workspace/appearance, the same reply the shell paints every page with. Changes wait in
 * a draft behind the Unsaved changes bar; the preview shows the draft at once (its box carries the draft's theme
 * tokens), the rest of the app keeps the saved look until Save. Save sends PUT /workspace/settings for the theme,
 * accent, density and footer, and PUT /workspace/appearance/logo for the logo; the whole app then re-themes for
 * everyone in the workspace (at their next page load, or at once for the person saving).
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, Palette } from 'lucide-react';
import { CSSProperties, ReactElement, ReactNode, useEffect, useState } from 'react';
import { api, unwrap } from '../../shared/api/client';
import { FieldError, FieldLabel, TextInput } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import {
  ACCENT_OPTIONS,
  AccentKey,
  appearanceOf,
  appearanceTokens,
  DENSITY_OPTIONS,
  DensityKey,
  FOOTER_MAX,
  IAppearance,
  logoProblem,
  THEME_OPTIONS,
  ThemeKey,
  THEMES
} from '../appearance/appearance-logic';
import { APPEARANCE_KEY, useWorkspaceAppearance } from '../appearance/use-appearance';
import { useSession } from '../session/session';
import { SETTINGS_QUERY } from './governance-logic';
import SectionCard from './section-card';
import { useUnsavedBar } from './settings-frame';
import { changedFields, hasChanges } from './settings-logic';

interface IAppearanceDraft extends IAppearance {
  report_footer_text: string;
  brand_logo_url: string;
}

const SETTING_KEYS: Record<'theme' | 'accent' | 'density' | 'report_footer_text', string> = {
  theme: 'ui_theme',
  accent: 'ui_accent',
  density: 'ui_density',
  report_footer_text: 'report_footer_text'
};

const PREVIEW_BARS = [38, 54, 42, 70, 58, 86];

// ── Building blocks ─────────────────────────────────────────────────────────────────────────────

function Block({
  id,
  label,
  hint,
  children
}: {
  id: string;
  label: string;
  hint?: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div id={id} className="min-w-0">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h3 id={`${id}-label`} className="text-sm font-bold text-gray-900">
          {label}
        </h3>
        {hint && <p className="text-xs text-gray-500">{hint}</p>}
      </div>
      {children}
    </div>
  );
}

/** A theme's card: a mini page (accent line, grey line, the page colour) and the name under it. */
function ThemeCard({
  theme,
  selected,
  disabled,
  onPick
}: {
  theme: ThemeKey;
  selected: boolean;
  disabled: boolean;
  onPick: () => void;
}): ReactElement {
  const look = THEMES[theme];
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      disabled={disabled}
      onClick={onPick}
      className={clsx(
        'relative rounded-xl p-2 text-left transition-colors disabled:cursor-not-allowed',
        selected ? 'border-2 border-blue-600 bg-highlight/20' : 'border border-gray-200 bg-white hover:border-gray-300'
      )}
    >
      {/* The preview's colours are the theme's own, whatever theme the app is in now. */}
      <span
        aria-hidden
        className="block h-24 rounded-lg border p-2.5"
        style={{ background: look.gray[50], borderColor: look.gray[200] }}
      >
        <span className="block h-1 w-1/2 rounded-full" style={{ background: look.accent[600] }} />
        <span className="mt-1.5 block h-0.5 w-3/4 rounded-full" style={{ background: look.gray[300] }} />
      </span>
      <span className="mt-2 block px-1 pb-0.5 text-[0.8125rem] font-bold text-gray-900">{look.label}</span>
      {selected && (
        <span className="absolute top-3.5 right-3.5 grid h-4 w-4 place-items-center rounded-full bg-blue-600 text-white">
          <Check className="h-3 w-3" strokeWidth={3} aria-hidden />
        </span>
      )}
    </button>
  );
}

/** The live preview: its box carries the draft's tokens, so what's inside is drawn in the draft's look. */
function Preview({ look }: { look: IAppearance }): ReactElement {
  const tokens = appearanceTokens(look, true) as CSSProperties;
  return (
    <div style={tokens} className="rounded-xl border border-gray-200 bg-gray-50 p-3" data-testid="appearance-preview">
      <div className="rounded-lg border border-gray-200 bg-white p-4 shadow-xs">
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm font-bold text-gray-900">How it looks</p>
          <span className="rounded-full bg-blue-600 px-3 py-1 text-xs font-bold text-white">Primary</span>
        </div>
        <div className="mt-4 flex h-20 items-end gap-2" aria-hidden>
          {/* the highlight tint, with the tallest bar in the accent: how a selected item stands out */}
          {PREVIEW_BARS.map((height, index) => (
            <span
              key={index}
              className={clsx(
                'flex-1 rounded-t-md',
                height === Math.max(...PREVIEW_BARS) ? 'bg-blue-600' : 'bg-highlight'
              )}
              style={{ height: `${height}%` }}
            />
          ))}
        </div>
        <p className="mt-3 text-xs">
          {/* drawn like the app's links (index.css), without being one */}
          <span className="font-semibold text-blue-600 underline decoration-mark decoration-2 underline-offset-[3px]">
            A link
          </span>
          <span className="ml-3 text-red-600">Sample error message</span>
        </p>
      </div>
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function AppearancePage(): ReactElement {
  const { can } = useSession();
  const canManage = can('organization.manage');
  const queryClient = useQueryClient();
  const appearance = useWorkspaceAppearance();

  const saved: IAppearanceDraft | null = appearance.data
    ? {
        ...appearanceOf(appearance.data),
        report_footer_text: appearance.data.report_footer_text,
        brand_logo_url: appearance.data.brand_logo_url
      }
    : null;
  const [draft, setDraft] = useState<IAppearanceDraft | null>(null);
  useEffect(() => {
    if (saved && (!draft || !hasChanges(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appearance.data]);

  const save = useMutation({
    mutationFn: async (changes: Partial<IAppearanceDraft>) => {
      const rows = (Object.keys(SETTING_KEYS) as (keyof typeof SETTING_KEYS)[])
        .filter((field) => field in changes)
        .map((field) => ({ key: SETTING_KEYS[field], value: String(changes[field]) }));
      if (rows.length) {
        const settings = await unwrap(api.PUT('/api/v2/workspace/settings', { body: rows }));
        queryClient.setQueryData(SETTINGS_QUERY, settings);
      }
      if ('brand_logo_url' in changes) {
        await unwrap(
          api.PUT('/api/v2/workspace/appearance/logo', { body: { brand_logo_url: changes.brand_logo_url ?? '' } })
        );
      }
    },
    onSuccess: () => {
      toast.success('Settings saved');
      // The shell re-reads the look and paints it straight away.
      void queryClient.invalidateQueries({ queryKey: APPEARANCE_KEY });
      void queryClient.invalidateQueries({ queryKey: ['workspace', 'preferences'] });
    },
    // A half-done save (settings saved, logo refused) still shows what the server has now.
    onError: (error) => {
      toast.error(error);
      void queryClient.invalidateQueries({ queryKey: APPEARANCE_KEY });
    }
  });

  const logoError = draft ? logoProblem(draft.brand_logo_url) : undefined;
  const footerError =
    draft && draft.report_footer_text.length > FOOTER_MAX ? `Use ${FOOTER_MAX} characters at most.` : undefined;
  const dirty = Boolean(canManage && saved && draft && hasChanges(saved, draft));

  useUnsavedBar({
    dirty,
    saving: save.isPending,
    canSave: !logoError && !footerError,
    onSave: () => {
      if (!saved || !draft || logoError || footerError) return;
      save.mutate(changedFields(saved, { ...draft, brand_logo_url: draft.brand_logo_url.trim() }));
    },
    onDiscard: () => setDraft(saved)
  });

  if (!draft) return <Skeleton className="h-[40rem] w-full rounded-2xl" />;

  const set = <K extends keyof IAppearanceDraft>(key: K, value: IAppearanceDraft[K]): void =>
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  const disabled = !canManage;
  const themeAccent = THEMES[draft.theme].accent[600];
  // The other end of the "theme's own accent" disc: the theme's mark (the default's saffron) or its highlight tint
  const themeMark = THEMES[draft.theme].marks?.mark ?? THEMES[draft.theme].accent[200];

  return (
    <SectionCard
      icon={Palette}
      title="Look and branding"
      subtitle="How the app looks for everyone in this workspace, and the logo and footer on what it sends."
    >
      <div className="flex flex-col gap-7">
        <Block id="setting-theme" label="Theme" hint="The page, cards, lines and text">
          <div
            role="radiogroup"
            aria-labelledby="setting-theme-label"
            className="grid grid-cols-2 gap-3 xl:grid-cols-4"
          >
            {THEME_OPTIONS.map((theme) => (
              <ThemeCard
                key={theme.key}
                theme={theme.key}
                selected={draft.theme === theme.key}
                disabled={disabled}
                onPick={() => set('theme', theme.key)}
              />
            ))}
          </div>
        </Block>

        <Block
          id="setting-accent"
          label="Accent colour"
          hint="Main buttons, links, highlights and anything marked active"
        >
          <div role="radiogroup" aria-labelledby="setting-accent-label" className="flex flex-wrap gap-3">
            {ACCENT_OPTIONS.map((accent) => {
              const selected = draft.accent === accent.key;
              return (
                <button
                  key={accent.key}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  aria-label={accent.label}
                  title={accent.label}
                  disabled={disabled}
                  onClick={() => set('accent', accent.key as AccentKey)}
                  className={clsx(
                    'h-10 w-10 rounded-full transition-shadow disabled:cursor-not-allowed',
                    selected
                      ? 'ring-2 ring-blue-600 ring-offset-2 ring-offset-white'
                      : 'hover:ring-2 hover:ring-gray-300'
                  )}
                  // "Default" is the theme's own accent: drawn as a disc from it into its mark or highlight tint.
                  style={{
                    background:
                      accent.key === 'default' ? `linear-gradient(135deg, ${themeAccent}, ${themeMark})` : accent.swatch
                  }}
                />
              );
            })}
          </div>
        </Block>

        <Block id="setting-density" label="Density" hint="How much room sits around and between things">
          <div
            role="radiogroup"
            aria-labelledby="setting-density-label"
            className="inline-flex rounded-xl bg-gray-100 p-1"
          >
            {DENSITY_OPTIONS.map((density) => {
              const selected = draft.density === density.key;
              return (
                <button
                  key={density.key}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  disabled={disabled}
                  onClick={() => set('density', density.key as DensityKey)}
                  className={clsx(
                    'h-9 rounded-lg px-4 text-sm font-semibold disabled:cursor-not-allowed',
                    selected ? 'bg-white text-blue-700 shadow-xs' : 'text-gray-700 hover:text-gray-900'
                  )}
                >
                  {density.label}
                </button>
              );
            })}
          </div>
        </Block>

        <Preview look={draft} />

        <div id="setting-logo" className="min-w-0">
          <FieldLabel htmlFor="appearance-logo">Logo URL</FieldLabel>
          <TextInput
            id="appearance-logo"
            type="url"
            value={draft.brand_logo_url}
            onChange={(event) => set('brand_logo_url', event.target.value)}
            placeholder="https://example.com/logo.svg"
            disabled={disabled}
            invalid={Boolean(logoError)}
            aria-describedby={logoError ? 'appearance-logo-error' : undefined}
          />
          <FieldError id="appearance-logo-error">{logoError}</FieldError>
        </div>

        <div id="setting-footer" className="min-w-0">
          <FieldLabel htmlFor="appearance-footer">Footer line on emailed digests</FieldLabel>
          <TextInput
            id="appearance-footer"
            value={draft.report_footer_text}
            onChange={(event) => set('report_footer_text', event.target.value)}
            placeholder="For example: Confidential - for internal use only"
            disabled={disabled}
            invalid={Boolean(footerError)}
            aria-describedby={footerError ? 'appearance-footer-error' : undefined}
          />
          <FieldError id="appearance-footer-error">{footerError}</FieldError>
        </div>
      </div>
    </SectionCard>
  );
}
