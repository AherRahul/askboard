/**
 * "Add a TV", "Edit" and "Connect a TV" (plan 06, 3.17).
 *
 * Add: the code on the TV, a name, the boards in the order they play (drag the handles, or use the arrow
 * keys on a handle), how long each page stays, how often the TV reads new numbers, and the role whose view
 * the TV shows. Edit: the same without the code. Connect a TV: only a new code; the TV that had this
 * playlist goes back to showing a code.
 */
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { GripVertical, Search, X } from 'lucide-react';
import { DragEvent, FormEvent, ReactElement, useId, useState } from 'react';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { rootUrl } from '../../shared/hosts';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, FormAlert, TextInput } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import { CodeBoxes } from './code-boxes';
import { addTv, connectTv, TV_KEY, TvScreen, updateTv, useTvOptions } from './tv-api';
import { CODE_LENGTH, moveItem, pageLabel, refreshLabel } from './tv-logic';

export type TvDialogMode = { kind: 'add' } | { kind: 'edit'; screen: TvScreen } | { kind: 'connect'; screen: TvScreen };

interface IPicked {
  id: number;
  name: string;
}

type Field = 'code' | 'name' | 'dashboards' | 'page' | 'refresh' | 'role' | 'form';

/** Which field a server error belongs to. */
function fieldOf(code: string): Field {
  if (code.startsWith('code_')) return 'code';
  if (code.startsWith('name_')) return 'name';
  if (code.startsWith('dashboard') || code === 'too_many_dashboards') return 'dashboards';
  if (code.startsWith('page_seconds')) return 'page';
  if (code.startsWith('refresh_')) return 'refresh';
  if (code.startsWith('role_')) return 'role';
  return 'form';
}

/** Where a TV gets its code: app.localhost:5173/tv in development. */
const TV_ADDRESS = rootUrl('/tv').replace(/^https?:\/\//, '');
const ROLE_HELP = "Anyone in the room can see the screen, so pick a role limited to what they're allowed to see.";

export function TvDialog({ mode, onClose }: { mode: TvDialogMode; onClose: () => void }): ReactElement {
  const id = useId();
  const queryClient = useQueryClient();
  const options = useTvOptions();
  const screen = mode.kind === 'add' ? null : mode.screen;
  const [code, setCode] = useState('');
  const [name, setName] = useState(screen?.name ?? '');
  const [picked, setPicked] = useState<IPicked[]>(screen?.dashboards.map((d) => ({ id: d.id, name: d.name })) ?? []);
  const [pageSeconds, setPageSeconds] = useState(String(screen?.page_seconds ?? 30));
  const [refreshMinutes, setRefreshMinutes] = useState(String(screen?.refresh_minutes ?? 5));
  const [roleId, setRoleId] = useState<string>(screen?.role ? String(screen.role.id) : '');
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [saving, setSaving] = useState(false);

  const data = options.data;
  const role = roleId || (data?.default_role_id ? String(data.default_role_id) : '');
  const needsCode = mode.kind !== 'edit';
  const needsPlaylist = mode.kind !== 'connect';
  const max = data?.max_dashboards ?? 20;

  const title = mode.kind === 'add' ? 'Add a TV' : mode.kind === 'edit' ? `Edit “${screen?.name}”` : 'Connect a TV';
  const action = mode.kind === 'add' ? 'Add this TV' : mode.kind === 'edit' ? 'Save changes' : 'Connect';

  const check = (): boolean => {
    const found: Partial<Record<Field, string>> = {};
    if (needsCode && code.length !== CODE_LENGTH) found.code = 'Type the 6 characters on the TV.';
    if (needsPlaylist && !name.trim()) found.name = 'Give the TV a name.';
    if (needsPlaylist && picked.length === 0) found.dashboards = 'Choose at least one board.';
    setErrors(found);
    return Object.keys(found).length === 0;
  };

  const save = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!check()) return;
    setSaving(true);
    try {
      const playlist = {
        name: name.trim(),
        dashboard_ids: picked.map((p) => p.id),
        page_seconds: Number(pageSeconds),
        refresh_minutes: Number(refreshMinutes),
        role_id: role ? Number(role) : null
      };
      if (mode.kind === 'add') {
        await addTv({ code, ...playlist });
        toast.success('TV added: it starts within seconds');
      } else if (mode.kind === 'edit') {
        await updateTv(mode.screen.id, playlist);
        toast.success('Changes saved: the TV shows them within a minute');
      } else {
        await connectTv(mode.screen.id, code);
        toast.success('TV connected');
      }
      await queryClient.invalidateQueries({ queryKey: TV_KEY });
      onClose();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 422) setErrors({ [fieldOf(caught.code)]: caught.message });
      else if (caught instanceof ApiError) setErrors({ form: caught.message });
      else toast.error(caught);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={title}
        description={
          mode.kind === 'connect'
            ? `Open the TV screen's /tv page and type its code. The TV that plays “${screen?.name}” now goes back to a code.`
            : undefined
        }
        width="max-w-[36rem]"
      >
        <form onSubmit={(event) => void save(event)} className="flex min-h-0 flex-1 flex-col" noValidate>
          <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-6 pt-2 pb-2">
            <FormAlert>{errors.form}</FormAlert>
            {needsCode && (
              <div>
                <FieldLabel htmlFor={`${id}-code`}>Code on the TV</FieldLabel>
                <CodeBoxes
                  id={`${id}-code`}
                  value={code}
                  onChange={(next) => {
                    setCode(next);
                    setErrors((current) => ({ ...current, code: undefined }));
                  }}
                  invalid={Boolean(errors.code)}
                  autoFocus
                  describedBy={`${id}-code-help`}
                />
                {errors.code ? (
                  <FieldError id={`${id}-code-help`}>{errors.code}</FieldError>
                ) : (
                  <FieldHelp id={`${id}-code-help`}>
                    On the TV, open <strong>{TV_ADDRESS}</strong>: it shows the code.
                  </FieldHelp>
                )}
              </div>
            )}

            {needsPlaylist && (
              <>
                <div>
                  <FieldLabel htmlFor={`${id}-name`}>Name</FieldLabel>
                  <TextInput
                    id={`${id}-name`}
                    value={name}
                    maxLength={60}
                    placeholder="Reception"
                    invalid={Boolean(errors.name)}
                    onChange={(event) => setName(event.target.value)}
                  />
                  <FieldError>{errors.name}</FieldError>
                </div>

                <DashboardPicker
                  id={`${id}-dashboards`}
                  picked={picked}
                  max={max}
                  error={errors.dashboards}
                  onChange={(next) => {
                    setPicked(next);
                    setErrors((current) => ({ ...current, dashboards: undefined }));
                  }}
                />

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <FieldLabel htmlFor={`${id}-page`}>Each page stays</FieldLabel>
                    <Select
                      id={`${id}-page`}
                      value={pageSeconds}
                      options={(data?.page_seconds ?? [30]).map((s) => ({ value: String(s), label: pageLabel(s) }))}
                      onChange={setPageSeconds}
                      className="!h-10 !text-sm"
                    />
                    <FieldError>{errors.page}</FieldError>
                  </div>
                  <div>
                    <FieldLabel htmlFor={`${id}-refresh`}>Read new numbers every</FieldLabel>
                    <Select
                      id={`${id}-refresh`}
                      value={refreshMinutes}
                      options={(data?.refresh_minutes ?? [5]).map((m) => ({
                        value: String(m),
                        label: refreshLabel(m)
                      }))}
                      onChange={setRefreshMinutes}
                      className="!h-10 !text-sm"
                    />
                    <FieldError>{errors.refresh}</FieldError>
                  </div>
                </div>

                <div>
                  <FieldLabel htmlFor={`${id}-role`}>The TV sees what this role sees</FieldLabel>
                  <Select
                    id={`${id}-role`}
                    value={role}
                    placeholder="Choose a role"
                    options={(data?.roles ?? []).map((r) => ({
                      value: String(r.id),
                      label: r.can_open ? r.name : `${r.name} (can't open boards)`,
                      disabled: !r.can_open
                    }))}
                    onChange={setRoleId}
                    className="!h-10 !text-sm"
                  />
                  {errors.role ? <FieldError>{errors.role}</FieldError> : <FieldHelp>{ROLE_HELP}</FieldHelp>}
                </div>
              </>
            )}
          </div>
          <div className="flex justify-end gap-2 border-t border-gray-100 px-6 pt-4 pb-6">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={saving}>
              {action}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Search the workspace's boards; the chosen ones in play order, with drag handles and remove buttons. */
function DashboardPicker({
  id,
  picked,
  max,
  error,
  onChange
}: {
  id: string;
  picked: IPicked[];
  max: number;
  error?: string;
  onChange: (next: IPicked[]) => void;
}): ReactElement {
  const [search, setSearch] = useState('');
  const settled = useDebounced(search.trim(), 250);
  const [dragging, setDragging] = useState<number | null>(null);
  // Enough rows that, with every chosen one taken out, there are still some to offer (at most 8 show).
  const pageSize = max + 8;
  const found = useQuery({
    queryKey: [...TV_KEY, 'dashboards', settled, pageSize],
    queryFn: () =>
      unwrap(
        api.GET('/api/v2/dashboards', {
          params: { query: { page: 1, page_size: pageSize, sort: '-updated_at', q: settled || undefined } }
        })
      ),
    placeholderData: keepPreviousData
  });
  const chosen = new Set(picked.map((p) => p.id));
  const results = (found.data ?? []).filter((d) => !chosen.has(d.id)).slice(0, 8);
  const full = picked.length >= max;
  const none = settled
    ? 'No boards match.'
    : (found.data ?? []).length === 0
      ? 'No boards yet: make one first, then add it here.'
      : 'Every board is on the list.';

  const drop =
    (to: number) =>
    (event: DragEvent): void => {
      event.preventDefault();
      if (dragging !== null) onChange(moveItem(picked, dragging, to));
      setDragging(null);
    };

  return (
    <div>
      <FieldLabel
        htmlFor={`${id}-search`}
        aside={<span className="text-xs text-gray-500">{`${picked.length} of ${max}`}</span>}
      >
        Boards
      </FieldLabel>
      {picked.length > 0 && (
        <ol
          aria-label="Boards on this TV, in play order"
          className="mb-2 divide-y divide-gray-100 rounded-md border border-gray-200"
        >
          {picked.map((item, index) => (
            <li
              key={item.id}
              onDragOver={(event) => event.preventDefault()}
              onDrop={drop(index)}
              className={clsx('flex items-center gap-2 px-2 py-1.5 text-sm', dragging === index && 'bg-blue-50')}
            >
              <button
                type="button"
                draggable
                onDragStart={() => setDragging(index)}
                onDragEnd={() => setDragging(null)}
                onKeyDown={(event) => {
                  if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
                    event.preventDefault();
                    onChange(moveItem(picked, index, index + (event.key === 'ArrowUp' ? -1 : 1)));
                  }
                }}
                aria-label={`Move ${item.name} (arrow keys)`}
                className="grid h-7 w-6 flex-none cursor-grab place-items-center rounded text-gray-400 hover:bg-gray-100 hover:text-gray-600"
              >
                <GripVertical className="h-4 w-4" aria-hidden />
              </button>
              <span className="w-5 flex-none text-right text-xs text-gray-500 tabular-nums">{index + 1}</span>
              <span className="min-w-0 flex-1 truncate text-gray-900">{item.name}</span>
              <button
                type="button"
                aria-label={`Remove ${item.name}`}
                onClick={() => onChange(picked.filter((p) => p.id !== item.id))}
                className="grid h-7 w-7 flex-none place-items-center rounded text-gray-400 hover:bg-gray-100 hover:text-gray-700"
              >
                <X className="h-4 w-4" aria-hidden />
              </button>
            </li>
          ))}
        </ol>
      )}
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
          aria-hidden
        />
        <input
          id={`${id}-search`}
          type="search"
          value={search}
          disabled={full}
          placeholder={full ? `A TV plays up to ${max} boards` : 'Search boards to add'}
          aria-invalid={Boolean(error) || undefined}
          onChange={(event) => setSearch(event.target.value)}
          className="h-10 w-full !pl-9 text-sm"
        />
      </div>
      {!full && (
        <ul aria-label="Boards to add" className="mt-1 max-h-44 overflow-y-auto rounded-md border border-gray-100">
          {found.isLoading ? (
            <li className="flex justify-center py-3">
              <Spinner className="h-4 w-4" />
            </li>
          ) : results.length === 0 ? (
            <li className="px-3 py-2.5 text-sm text-gray-500">{none}</li>
          ) : (
            results.map((d) => (
              <li key={d.id}>
                <button
                  type="button"
                  onClick={() => onChange([...picked, { id: d.id, name: d.name }])}
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-gray-800 hover:bg-gray-50"
                >
                  <span className="min-w-0 flex-1 truncate">{d.name}</span>
                  <span className="flex-none text-xs font-medium text-blue-700">Add</span>
                </button>
              </li>
            ))
          )}
        </ul>
      )}
      <FieldError>{error}</FieldError>
    </div>
  );
}
