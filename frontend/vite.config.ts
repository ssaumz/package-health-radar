import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ command }) => {
  // Vercel (or VITE_STATIC=true) builds a standalone site that opens on sample data.
  const isStatic = Boolean(process.env.VERCEL) || process.env.VITE_STATIC === 'true';
  process.env.VITE_STATIC = String(isStatic);

  // On Vercel the API is a service of the same project (vercel.json), so it is on this origin.
  if (process.env.VERCEL && process.env.VITE_API_URL === undefined) process.env.VITE_API_URL = '/';
  const apiUrl = (process.env.VITE_API_URL ?? '').trim();
  if (apiUrl && !apiUrl.startsWith('/')) {
    // Sign-in and quotas use same-site cookies, so the API must be on the dashboard's own origin.
    throw new Error('VITE_API_URL must be a path such as "/", with a rewrite to the backend. See README.');
  }

  return {
    plugins: [react()],
    base: command === 'serve' || isStatic ? '/' : '/static/dashboard-dist/',
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: { '/api': 'http://127.0.0.1:8000' },
    },
    build: {
      outDir: isStatic ? 'dist' : '../static/dashboard-dist',
      emptyOutDir: true,
    },
  };
});
