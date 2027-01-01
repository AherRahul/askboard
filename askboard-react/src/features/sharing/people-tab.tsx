/**
 * The People tab (plan 06, 3.2): find a member by name or email and give them "Can view" or "Can edit";
 * the list of people with access, each with a level menu that also removes them.
 *
 * Adding someone never grants what their role lacks: the server refuses a person whose role can't open
 * dashboards (and "Can edit" for a role that can't edit) and the message shows under the search box.
 * Roles that reach every dashboard are named under the list.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Search } from 'lucide-react';
import { KeyboardEvent, ReactElement, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Select } from '../../shared/ui/controls';
import { Skeleton, Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import { Avatar, Warning } from './share-ui';
import {
  AccessLevel,
  AccessPerson,
  grantAccess,
  removeAccess,
  sharingKeys,
  useAccess,
  useCandidates
} from './sharing-api';

const LEVELS = [
  { value: 'view', label: 'Can view' },
  { value: 'edit', label: 'Can edit' }
];
const REMOVE = 'remove';
const NO_MATCH = 'No one in this workspace matches. Invite them from Members first.';

export function PeopleTab({ dashboardId }: { dashboardId: number }): ReactElement {
  const queryClient = useQueryClient();
  const access = useAccess(dashboardId);
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [level, setLevel] = useState<AccessLevel>('view');
  const [highlight, setHighlight] = useState(0);
  const [problem, setProblem] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const q = useDebounced(query.trim(), 250);
  const candidates = useCandidates(dashboardId, q, open && q.length > 0);
  // Rows for an older query stay hidden until the new answer is in (no flash of stale names).
  const results = q === query.trim() ? (candidates.data ?? []) : [];

  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: sharingKeys.all(dashboardId) });

  const add = async (person: AccessPerson): Promise<void> => {
    if (person.level === 'owner') return;
    setBusyId(person.user_id);
    setProblem(null);
    try {
      await grantAccess(dashboardId, person.user_id, level);
      toast.success(`${person.name} can now ${level === 'edit' ? 'edit' : 'view'} this board`);
      setQuery('');
      setOpen(false);
      await refresh();
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Couldn’t add them. Try again.');
    } finally {
      setBusyId(null);
    }
  };

  const change = async (person: AccessPerson, next: string): Promise<void> => {
    setBusyId(person.user_id);
    setProblem(null);
    try {
      if (next === REMOVE) {
        await removeAccess(dashboardId, person.user_id);
        toast.success('Access removed');
      } else {
        await grantAccess(dashboardId, person.user_id, next as AccessLevel);
        toast.success(`${person.name} can now ${next === 'edit' ? 'edit' : 'view'} this board`);
      }
      await refresh();
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Couldn’t change their access. Try again.');
    } finally {
      setBusyId(null);
    }
  };

  const onKey = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setHighlight((current) => Math.min(current + 1, Math.max(results.length - 1, 0)));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setHighlight((current) => Math.max(current - 1, 0));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const person = results[highlight];
      if (person) void add(person);
    }
  };

  const people = access.data?.users ?? [];
  const owner = access.data?.owner ?? null;
  const roles = [...(access.data?.roles ?? []), ...(access.data?.inherited ?? [])].map((r) => r.name);
  const showList = open && query.trim().length > 0;

  return (
    <div>
      <div className="flex items-start gap-2">
        <div className="relative min-w-0 flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            role="combobox"
            aria-expanded={showList}
            aria-controls="share-people-results"
            aria-autocomplete="list"
            aria-label="Add people by name or email"
            placeholder="Add people by name or email"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setOpen(true);
              setHighlight(0);
              setProblem(null);
            }}
            onFocus={() => setOpen(true)}
            onBlur={() => window.setTimeout(() => setOpen(false), 150)}
            onKeyDown={onKey}
            className="h-10 w-full !pl-9 text-sm"
          />
          {showList && (
            <ul
              id="share-people-results"
              role="listbox"
              className="absolute top-full right-0 left-0 z-10 mt-1 max-h-64 overflow-y-auto rounded-md border border-gray-200 bg-white p-1 shadow-lg"
            >
              {candidates.isFetching && results.length === 0 ? (
                <li className="flex items-center gap-2 px-3 py-2.5 text-sm text-gray-500">
                  <Spinner className="h-4 w-4" /> Searching...
                </li>
              ) : results.length === 0 ? (
                <li className="px-3 py-2.5 text-sm text-gray-500">{NO_MATCH}</li>
              ) : (
                results.map((person, index) => {
                  const taken = person.level === 'owner' || person.level === 'view' || person.level === 'edit';
                  return (
                    <li
                      key={person.user_id}
                      role="option"
                      aria-selected={index === highlight}
                      aria-disabled={person.level === 'owner' || undefined}
                      onMouseEnter={() => setHighlight(index)}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => void add(person)}
                      className={clsx(
                        'flex cursor-pointer items-center gap-3 rounded-sm px-2.5 py-2',
                        index === highlight && 'bg-gray-100',
                        person.level === 'owner' && 'cursor-default'
                      )}
                    >
                      <Avatar name={person.name} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-gray-900">{person.name}</span>
                        <span className="block truncate text-xs text-gray-500">{person.email}</span>
                      </span>
                      {busyId === person.user_id ? (
                        <Spinner className="h-4 w-4" />
                      ) : taken ? (
                        <span className="flex-none text-xs text-gray-500">
                          {person.level === 'owner' ? 'Owner' : 'Has access'}
                        </span>
                      ) : !person.role_can_open ? (
                        <span className="flex-none text-xs text-amber-700">Role can’t open boards</span>
                      ) : null}
                    </li>
                  );
                })
              )}
            </ul>
          )}
        </div>
        {/* The trigger fills its box, so the box sets the width. */}
        <div className="w-[8.5rem] flex-none">
          <Select
            value={level}
            options={LEVELS}
            onChange={(value) => setLevel(value as AccessLevel)}
            aria-label="Access level"
            className="!h-10 !text-sm"
          />
        </div>
      </div>
      {problem && (
        <div className="mt-2">
          <Warning>{problem}</Warning>
        </div>
      )}

      <h3 className="mt-5 text-xs font-semibold tracking-wide text-gray-600 uppercase">People with access</h3>
      {access.isPending ? (
        <div className="mt-2 space-y-2">
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
        </div>
      ) : access.isError ? (
        <p className="mt-2 text-sm text-red-600">Couldn’t load who has access. Close and open the dialog again.</p>
      ) : people.length === 0 ? (
        <p className="mt-2 text-sm text-gray-700">No people added yet.</p>
      ) : (
        <ul className="mt-2 divide-y divide-gray-100">
          {owner && <PersonRow person={owner} busy={false} onChange={() => undefined} />}
          {people.map((person) => (
            <PersonRow
              key={person.user_id}
              person={person}
              busy={busyId === person.user_id}
              onChange={(next) => void change(person, next)}
            />
          ))}
        </ul>
      )}
      {roles.length > 0 && (
        <p className="mt-3 text-xs text-gray-500">Also open to roles: {[...new Set(roles)].join(', ')}</p>
      )}
      <p className="mt-2 text-xs text-gray-500">Members whose role gives them this board can open it as well.</p>
    </div>
  );
}

function PersonRow({
  person,
  busy,
  onChange
}: {
  person: AccessPerson;
  busy: boolean;
  onChange: (next: string) => void;
}): ReactElement {
  const isOwner = person.level === 'owner';
  return (
    <li className="flex items-center gap-3 py-2">
      <Avatar name={person.name} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium text-gray-900">{person.name}</span>
        <span className="block truncate text-xs text-gray-500">{person.email}</span>
      </span>
      {isOwner ? (
        <span className="flex-none px-2 text-sm text-gray-500">Owner</span>
      ) : busy ? (
        <Spinner className="mx-4 h-4 w-4" />
      ) : (
        <div className="w-[9.5rem] flex-none">
          <Select
            value={person.level ?? 'view'}
            options={[
              ...LEVELS.map((option) => ({
                ...option,
                // "Can edit" needs a role that can edit dashboards (3.2).
                disabled: option.value === 'edit' && !person.role_can_edit && person.level !== 'edit'
              })),
              { value: REMOVE, label: 'Remove access' }
            ]}
            onChange={onChange}
            aria-label={`Access for ${person.name}`}
            className="!h-9 !text-sm"
          />
        </div>
      )}
    </li>
  );
}
