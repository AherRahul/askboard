/**
 * Clear the local API's rate-limit counters (and sign-in lockouts) in Redis.
 *
 * The suite signs in some thirty times in two minutes, signs up and asks for reset emails on every
 * run, and the API limits all of these (plan 00, 4.8): 20 sign-ins a minute per IP, 5 sign-ups and
 * 5 reset emails an hour. Tests clear the counters instead of waiting the windows out. Development
 * stack only: it talks to the compose project in ../askboard-server.
 */
import { execSync } from 'node:child_process';
import path from 'node:path';

const SERVER_DIR = path.resolve(import.meta.dirname, '..', '..', 'askboard-server');

export function clearLimits(patterns: string[]): void {
  const loop = patterns.map((pattern) => `redis-cli --scan --pattern '${pattern}' | xargs -r redis-cli del > /dev/null`).join('; ');
  try {
    execSync(`docker compose exec -T redis sh -c "${loop}"`, { cwd: SERVER_DIR, stdio: 'pipe' });
  } catch (error) {
    console.warn(`Couldn't clear the API's rate limits (is docker compose up in ${SERVER_DIR}?):`, (error as Error).message.split('\n')[0]);
  }
}
