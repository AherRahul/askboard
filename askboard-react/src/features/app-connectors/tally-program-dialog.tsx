/**
 * "Get the Tally program" (plan 13, 3.15), from a TallyPrime connection's card: three numbered steps, a teal
 * "Download for Windows" button and the key note. Each download makes a new key for this one connection and
 * stops the old one (POST /connections/{id}/tally-program).
 */
import { Download } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { downloadTallyProgram } from './app-connectors-api';
import { TALLY_DOWNLOAD, TALLY_DOWNLOADED, TALLY_KEY_NOTE, TALLY_STEPS, TALLY_TITLE } from './app-connectors-logic';

interface ITallyProgramDialogProps {
  connection: { id: number; name: string } | null;
  onClose: () => void;
  /** Downloaded: the card moves to "Waiting for the Tally program". */
  onDownloaded: () => void;
}

export default function TallyProgramDialog({
  connection,
  onClose,
  onDownloaded
}: ITallyProgramDialogProps): ReactElement {
  const [downloading, setDownloading] = useState(false);

  const download = async (): Promise<void> => {
    if (!connection) return;
    setDownloading(true);
    try {
      await downloadTallyProgram(connection.id);
      toast.success(TALLY_DOWNLOADED);
      onDownloaded();
    } catch (error) {
      toast.error(error);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <Dialog open={connection !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent title={TALLY_TITLE} description={connection?.name} width="max-w-[34rem]">
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-2">
          <ol className="space-y-3">
            {TALLY_STEPS.map((step, index) => (
              <li key={step} className="flex items-start gap-3 text-sm leading-snug text-gray-800">
                <span className="grid h-6 w-6 flex-none place-items-center rounded-full bg-teal-600 text-xs font-bold text-white">
                  {index + 1}
                </span>
                <span className="pt-0.5">{step}</span>
              </li>
            ))}
          </ol>
          <p className="mt-4 rounded-lg border border-gray-200 bg-gray-50 px-3.5 py-3 text-[0.8125rem] leading-snug text-gray-600">
            {TALLY_KEY_NOTE}
          </p>
        </div>
        <div className="flex flex-none justify-end gap-2 border-t border-gray-200 px-6 py-3">
          <Button variant="soft" onClick={onClose}>
            Close
          </Button>
          <Button
            loading={downloading}
            onClick={() => void download()}
            className="bg-teal-600! hover:bg-teal-700! disabled:bg-teal-600/50!"
          >
            <Download className="h-4 w-4" aria-hidden />
            {TALLY_DOWNLOAD}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
