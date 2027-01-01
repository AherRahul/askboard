/**
 * A stand-in for a customer's website that embeds a dashboard (plan 06, 4.4), for manual checks and the
 * Playwright embed tests. Development only: nothing here is part of the built app.
 *
 *   npm run embed:host
 *
 * serves the same page on two addresses, http://localhost:4100 and http://localhost:4200, so one can be an
 * embed's trusted site and the other not.
 *
 *   GET  /dev/embed-test.html   the host page (dev/embed-test.html; it explains its own settings)
 *   POST /dev/token             signs a viewer token the way the customer's server would: a JWT, HS256,
 *                               keyed with the embed's secret. Body: {secret, rows, filters?, seconds?}
 *   GET  /health                for Playwright's webServer check
 *
 * The secret comes with each request (the page has it from its own address), so nothing is stored here.
 * Like jsonwebtoken and PyJWT, the HMAC key is the secret's text, which is what the API checks against.
 */
import { createHmac } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { fileURLToPath } from 'node:url';

const PORTS = [4100, 4200];
const PAGE = fileURLToPath(new URL('./embed-test.html', import.meta.url));
const DAY_S = 24 * 60 * 60;

const base64url = (text) => Buffer.from(text).toString('base64url');

/** A signed JWT for these claims. */
function sign(secret, claims) {
  const input = `${base64url(JSON.stringify({ alg: 'HS256', typ: 'JWT' }))}.${base64url(JSON.stringify(claims))}`;
  return `${input}.${createHmac('sha256', secret).update(input).digest('base64url')}`;
}

async function readJson(req) {
  let text = '';
  for await (const chunk of req) {
    text += chunk;
    if (text.length > 100_000) throw new Error('too large');
  }
  return JSON.parse(text || '{}');
}

function send(res, status, type, body) {
  res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store' });
  res.end(body);
}

/** The customer's server: checks nothing about the visitor (a real one would sign them in first). */
async function token(req, res) {
  let body;
  try {
    body = await readJson(req);
  } catch {
    return send(res, 400, 'application/json', JSON.stringify({ error: 'The body is not JSON.' }));
  }
  const { secret, rows, filters, seconds } = body;
  if (typeof secret !== 'string' || !secret || typeof rows !== 'object' || rows === null) {
    return send(res, 400, 'application/json', JSON.stringify({ error: 'Send {secret, rows}.' }));
  }
  const now = Math.floor(Date.now() / 1000);
  const lifetime = Math.min(Math.max(Number(seconds) || 3600, 5), DAY_S);
  const claims = { rows, iat: now, exp: now + lifetime, ...(filters ? { filters } : {}) };
  send(res, 200, 'application/json', JSON.stringify({ token: sign(secret, claims), exp: claims.exp }));
}

async function handle(req, res) {
  const path = (req.url ?? '/').split('?')[0];
  if (req.method === 'GET' && (path === '/' || path === '/dev/embed-test.html')) {
    return send(res, 200, 'text/html; charset=utf-8', await readFile(PAGE));
  }
  if (req.method === 'GET' && path === '/health') return send(res, 200, 'text/plain', 'ok');
  if (req.method === 'POST' && path === '/dev/token') return token(req, res);
  send(res, 404, 'text/plain', 'Not found');
}

for (const port of PORTS) {
  // Loopback only: this signs anything it is sent, so it stays off the network.
  createServer((req, res) => {
    handle(req, res).catch((error) => send(res, 500, 'text/plain', String(error)));
  }).listen(port, '127.0.0.1', () => console.log(`Embed test host on http://localhost:${port}/dev/embed-test.html`));
}
