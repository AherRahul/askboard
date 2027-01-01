/**
 * Runtime environments (plan 11, 3.22 and 4.7): each environment pins a Python version and packages and holds
 * resource limits. The list shows name, "Python {version}", the package count, a status chip and the "Default"
 * badge, with Set as default, Edit and Delete. "New environment" and Edit open the form; saving starts a build,
 * and the list refreshes while one builds.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { ChevronLeft, Plus } from 'lucide-react';
import { FormEvent, ReactElement, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextField } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import ConfirmDialog from './confirm-dialog';
import {
  createEnvironment,
  deleteEnvironment,
  IEnvironment,
  ILimits,
  pyKeys,
  setDefaultEnvironment,
  updateEnvironment,
  useEnvironments
} from './pythonlab-api';
import { packagesText, parsePackages, statusLabel } from './pythonlab-logic';

const PYTHON_VERSIONS = ['3.12'];

const STATUS_CLASS: Record<string, string> = {
  ready: 'bg-green-100 text-green-800',
  building: 'bg-blue-50 text-blue-700',
  failed: 'bg-red-100 text-red-700'
};

interface IEnvironmentsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The workspace's ceilings: an environment's limits can't go past them. */
  limits: ILimits | null;
}

export default function EnvironmentsDialog({ open, onOpenChange, limits }: IEnvironmentsDialogProps): ReactElement {
  const { can } = useSession();
  const queryClient = useQueryClient();
  const environments = useEnvironments(open);
  const [editing, setEditing] = useState<IEnvironment | 'new' | null>(null);
  const [deleting, setDeleting] = useState<IEnvironment | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const refresh = (): void => {
    void queryClient.invalidateQueries({ queryKey: pyKeys.environments });
    void queryClient.invalidateQueries({ queryKey: ['pythonlab', 'limits'] });
  };

  const makeDefault = async (environment: IEnvironment): Promise<void> => {
    setBusy(environment.id);
    try {
      await setDefaultEnvironment(environment.id);
      toast.success(`${environment.name} is now the default environment`);
      refresh();
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(null);
    }
  };

  const remove = async (): Promise<void> => {
    if (!deleting) return;
    setBusy(deleting.id);
    try {
      await deleteEnvironment(deleting.id);
      toast.success(`Deleted ${deleting.name}`);
      setDeleting(null);
      refresh();
    } catch (error) {
      setDeleting(null);
      toast.error(error);
    } finally {
      setBusy(null);
    }
  };

  const items = environments.data ?? [];
  return (
    <>
      <Dialog
        open={open && deleting === null}
        onOpenChange={(next) => (next ? onOpenChange(true) : (setEditing(null), onOpenChange(false)))}
      >
        <DialogContent title="Runtime environments" width="max-w-[40rem]">
          {editing ? (
            <EnvironmentForm
              environment={editing === 'new' ? null : editing}
              limits={limits}
              onDone={(saved) => {
                setEditing(null);
                if (saved) refresh();
              }}
            />
          ) : (
            <>
              <div className="min-h-[8rem] overflow-y-auto px-6 pt-4">
                {environments.isPending ? (
                  <p className="grid place-items-center py-10">
                    <Spinner className="h-5 w-5 text-blue-600" />
                  </p>
                ) : environments.isError ? (
                  <p role="alert" className="py-8 text-center text-sm text-red-600">
                    {environments.error.message}
                  </p>
                ) : (
                  <ul aria-label="Environments" className="divide-y divide-gray-100">
                    {items.map((environment) => (
                      <li key={environment.id} className="flex flex-wrap items-center gap-3 py-3">
                        <div className="min-w-0 flex-1">
                          <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-gray-900">
                            <span className="truncate">{environment.name}</span>
                            {environment.is_default && (
                              <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[0.6875rem] font-semibold text-blue-600">
                                Default
                              </span>
                            )}
                            <span
                              className={clsx(
                                'rounded-full px-2 py-0.5 text-[0.6875rem] font-semibold',
                                STATUS_CLASS[environment.status] ?? 'bg-gray-100 text-gray-700'
                              )}
                            >
                              {statusLabel(environment.status)}
                            </span>
                          </p>
                          <p className="mt-0.5 text-xs text-gray-500">
                            Python {environment.python_version} &middot; {packagesText(environment.packages.length)}
                          </p>
                          {environment.description && (
                            <p className="mt-0.5 truncate text-xs text-gray-500">{environment.description}</p>
                          )}
                        </div>
                        <div className="flex flex-none items-center gap-1">
                          {!environment.is_default &&
                            environment.status === 'ready' &&
                            can('python_lab.environment.set_default') && (
                              <Button
                                variant="ghost"
                                size="sm"
                                loading={busy === environment.id}
                                onClick={() => void makeDefault(environment)}
                              >
                                Set as default
                              </Button>
                            )}
                          {can('python_lab.environment.edit') && !environment.is_system && (
                            <Button variant="ghost" size="sm" onClick={() => setEditing(environment)}>
                              Edit
                            </Button>
                          )}
                          {can('python_lab.environment.delete') &&
                            !environment.is_default &&
                            !environment.is_system && (
                              <Button
                                variant="ghost"
                                size="sm"
                                className="!text-red-600"
                                onClick={() => setDeleting(environment)}
                              >
                                Delete
                              </Button>
                            )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div className="flex flex-none items-center justify-between gap-2 px-6 pt-4 pb-6">
                {can('python_lab.environment.create') ? (
                  <Button variant="outline" onClick={() => setEditing('new')}>
                    <Plus className="h-4 w-4" /> New environment
                  </Button>
                ) : (
                  <span />
                )}
                <Button variant="outline" onClick={() => onOpenChange(false)}>
                  Close
                </Button>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        title={`Delete ${deleting?.name ?? ''}?`}
        description="Runs that don't name another environment use the default."
        confirmLabel="Delete"
        danger
        busy={busy !== null}
        onConfirm={() => void remove()}
        onCancel={() => setDeleting(null)}
      />
    </>
  );
}

function EnvironmentForm({
  environment,
  limits,
  onDone
}: {
  environment: IEnvironment | null;
  limits: ILimits | null;
  onDone: (saved: boolean) => void;
}): ReactElement {
  const [name, setName] = useState(environment?.name ?? '');
  const [description, setDescription] = useState(environment?.description ?? '');
  const [version, setVersion] = useState(environment?.python_version ?? PYTHON_VERSIONS[0]);
  const [packages, setPackages] = useState((environment?.packages ?? []).join('\n'));
  const [cpu, setCpu] = useState(String(environment?.resource_limits.cpu ?? 1));
  const [memory, setMemory] = useState(String(environment?.resource_limits.memory_mb ?? limits?.memory_mb ?? 512));
  const [timeout, setTimeoutSeconds] = useState(
    String(environment?.resource_limits.timeout_seconds ?? limits?.max_timeout_seconds ?? 10)
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (saving) return;
    const parsed = parsePackages(packages);
    const next: Record<string, string> = {};
    if (!name.trim()) next.name = 'Give the environment a name.';
    if (parsed.problem) next.packages = parsed.problem;
    const numbers = { cpu: Number(cpu), memory_mb: Number(memory), timeout_seconds: Number(timeout) };
    if (!(numbers.cpu > 0)) next.cpu = 'Use a number above 0.';
    if (!(numbers.memory_mb >= 64)) next.memory_mb = 'Use at least 64 MB.';
    if (!(numbers.timeout_seconds >= 1)) next.timeout_seconds = 'Use at least 1 second.';
    if (limits && numbers.memory_mb > limits.memory_mb)
      next.memory_mb = `The workspace allows at most ${limits.memory_mb} MB.`;
    if (limits && numbers.timeout_seconds > limits.max_timeout_seconds) {
      next.timeout_seconds = `The workspace allows at most ${limits.max_timeout_seconds} seconds.`;
    }
    setErrors(next);
    if (Object.keys(next).length) return;

    setSaving(true);
    const body = {
      name: name.trim(),
      description: description.trim() || null,
      python_version: version,
      packages: parsed.packages,
      resource_limits: { ...environment?.resource_limits, ...numbers }
    };
    try {
      if (environment) await updateEnvironment(environment.id, body);
      else await createEnvironment(body);
      toast.success(environment ? `Saved ${body.name}` : `Building ${body.name}`);
      onDone(true);
    } catch (error) {
      if (error instanceof ApiError && Object.keys(error.fields).length) {
        setErrors(error.fields);
      } else if (error instanceof ApiError && error.code === 'name_taken') {
        setErrors({ name: error.message });
      } else {
        toast.error(error);
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={(event) => void submit(event)} className="flex min-h-0 flex-col">
      <div className="min-h-0 space-y-4 overflow-y-auto px-6 pt-4 pb-2">
        <button
          type="button"
          onClick={() => onDone(false)}
          className="flex w-fit items-center gap-1 text-sm font-medium text-blue-600 hover:underline"
        >
          <ChevronLeft className="h-4 w-4" aria-hidden /> All environments
        </button>
        <TextField
          label="Name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          maxLength={100}
          autoFocus
          error={errors.name}
        />
        <div>
          <FieldLabel htmlFor="pylab-env-description">Description</FieldLabel>
          <textarea
            id="pylab-env-description"
            rows={2}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className="w-full resize-y text-sm"
          />
        </div>
        <div className="sm:w-1/2">
          <FieldLabel htmlFor="pylab-env-version">Python version</FieldLabel>
          <Select
            id="pylab-env-version"
            value={version}
            options={PYTHON_VERSIONS.map((item) => ({ value: item, label: item }))}
            onChange={setVersion}
            className="!h-10 !text-sm"
          />
        </div>
        <div>
          <FieldLabel htmlFor="pylab-env-packages">Packages</FieldLabel>
          <textarea
            id="pylab-env-packages"
            rows={4}
            value={packages}
            onChange={(event) => setPackages(event.target.value)}
            placeholder={'One per line, e.g.\nstatsmodels==0.14.4'}
            spellCheck={false}
            className="w-full resize-y font-mono text-sm"
          />
          {errors.packages ? (
            <FieldError>{errors.packages}</FieldError>
          ) : (
            <p className="mt-1.5 text-xs text-gray-500">
              Leave empty for the base set (pandas, NumPy, SciPy, scikit-learn, statsmodels, Polars, Matplotlib,
              seaborn, Plotly). Packages are checked against an allow list.
            </p>
          )}
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <TextField
            label="CPU"
            type="number"
            min={0.1}
            step={0.1}
            value={cpu}
            onChange={(event) => setCpu(event.target.value)}
            error={errors.cpu}
          />
          <TextField
            label="Memory (MB)"
            type="number"
            min={64}
            step={64}
            value={memory}
            onChange={(event) => setMemory(event.target.value)}
            error={errors.memory_mb}
          />
          <TextField
            label="Timeout (seconds)"
            type="number"
            min={1}
            value={timeout}
            onChange={(event) => setTimeoutSeconds(event.target.value)}
            error={errors.timeout_seconds}
          />
        </div>
      </div>
      <div className="flex flex-none justify-end gap-2 px-6 pt-4 pb-6">
        <Button variant="outline" onClick={() => onDone(false)} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" loading={saving}>
          {environment ? 'Save' : 'Create environment'}
        </Button>
      </div>
    </form>
  );
}
