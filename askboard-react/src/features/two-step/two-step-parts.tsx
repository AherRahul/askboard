/**
 * Pieces the two-step screens share (plan 07, 3.23 and 3.24): the QR code, the 6-digit code input, the
 * setup box (QR, key written out, code, "Turn on") and the recovery codes list shown once.
 *
 * User Settings and the forced setup at sign-in both use the setup box and the recovery codes, so the
 * two look and behave the same.
 */
import QRCode from 'qrcode';
import { Check, Copy, Download } from 'lucide-react';
import { forwardRef, ReactElement, ReactNode, useEffect, useState } from 'react';
import { PRODUCT_NAME } from '../../shared/brand';
import { Button } from '../../shared/ui/button';
import { FieldError, ITextInputProps, TextInput } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { cleanCode, CODE_LENGTH, recoveryCodesFile, recoveryCodesFileName } from './two-step-logic';

// ── QR code ─────────────────────────────────────────────────────────────────────────────────────

/**
 * The otpauth:// address as a QR code, drawn here in the browser (the secret never goes to another
 * service). An <img> of the SVG, so nothing is injected into the page.
 */
export function QrCode({ value }: { value: string }): ReactElement {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    QRCode.toString(value, {
      type: 'svg',
      margin: 1,
      errorCorrectionLevel: 'M',
      color: { dark: '#111827', light: '#ffffff' }
    })
      .then((svg) => {
        if (live) setSrc(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`);
      })
      .catch(() => {
        if (live) setSrc(null);
      });
    return () => {
      live = false;
    };
  }, [value]);
  if (!src) return <Skeleton className="mx-auto h-[200px] w-[200px] rounded-md" />;
  return (
    <img
      src={src}
      width={200}
      height={200}
      alt="QR code to scan with your authenticator app"
      data-testid="two-step-qr"
      className="mx-auto h-[200px] w-[200px] rounded-md border border-gray-200 bg-white p-2"
    />
  );
}

// ── The code input ──────────────────────────────────────────────────────────────────────────────

interface ICodeInputProps extends Omit<ITextInputProps, 'value' | 'onChange'> {
  value: string;
  onChange: (code: string) => void;
  /** Called once six digits are in (the sign-in card submits by itself). */
  onComplete?: (code: string) => void;
}

/** Six digits, monospace, the phone's number pad, and the browser's one-time-code autofill. */
export const CodeInput = forwardRef<HTMLInputElement, ICodeInputProps>(function CodeInput(
  { value, onChange, onComplete, className, ...rest },
  ref
): ReactElement {
  return (
    <TextInput
      ref={ref}
      value={value}
      onChange={(event) => {
        const code = cleanCode(event.target.value);
        onChange(code);
        if (code.length === CODE_LENGTH && code !== value) onComplete?.(code);
      }}
      inputMode="numeric"
      autoComplete="one-time-code"
      placeholder="123456"
      maxLength={CODE_LENGTH + 1}
      spellCheck={false}
      className={`font-mono tracking-[0.25em] ${className ?? ''}`}
      {...rest}
    />
  );
});

// ── Setting it up ───────────────────────────────────────────────────────────────────────────────

export interface ISetupSecret {
  /** The key in groups of 4, for typing into the app by hand. */
  secret: string;
  otpauth_uri: string;
}

/**
 * The QR code, the key under it, and the row with the code input and "Turn on" (3.23 "Setting up").
 * `onTurnOn` throws nothing: the caller shows its own error through `error`.
 */
export function SetupBox({
  setup,
  intro,
  error,
  busy,
  onTurnOn,
  onCancel
}: {
  setup: ISetupSecret;
  intro: ReactNode;
  error?: string;
  busy: boolean;
  onTurnOn: (code: string) => void;
  onCancel?: () => void;
}): ReactElement {
  const [code, setCode] = useState('');
  return (
    <div className="space-y-4">
      <p className="text-sm leading-relaxed text-gray-600">{intro}</p>
      <QrCode value={setup.otpauth_uri} />
      <p className="text-center text-xs text-gray-500">
        Can&apos;t scan it? Type this key into the app:
        <span
          data-testid="two-step-key"
          className="mt-1 block font-mono text-sm tracking-wide break-all text-gray-900 select-all"
        >
          {setup.secret}
        </span>
      </p>
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          onTurnOn(code);
        }}
      >
        <label htmlFor="two-step-setup-code" className="sr-only">
          Code from your authenticator app
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <div className="min-w-[9rem] flex-1">
            <CodeInput id="two-step-setup-code" value={code} onChange={setCode} invalid={Boolean(error)} autoFocus />
          </div>
          <Button type="submit" loading={busy} disabled={code.length !== CODE_LENGTH}>
            Turn on
          </Button>
          {onCancel && (
            <Button variant="ghost" onClick={onCancel} disabled={busy}>
              Cancel
            </Button>
          )}
        </div>
        <FieldError>{error}</FieldError>
      </form>
    </div>
  );
}

// ── Recovery codes, shown once ──────────────────────────────────────────────────────────────────

/** "Two-step sign-in is on.", the ten codes, Copy / Download .txt / "I've saved them" (3.23). */
export function RecoveryCodes({
  codes,
  account,
  title = 'Two-step sign-in is on.',
  onDone
}: {
  codes: string[];
  account: string;
  title?: string;
  onDone: () => void;
}): ReactElement {
  const [copied, setCopied] = useState(false);
  const copy = (): void => {
    navigator.clipboard
      .writeText(codes.join('\n'))
      .then(() => {
        setCopied(true);
        toast.success('Recovery codes copied');
      })
      .catch((error: unknown) => toast.error(error));
  };
  const download = (): void => {
    const blob = new Blob([recoveryCodesFile(codes, account, PRODUCT_NAME, new Date())], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = recoveryCodesFileName(PRODUCT_NAME);
    link.click();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="space-y-3" data-testid="recovery-codes">
      <p className="flex items-center gap-1.5 text-sm font-semibold text-green-700">
        <Check className="h-4 w-4" aria-hidden />
        {title}
      </p>
      <div>
        <p className="font-semibold text-gray-900">Recovery codes</p>
        <p className="mt-0.5 text-sm text-gray-600">
          Use each one once, in place of a code from your phone. Keep them in a password manager or on paper, not only
          on the phone itself.
        </p>
      </div>
      <ul className="grid grid-cols-2 gap-x-6 gap-y-1.5 rounded-md border border-gray-200 bg-gray-50 px-4 py-3 font-mono text-sm text-gray-900">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={copy}>
          {copied ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />}
          Copy
        </Button>
        <Button variant="outline" size="sm" onClick={download}>
          <Download className="h-4 w-4" aria-hidden />
          Download .txt
        </Button>
        <Button size="sm" onClick={onDone} className="ml-auto">
          I&apos;ve saved them
        </Button>
      </div>
    </div>
  );
}
