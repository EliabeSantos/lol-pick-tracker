declare global {
  interface Window {
    __TAURI__: {
      updater: {
        checkForUpdates: () => Promise<{ updateAvailable: boolean } | null>
        downloadUpdate: () => Promise<void>
      }
      version: string
    }
  }
}
