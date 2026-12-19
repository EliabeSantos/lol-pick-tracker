import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// Vite configuration for the desktop frontend.
// `base: './'` keeps asset URLs relative so the app also works when loaded
// from the Tauri custom protocol (tauri://) instead of the dev server.
export default defineConfig({
  plugins: [react()],
  base: './',
  clearScreen: false,
  server: {
    port: 5173,
    strictPort: true,
    watch: {
      ignored: ['**/src-tauri/**', '**/target/**'],
    },
  },
  build: {
    target: 'es2022',
    outDir: 'dist',
    emptyOutDir: true,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['src/test/setup.ts'],
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    css: false,
    restoreMocks: true,
  },
})
