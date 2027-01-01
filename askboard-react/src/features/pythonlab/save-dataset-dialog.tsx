/**
 * Save Dataset from a Python output (plan 11, 3.17 and 4.10).
 *
 *   ≡ DATASET
 *   Save Dataset
 *   Keep this run's output as a dataset, ready for charts and boards.
 *   Dataset Name *  [Revenue By Region]          (from the output name)
 *   Description and context
 *   Query Mode  (●) Snapshot of this run  [DuckDB & Parquet]  ...the one fixed card
 *   Dataset Shape                       12 rows • 2 columns   [month] [orders]
 *   [Cancel]                                                  [+ Save Dataset]
 *
 * POST /python-lab/artifacts/{id}/dataset; then phase 03's toast and its "Create Chart" prompt.
 */
import { useQueryClient } from '@tanstack/react-query';
import { Check, Database, Layers, Plus } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldLabel, TextField } from '../../shared/ui/field';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { DATASETS_KEY } from '../datasets/datasets-api';
import { IArtifact, saveArtifactDataset } from './pythonlab-api';
import { datasetNameFrom, MONO_STACK, shapeText } from './pythonlab-logic';

/** The fixed Query Mode card's text (3.17). */
export const SNAPSHOT_TEXT =
  "The DataFrame from this run is saved as Parquet. Charts query it with DuckDB, so Python doesn't run again. It stays as it is until you run the script and save again, or until an automation with a Python step refreshes it on a schedule.";

interface ISaveDatasetDialogProps {
  /** The table output to save; null keeps the dialog closed. */
  artifact: IArtifact | null;
  onClose: () => void;
}

export default function SaveDatasetDialog({ artifact, onClose }: ISaveDatasetDialogProps): ReactElement {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [nameError, setNameError] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!artifact) return;
    setName(datasetNameFrom(artifact.name));
    setDescription('');
    setNameError(null);
    setFailure(null);
  }, [artifact]);

  const save = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const clean = name.trim();
    if (!artifact || !clean || saving) return;
    setSaving(true);
    setFailure(null);
    try {
      const dataset = await saveArtifactDataset(artifact.id, { name: clean, description: description.trim() || null });
      onClose();
      void queryClient.invalidateQueries({ queryKey: DATASETS_KEY });
      toast.success(`Dataset "${dataset.name}" saved successfully!`);
      toast.action('Create a visual chart from your new dataset?', {
        label: 'Create Chart',
        onClick: () => navigate(`/app/charts/new/edit?chart_type=table&dataset_id=${dataset.id}`)
      });
    } catch (error) {
      if (error instanceof ApiError && (error.code === 'name_taken' || error.fields.name)) {
        setNameError(error.fields.name ?? error.message);
      } else if (error instanceof ApiError && (error.status === 410 || error.code === 'not_a_table')) {
        setFailure(error.message);
      } else {
        toast.error(error);
      }
    } finally {
      setSaving(false);
    }
  };

  const columns = artifact?.schema ?? [];
  return (
    <Dialog open={artifact !== null} onOpenChange={(open) => !open && !saving && onClose()}>
      <DialogContent title="Save Dataset" bare width="max-w-[35rem]">
        <form onSubmit={(event) => void save(event)} className="flex min-h-0 flex-col">
          <div className="min-h-0 overflow-y-auto px-6 pt-6 pb-2">
            <p className="flex items-center gap-1.5 text-xs font-bold tracking-[0.12em] text-blue-600 uppercase">
              <Database className="h-3.5 w-3.5" aria-hidden />
              Dataset
            </p>
            <DialogTitle className="mt-1.5 text-[1.375rem] font-bold text-gray-900">Save Dataset</DialogTitle>
            <DialogDescription className="mt-1 text-sm text-gray-500">
              Keep this run&apos;s output as a dataset, ready for charts and boards.
            </DialogDescription>

            <div className="mt-5 space-y-4">
              <TextField
                label="Dataset Name *"
                value={name}
                onChange={(event) => {
                  setName(event.target.value);
                  setNameError(null);
                }}
                maxLength={255}
                autoFocus
                error={nameError ?? undefined}
              />
              <div>
                <FieldLabel htmlFor="pylab-dataset-description">Description and context</FieldLabel>
                <textarea
                  id="pylab-dataset-description"
                  rows={2}
                  maxLength={2000}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="Describe metrics, transformations, and purpose of this dataset..."
                  className="w-full resize-y text-sm"
                />
              </div>

              <div>
                <FieldLabel>Query Mode</FieldLabel>
                <div
                  role="radio"
                  aria-checked
                  aria-label="Snapshot of this run"
                  className="flex items-start gap-3 rounded-xl border border-blue-600 bg-blue-50/60 p-4 ring-1 ring-blue-600"
                >
                  <span className="mt-0.5 grid h-5 w-5 flex-none place-items-center rounded-full bg-blue-600 text-white">
                    <Check className="h-3.5 w-3.5" strokeWidth={3} aria-hidden />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-2">
                      <Layers className="h-4 w-4 text-blue-600" aria-hidden />
                      <span className="text-sm font-bold text-gray-900">Snapshot of this run</span>
                      <span
                        style={{ fontFamily: MONO_STACK }}
                        className="rounded bg-blue-100 px-1.5 py-0.5 text-[0.6875rem] font-semibold text-blue-700"
                      >
                        DuckDB &amp; Parquet
                      </span>
                    </span>
                    <span className="mt-1.5 block text-xs leading-relaxed text-gray-600">{SNAPSHOT_TEXT}</span>
                  </span>
                </div>
              </div>

              <div className="rounded-xl border border-gray-200 bg-gray-50 p-4">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-sm font-semibold text-gray-900">Dataset Shape</span>
                  <span style={{ fontFamily: MONO_STACK }} className="text-xs text-gray-600">
                    {shapeText(artifact?.row_count ?? 0, columns.length)}
                  </span>
                </div>
                {columns.length > 0 && (
                  <ul aria-label="Columns" className="mt-2.5 flex flex-wrap gap-1.5">
                    {columns.map((column) => (
                      <li
                        key={column.name}
                        style={{ fontFamily: MONO_STACK }}
                        className="rounded border border-gray-200 bg-white px-1.5 py-0.5 text-[0.6875rem] text-gray-700"
                      >
                        {column.name}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {failure && (
                <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {failure}
                </p>
              )}
            </div>
          </div>
          <div className="flex flex-none items-center justify-between gap-3 px-6 pt-4 pb-6">
            <Button variant="outline" onClick={onClose} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim()} loading={saving}>
              {!saving && <Plus className="h-4 w-4" />}
              {saving ? 'Saving...' : 'Save Dataset'}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
