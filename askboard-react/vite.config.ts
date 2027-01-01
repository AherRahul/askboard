/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { framePolicy } from './dev/frame-policy';

export default defineConfig(({ mode }) => {
  // The FastAPI server (docker compose in ../askboard-server): DV_API_TARGET from the shell or .env.
  const env = loadEnv(mode, process.cwd(), '');
  const apiTarget = env.DV_API_TARGET || 'http://127.0.0.1:8000';

  return {
    root: '.',
    // framePolicy: which sites may show each page in a frame (dev/frame-policy.ts).
    plugins: [react(), tailwindcss(), framePolicy(apiTarget)],

    server: {
      port: 5173,
      strictPort: true,
      // IPv4 loopback: "localhost" alone binds only [::1] on this machine, and the PDF worker's Chromium, inside
      // Docker, reaches the host through host.docker.internal, which is IPv4. Browsers fall back from ::1 to
      // 127.0.0.1 by themselves. Not `true`: that would open the dev server to the local network.
      host: '127.0.0.1',
      // The app runs on several hosts: localhost (website), app.localhost (sign-up and sign-in) and
      // <workspace>.localhost (each workspace). Browsers send *.localhost to this machine by themselves.
      // host.docker.internal: the PDF worker's Chromium, inside Docker, opens the print page this way.
      allowedHosts: ['.localhost', 'host.docker.internal'],
      proxy: {
        // The API tells workspaces apart by the Host header, so the proxy must keep it (no changeOrigin).
        '/api': { target: apiTarget, changeOrigin: false, xfwd: true },
        // AI clients (phase 09): the MCP server, OAuth sign-in and its discovery documents, on each workspace host.
        // Only the OAuth documents: the website's /.well-known/security.txt (plan 12, 3.34) is a static file.
        '/mcp': { target: apiTarget, changeOrigin: false, xfwd: true },
        '/oauth': { target: apiTarget, changeOrigin: false, xfwd: true },
        '^/\\.well-known/oauth-': { target: apiTarget, changeOrigin: false, xfwd: true }
      }
    },

    build: {
      outDir: './build'
    },

    test: {
      environment: 'jsdom',
      include: ['src/**/*.test.{ts,tsx}'],
      setupFiles: ['./src/test-setup.ts'],
      // The whole suite runs its jsdom files side by side, and then a few render-heavy tests (the schedule
      // picker, the crowded beeswarm) take over the default 5 s although they need about 1 s on their own.
      testTimeout: 15_000
    }
  };
});
