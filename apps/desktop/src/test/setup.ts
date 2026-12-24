import '@testing-library/jest-dom/vitest'
import { vi } from 'vitest'

// Static game data is fetched from Riot's CDNs at runtime; tests must stay
// deterministic and offline, so every request fails and components render
// their raw-id fallbacks. gameData.test.ts installs its own success mocks.
// Deliberately a plain function (not a vi.fn) so mock-restore hooks ignore it.
vi.stubGlobal('fetch', () => Promise.reject(new Error('network disabled in tests')))
