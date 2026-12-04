import { expect, test, type Page } from '@playwright/test'

// UI on 5176 -> API 8022 -> Groq SDK -> stub provider (or real Groq with E2E_REAL_AI=1).
// UI on 5175 -> API 8021 -> Groq SDK -> closed port: the provider is down.
const AI_UI = 'http://localhost:5176'
const AI_API = 'http://127.0.0.1:8022'
const DOWN_UI = 'http://localhost:5175'
const STUB = 'http://127.0.0.1:8030'
const realAi = process.env.E2E_REAL_AI === '1'
const CATEGORIES = ['access', 'hardware', 'software', 'network', 'facilities', 'other']
const EMAIL = 'ben.private@example.org'
const PHONE = '07700 900123'

const shot = (page: Page, name: string) =>
  process.env.E2E_SHOTS ? page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png`, fullPage: true }) : undefined

async function signIn(page: Page, base: string, email: string) {
  await page.goto(`${base}/`)
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(process.env.E2E_PASSWORD ?? '')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
}

async function agentToken(page: Page): Promise<string> {
  const response = await page.request.post(`${AI_API}/token`, {
    form: { username: 'chen@example.com', password: process.env.E2E_PASSWORD ?? '' },
  })
  return (await response.json()).access_token
}

async function suggest(page: Page) {
  const triage = page.getByRole('region', { name: 'Triage' })
  await triage.getByRole('button', { name: /Suggest with AI|Ask the AI again/ }).click()
  const box = page.getByRole('complementary', { name: 'AI suggestion' })
  await expect(box).toBeVisible({ timeout: 60_000 })
  const values = await box.locator('dd').allTextContents()
  return { triage, box, category: values[0] ?? '', priority: values[1] ?? '', reply: values[2] ?? '' }
}

test('employee creates a ticket; the agent asks the AI, edits the suggestion and the decision is applied', async ({ page }) => {
  // 1-2. An employee creates a ticket that contains an email address and a phone number.
  await signIn(page, AI_UI, 'ben@example.com')
  await page.getByRole('textbox', { name: 'Title' }).fill('VPN keeps dropping at home')
  await page.getByRole('textbox', { name: 'Description' }).fill(
    `The VPN drops every five minutes since yesterday. Reach me at ${EMAIL} or ${PHONE}.`,
  )
  const [created] = await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && r.url().endsWith('/tickets')),
    page.getByRole('button', { name: 'Create ticket' }).click(),
  ])
  const ticket = await created.json()
  expect(ticket.category).toBe('other')
  await page.getByRole('button', { name: 'Sign out' }).click()

  // 3-4. The agent opens it and requests AI triage: suggestion shown, form unchanged.
  await signIn(page, AI_UI, 'chen@example.com')
  await page.goto(`${AI_UI}/#/tickets/${ticket.id}`)
  const { triage, box, category, priority, reply } = await suggest(page)
  expect(CATEGORIES).toContain(category)
  expect(['low', 'medium', 'high']).toContain(priority)
  expect(reply.length).toBeGreaterThan(10)
  if (!realAi) expect([category, priority]).toEqual(['network', 'medium'])
  await expect(triage.getByLabel('Category')).toHaveValue('other')
  await expect(triage.getByLabel('Triage priority')).toHaveValue('medium')
  await expect(box.getByText(/1 email\(s\) and 1 phone number\(s\) masked/)).toBeVisible()
  await shot(page, '30-e2e-ai-suggestion')

  // 5. Accept copies the values; the agent edits the priority before saving.
  await box.getByRole('button', { name: 'Accept suggestion' }).click()
  await expect(triage.getByLabel('Category')).toHaveValue(category)
  const edited = priority === 'high' ? 'low' : 'high'
  await triage.getByLabel('Triage priority').selectOption(edited)
  await triage.getByRole('button', { name: 'Save triage' }).click()
  await expect(triage.getByText('Saved. You edited the AI suggestion.')).toBeVisible()

  // 6. The human decision is what the ticket shows; the reply was posted as a comment.
  const details = page.getByRole('region', { name: 'Details' })
  await expect(details.getByText(category, { exact: true })).toBeVisible()
  await expect(details.getByText(edited, { exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Comments' }).getByText(reply.trim())).toBeVisible()
  await shot(page, '31-e2e-decision-applied')

  const log = await page.request.get(`${AI_API}/triage-log`, {
    headers: { Authorization: `Bearer ${await agentToken(page)}` },
  })
  const [entry] = await log.json()
  expect(entry).toMatchObject({
    ticket_id: ticket.id,
    status: 'ok',
    decision: 'edited',
    suggested_category: category,
    final_priority: edited,
    reply_changed: false,
    emails_masked: 1,
    phones_masked: 1,
  })
  expect(entry.input_tokens).toBeGreaterThan(0)

  // No raw email address or phone number reached the provider.
  if (!realAi) {
    const sent: string[] = await (await page.request.get(`${STUB}/__requests`)).json()
    const text = sent.join('\n')
    expect(text).toContain('VPN keeps dropping at home')
    expect(text).not.toContain(EMAIL)
    expect(text).not.toContain(PHONE)
    expect(text).toContain('[EMAIL]')
    expect(text).toContain('[PHONE]')
  }
})

test('accepting without changes and rejecting are recorded as such', async ({ page }) => {
  await signIn(page, AI_UI, 'chen@example.com')
  await page.getByRole('link', { name: 'Request a headset' }).click()
  let step = await suggest(page)
  await step.box.getByRole('button', { name: 'Accept suggestion' }).click()
  await step.triage.getByRole('button', { name: 'Save triage' }).click()
  await expect(step.triage.getByText('Saved. You accepted the AI suggestion.')).toBeVisible()

  step = await suggest(page)
  await step.box.getByRole('button', { name: 'Reject suggestion' }).click()
  await expect(page.getByRole('complementary', { name: 'AI suggestion' })).toHaveCount(0)
  await step.triage.getByLabel('Category').selectOption('hardware')
  await step.triage.getByLabel('Triage priority').selectOption('low')
  await step.triage.getByRole('button', { name: 'Save triage' }).click()
  await expect(step.triage.getByText('Saved. You rejected the AI suggestion and triaged manually.')).toBeVisible()
  const details = page.getByRole('region', { name: 'Details' })
  await expect(details.getByText('hardware', { exact: true })).toBeVisible()
  await expect(details.getByText('low', { exact: true })).toBeVisible()
})

test('when the provider is down the agent gets a clear message and manual triage still works', async ({ page }) => {
  await signIn(page, DOWN_UI, 'chen@example.com')
  await page.getByRole('link', { name: 'Server room too warm' }).click()
  const triage = page.getByRole('region', { name: 'Triage' })
  await triage.getByRole('button', { name: 'Suggest with AI' }).click()
  await expect(triage.getByText('AI triage is unavailable right now. Triage this ticket manually.')).toBeVisible()
  await expect(page.getByRole('complementary', { name: 'AI suggestion' })).toHaveCount(0)
  await triage.getByLabel('Category').selectOption('facilities')
  await triage.getByLabel('Triage priority').selectOption('high')
  await triage.getByLabel('Reply to requester').fill('A technician is checking the air conditioning now.')
  await shot(page, '32-e2e-provider-down-manual')
  await triage.getByRole('button', { name: 'Save triage' }).click()
  await expect(triage.getByText('Saved. Manual triage recorded.')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Details' }).getByText('facilities', { exact: true })).toBeVisible()
  await expect(page.getByText('A technician is checking the air conditioning now.').first()).toBeVisible()

  // Creating tickets does not depend on the AI either.
  await page.getByRole('link', { name: 'Back to all tickets' }).click()
  await page.getByRole('textbox', { name: 'Title' }).fill('Projector lamp flickers')
  await page.getByRole('textbox', { name: 'Description' }).fill('Room C.')
  await page.getByRole('button', { name: 'Create ticket' }).click()
  await expect(page.getByText('Ticket created:')).toBeVisible()
})

test('the assistant streams its answer into the page', async ({ page }) => {
  await signIn(page, AI_UI, 'asha@example.com')
  await page.getByRole('link', { name: 'Assistant' }).click()
  await page.getByLabel('Your question').fill('My VPN keeps dropping. What should I try first?')
  await page.getByRole('button', { name: 'Send' }).click()
  const answer = page.getByRole('list', { name: 'Conversation' }).getByRole('listitem').nth(1)
  await expect(page.getByRole('button', { name: 'Answering…' })).toBeVisible()
  if (!realAi) {
    // Part of the answer is on the page while the rest is still being written.
    await expect(answer).toContainText('Try restarting')
    await expect(page.getByRole('button', { name: 'Answering…' })).toBeVisible()
    await shot(page, '33-e2e-chat-streaming')
    await expect(answer).toHaveText('AssistantTry restarting the VPN client, then sign in again.')
  }
  await expect(page.getByRole('button', { name: 'Send' })).toBeVisible({ timeout: 60_000 })
  await expect(answer).not.toHaveText('Assistant')
  await shot(page, '34-e2e-chat-complete')
})

test('the assistant shows a clear error when the provider is down', async ({ page }) => {
  await signIn(page, DOWN_UI, 'asha@example.com')
  await page.getByRole('link', { name: 'Assistant' }).click()
  await page.getByLabel('Your question').fill('Hello?')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByText('The AI assistant is not available right now. Try again later.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible()
})
