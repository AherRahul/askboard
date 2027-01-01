/**
 * /tv (plan 06, 3.14 and 3.15): the page a TV opens. No sign-in.
 *
 * Without a device token it shows a 6-character code and how to add the TV, and polls the code's claim every
 * 3 seconds; a code that runs out (10 minutes) is replaced by itself. Once someone adds the TV, the claim hands
 * over the device token, which the TV keeps in local storage, and the page plays the TV's boards.
 * Removing the TV (or "Connect a TV" on another one) sends it back here with a new code.
 */
import { ReactElement, useCallback, useEffect, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { rootUrl } from '../../shared/hosts';
import { claimTv, newTvCode, TvCode } from './tv-api';
import { CODE_LENGTH } from './tv-logic';
import { TvPlayback } from './tv-playback';

const TOKEN_KEY = 'dv:tv:device';
const CLAIM_EVERY_MS = 3000;
const RETRY_MS = 5000;

function storedToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

function storeToken(token: string | null): void {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Private mode: the TV pairs again after a reload.
  }
}

export default function TvPage(): ReactElement {
  const [token, setToken] = useState<string | null>(storedToken);

  useEffect(() => {
    document.title = 'TV | Askboard';
  }, []);

  const paired = useCallback((next: string) => {
    storeToken(next);
    setToken(next);
  }, []);
  const revoked = useCallback(() => {
    storeToken(null);
    setToken(null);
  }, []);

  return token ? <TvPlayback token={token} onRevoked={revoked} /> : <Pairing onPaired={paired} />;
}

function Pairing({ onPaired }: { onPaired: (token: string) => void }): ReactElement {
  const [code, setCode] = useState<TvCode | null>(null);
  const [offline, setOffline] = useState(false);

  // A code: asked for at once, again when one runs out, and every few seconds while there is no connection.
  useEffect(() => {
    if (code) return;
    let stopped = false;
    let timer = 0;
    const ask = (): void => {
      newTvCode()
        .then((next) => {
          if (stopped) return;
          setCode(next);
          setOffline(false);
        })
        .catch(() => {
          if (stopped) return;
          setOffline(true);
          timer = window.setTimeout(ask, RETRY_MS);
        });
    };
    ask();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [code]);

  // The claim, every 3 seconds, until someone adds the TV or the code runs out.
  useEffect(() => {
    if (!code) return;
    const runsOut = Date.now() + code.expires_in * 1000;
    let stopped = false;
    const poll = window.setInterval(() => {
      if (Date.now() >= runsOut) {
        setCode(null);
        return;
      }
      claimTv(code.claim)
        .then((token) => {
          if (stopped) return;
          setOffline(false);
          if (token) onPaired(token);
        })
        .catch((error: unknown) => {
          if (stopped) return;
          if (error instanceof ApiError && (error.code === 'code_expired' || error.code === 'code_not_found')) {
            setCode(null);
          } else if (error instanceof ApiError && error.status === 0) setOffline(true);
        });
    }, CLAIM_EVERY_MS);
    return () => {
      stopped = true;
      window.clearInterval(poll);
    };
  }, [code, onPaired]);

  const host = new URL(rootUrl('/')).host;
  const characters = code ? [...code.code] : Array.from({ length: CODE_LENGTH }, () => '');

  return (
    <main className="grid min-h-dvh place-items-center bg-[#f0f3f8] px-6 py-10 text-gray-900">
      <div className="flex flex-col items-center">
        <h1 className="text-base font-semibold text-gray-600 sm:text-lg">Askboard on this TV</h1>
        <div
          role="group"
          aria-label={code ? `Code ${code.code.split('').join(' ')}` : 'Getting a code'}
          className="mt-8 flex gap-2.5 sm:gap-4"
        >
          {characters.map((character, index) => (
            <span
              key={index}
              aria-hidden
              className="grid h-[4.5rem] w-[3.25rem] place-items-center rounded-2xl border border-gray-200 bg-white font-mono text-[2.5rem] font-bold sm:h-[11rem] sm:w-[8.25rem] sm:text-[6rem]"
            >
              {character}
            </span>
          ))}
        </div>
        <p role="status" className="mt-4 h-6 text-sm text-gray-500 sm:text-base">
          {offline ? 'No connection. Trying again...' : code ? '' : 'Getting a code...'}
        </p>
        <ol className="mt-4 list-decimal space-y-2 pl-6 text-base text-gray-600 sm:text-[1.25rem]">
          <li>
            On another device, go to <strong className="font-semibold text-gray-900">{host}</strong>
          </li>
          <li>
            Go to <strong className="font-semibold text-gray-900">Boards → TV screens</strong> and press{' '}
            <strong className="font-semibold text-gray-900">Add a TV</strong>
          </li>
          <li>Type this code</li>
        </ol>
      </div>
    </main>
  );
}
