/** Copying addresses, code and secrets from the share dialog. */
import { toast } from '../../shared/ui/toast';

/** Copy text; says so in a toast when given a message. */
export async function copyText(text: string, done?: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    if (done) toast.success(done);
    return true;
  } catch {
    toast.error('Couldn’t copy. Select the text and copy it yourself.');
    return false;
  }
}
