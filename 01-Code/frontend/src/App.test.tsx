import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { installFakeApi } from './test/fakeApi'

async function waitForUser(): Promise<void> {
  expect(await screen.findByText('Ada Lovelace (employee)')).toBeVisible()
}

describe('App shell routing', () => {
  beforeEach(() => {
    window.location.hash = ''
    installFakeApi()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
  })

  it('renders the list page and shows who is signed in', async () => {
    render(<App />)

    expect(
      await screen.findByRole('heading', { level: 1, name: /support tickets/i }),
    ).toBeInTheDocument()
    await waitForUser()
  })

  it('renders the detail page for a ticket route', async () => {
    window.location.hash = '#/tickets/7'
    render(<App />)

    expect(await screen.findByRole('heading', { level: 1, name: /laptop does not start/i })).toBeInTheDocument()
  })

  it('renders not found with a link back for an unknown route', async () => {
    window.location.hash = '#/unknown'
    render(<App />)

    expect(
      await screen.findByRole('heading', { level: 1, name: /page not found/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /return to tickets/i })).toHaveAttribute('href', '#/')
  })

  it('focuses the page heading when the route changes', async () => {
    render(<App />)

    const listHeading = await screen.findByRole('heading', { level: 1, name: /support tickets/i })
    expect(listHeading).not.toHaveFocus()

    act(() => {
      window.location.hash = '#/tickets/7'
      window.dispatchEvent(new Event('hashchange'))
    })

    const detailHeading = await screen.findByRole('heading', { level: 1, name: /laptop does not start/i })
    expect(detailHeading).toHaveFocus()
  })

  it('uses the skip link to focus main without changing the hash', async () => {
    const user = userEvent.setup()
    render(<App />)
    await waitForUser()

    await user.click(screen.getByRole('link', { name: /skip to main content/i }))

    expect(screen.getByRole('main')).toHaveFocus()
    expect(window.location.hash).toBe('')
  })
})
