import { expect, test, type Page } from '@playwright/test'

async function signIn(page: Page, email: string) {
  await page.goto('/')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(process.env.E2E_PASSWORD ?? '')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

/** Independent of the application: counts Monday to Friday minutes in UTC. */
function countWeekdayMinutes(start: string, minutes: number): number {
  let current = Date.parse(start)
  for (let left = minutes; left > 0; current += 60_000) {
    const day = new Date(current).getUTCDay()
    if (day !== 0 && day !== 6) left -= 1
  }
  return current
}

async function expectCounts(page: Page, counts: Record<string, number>) {
  const dashboard = page.getByRole('region', { name: 'SLA dashboard' })
  for (const [label, value] of Object.entries(counts)) {
    await expect(dashboard.getByRole('listitem').filter({ hasText: new RegExp(`^${label} \\d`) })).toHaveText(`${label} ${value}`)
  }
}

const shot = (page: Page, name: string) =>
  process.env.E2E_SHOTS ? page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png` }) : undefined

test('employee: dashboard, overdue label, new ticket with due date, resolving ends overdue', async ({ page }) => {
  await signIn(page, 'asha@example.com')
  await expectCounts(page, { Total: 3, Open: 2, 'In progress': 0, Resolved: 1, Closed: 0, Overdue: 1 })
  await expect(page.getByText('high 24 h, medium 72 h, low 120 h')).toBeVisible()

  const card = (title: string) => page.getByRole('article').filter({ hasText: title })
  await expect(card('Server room too warm').getByText('Overdue')).toBeVisible()
  await expect(card('Request a headset').getByText('Overdue')).toHaveCount(0)
  await expect(card('Old password reset').getByText('Overdue')).toHaveCount(0)
  await expect(card('VPN drops')).toHaveCount(0)
  await shot(page, '20-dashboard-employee')

  await page.getByRole('textbox', { name: 'Title' }).fill('Mouse stopped working')
  await page.getByRole('textbox', { name: 'Description' }).fill('Since this morning.')
  await page.getByLabel('Priority', { exact: true }).selectOption('high')
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && r.url().endsWith('/tickets')),
    page.getByRole('button', { name: 'Create ticket' }).click(),
  ])
  const created = await response.json()
  const expectedDue = countWeekdayMinutes(created.created_at, 24 * 60)
  expect(Math.abs(Date.parse(created.due_at) - expectedDue)).toBeLessThan(60_000)
  await expectCounts(page, { Total: 4, Open: 3, Overdue: 1 })
  await page.getByText('Ticket created:').getByRole('link').click()
  await expect(page.getByRole('region', { name: 'Details' }).locator('time').first()).toHaveAttribute('datetime', created.due_at)
  await shot(page, '21-new-ticket-due-date')

  await page.getByRole('link', { name: 'Back to all tickets' }).click()
  await page.getByRole('link', { name: 'Server room too warm' }).click()
  const details = page.getByRole('region', { name: 'Details' })
  await expect(details.getByText('Overdue')).toBeVisible()
  await shot(page, '22-overdue-detail')
  for (const status of ['in_progress', 'resolved']) {
    await page.getByLabel('New status').selectOption(status)
    await page.getByRole('button', { name: 'Update status' }).click()
    await expect(page.getByText(`Status changed to ${status.replace('_', ' ')}.`)).toBeVisible()
  }
  await expect(details.getByText('Overdue')).toHaveCount(0)
  await page.getByRole('link', { name: 'Back to all tickets' }).click()
  await expectCounts(page, { Total: 4, Open: 2, 'In progress': 0, Resolved: 2, Overdue: 0 })
})

test('agent: the dashboard matches the tickets of all users', async ({ page }) => {
  await signIn(page, 'chen@example.com')
  await expect(page.getByText('Chen Example (agent)')).toBeVisible()
  await expect(page.getByRole('article').filter({ hasText: 'VPN drops' }).getByText('Overdue')).toBeVisible()
  await expect(page.getByRole('article').filter({ hasText: 'Server room too warm' })).toBeVisible()
  const tickets = await page.getByRole('article').count()
  const overdue = await page.getByRole('article').filter({ hasText: 'Overdue' }).count()
  expect(tickets).toBeGreaterThanOrEqual(4) // all users, also when the other test added a ticket
  await expectCounts(page, { Total: tickets, 'In progress': 1, Overdue: overdue })
  await shot(page, '23-dashboard-agent')
})

test.describe('another time zone', () => {
  test.use({ timezoneId: 'Asia/Kolkata', locale: 'en-GB' })

  test('the due date is shown in the local time of the browser', async ({ page }) => {
    await signIn(page, 'asha@example.com')
    const due = page.getByRole('article').filter({ hasText: 'Request a headset' }).locator('time')
    const utc = (await due.getAttribute('datetime')) ?? ''
    expect(utc).toMatch(/Z$/)
    const local = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })
    await expect(due).toHaveText(local.format(new Date(utc)))
  })
})
