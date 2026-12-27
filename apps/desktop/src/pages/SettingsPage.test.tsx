import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import SettingsPage from './SettingsPage'
import { coreRequest } from '../services/coreClient'
import type { AppSettings } from '../types/core'

vi.mock('../services/coreClient', () => ({
  coreRequest: vi.fn(),
}))

const mockedRequest = vi.mocked(coreRequest)

const SETTINGS: AppSettings = {
  app_version: '0.1.0',
  data_dir: '/home/user/.local/share/lol-pick-tracker',
  db_path: '/home/user/.local/share/lol-pick-tracker/pick_tracker.db',
  user_puuid: null,
  collector: 'none',
  collector_running: false,
  lcu: {
    lockfile_path: '/home/user/LeagueClient/lockfile',
    lockfile_found: false,
    running: false,
  },
}

beforeEach(() => {
  mockedRequest.mockResolvedValue(SETTINGS)
})

describe('SettingsPage', () => {
  it('loads settings from the core', async () => {
    render(<SettingsPage />)
    expect(await screen.findByTestId('app-version')).toHaveTextContent('0.1.0')
    expect(mockedRequest).toHaveBeenCalledWith('settings.get', {})
  })

  it('shows the data storage location', async () => {
    render(<SettingsPage />)
    expect(await screen.findByTestId('data-dir')).toHaveTextContent('/home/user/.local/share')
    expect(screen.getByTestId('db-path')).toHaveTextContent('pick_tracker.db')
  })

  it('shows the league client connection status', async () => {
    render(<SettingsPage />)
    expect(await screen.findByTestId('lcu-status')).toHaveTextContent('not detected')
  })

  it('shows a running league client when the lockfile exists', async () => {
    mockedRequest.mockResolvedValue({
      ...SETTINGS,
      lcu: { ...SETTINGS.lcu, lockfile_found: true, running: true },
    })
    render(<SettingsPage />)
    expect(await screen.findByTestId('lcu-status')).toHaveTextContent('detected')
  })

  it('saves the edited configuration', async () => {
    const user = userEvent.setup()
    render(<SettingsPage />)
    await screen.findByTestId('app-version')

    await user.type(screen.getByLabelText('Your PUUID'), 'abc-puuid')
    await user.selectOptions(screen.getByLabelText('Event collector'), 'mock')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))

    expect(await screen.findByText('Saved')).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('settings.update', {
      user_puuid: 'abc-puuid',
      collector: 'mock',
    })
  })

  it('clears the puuid when the field is emptied', async () => {
    const user = userEvent.setup()
    mockedRequest.mockResolvedValue({ ...SETTINGS, user_puuid: 'existing-puuid' })
    render(<SettingsPage />)
    const input = (await screen.findByLabelText('Your PUUID')) as HTMLInputElement
    expect(input.value).toBe('existing-puuid')

    await user.clear(input)
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByText('Saved')).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('settings.update', {
      user_puuid: null,
      collector: 'none',
    })
  })

  it('surfaces save errors', async () => {
    const user = userEvent.setup()
    mockedRequest.mockImplementation((async (method: string) => {
      if (method === 'settings.update') throw new Error('write failed')
      return SETTINGS
    }) as never)

    render(<SettingsPage />)
    await screen.findByTestId('app-version')
    await user.type(screen.getByLabelText('Your PUUID'), 'test-puuid')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('write failed')
  })
})
