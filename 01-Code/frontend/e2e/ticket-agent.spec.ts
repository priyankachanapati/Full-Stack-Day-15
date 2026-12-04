import { expect, test, type Page } from '@playwright/test'

// Day 15 Ticket Assistant, end to end in a browser:
// UI 5176 -> API 8022 -> OpenAI Agents SDK -> stub provider 8030 (scripted tool calls; real Groq
// with E2E_REAL_AI=1) and the ticket MCP server (a real subprocess) -> e2e database.
const UI = 'http://localhost:5176'
const API = 'http://127.0.0.1:8022'
const realAi = process.env.E2E_REAL_AI === '1'

const shot = (page: Page, name: string) =>
  process.env.E2E_SHOTS ? page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png`, fullPage: true }) : undefined

async function signIn(page: Page, email: string) {
  await page.goto(`${UI}/`)
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(process.env.E2E_PASSWORD ?? '')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
}

async function token(page: Page, email: string): Promise<string> {
  const response = await page.request.post(`${API}/token`, {
    form: { username: email, password: process.env.E2E_PASSWORD ?? '' },
  })
  return (await response.json()).access_token
}

async function headsetTicket(page: Page, auth: string): Promise<number> {
  const response = await page.request.get(`${API}/tickets?limit=100`, { headers: { Authorization: `Bearer ${auth}` } })
  const { items } = await response.json()
  return items.find((t: { title: string }) => t.title === 'Request a headset').id
}

async function commentCount(page: Page, auth: string, ticketId: number): Promise<number> {
  const response = await page.request.get(`${API}/tickets/${ticketId}/comments`, {
    headers: { Authorization: `Bearer ${auth}` },
  })
  return (await response.json()).length
}

async function ask(page: Page, question: string) {
  await page.getByLabel('Your question').fill(question)
  await page.getByRole('button', { name: 'Ask' }).click()
}

test('the assistant answers from the ticket tools and shows the tool trace', async ({ page }) => {
  await signIn(page, 'asha@example.com')
  await page.getByRole('link', { name: 'Ticket agent' }).click()
  await ask(page, 'Show my open tickets')
  const turn = page.getByRole('list', { name: 'Ticket Assistant conversation' }).getByRole('listitem').last()
  await expect(turn).toContainText('Request a headset', { timeout: 60_000 })
  await expect(turn).not.toContainText('VPN drops') // Ben's ticket is never visible to Asha
  await turn.getByText(/Tool activity/).click()
  await expect(turn.getByRole('table')).toContainText('search_tickets')
  await shot(page, 'agent-answer-with-trace')
})

test('a comment is written only after the person approves it; a rejected one never', async ({ page }) => {
  await signIn(page, 'asha@example.com')
  const auth = await token(page, 'asha@example.com')
  const ticketId = await headsetTicket(page, auth)
  const before = await commentCount(page, auth, ticketId)
  await page.goto(`${UI}/#/ticket-assistant`)

  await ask(page, `Add a comment to ticket ${ticketId} asking for an update`)
  const card = page.getByRole('region', { name: 'Approve this comment?' }).last()
  await expect(card).toBeVisible({ timeout: 60_000 })
  if (!realAi) await expect(card).toContainText('Could you give me an update, please?')
  await shot(page, 'agent-approval-card')
  expect(await commentCount(page, auth, ticketId)).toBe(before) // proposed, not written

  await card.getByRole('button', { name: 'Approve and add comment' }).click()
  await expect(card).toContainText('The comment was added to the ticket.', { timeout: 30_000 })
  expect(await commentCount(page, auth, ticketId)).toBe(before + 1)
  await shot(page, 'agent-comment-approved')

  await ask(page, `Add a comment to ticket ${ticketId} asking for an update`)
  const second = page.getByRole('region', { name: 'Approve this comment?' }).last()
  await expect(second.getByRole('button', { name: 'Reject' })).toBeVisible({ timeout: 60_000 })
  await second.getByRole('button', { name: 'Reject' }).click()
  await expect(second).toContainText('rejected; nothing written')
  expect(await commentCount(page, auth, ticketId)).toBe(before + 1)
})

test('another employee cannot approve or see someone else’s proposal', async ({ page }) => {
  const asha = await token(page, 'asha@example.com')
  const ben = await token(page, 'ben@example.com')
  const ticketId = await headsetTicket(page, asha)
  const asked = await page.request.post(`${API}/agent/ask`, {
    headers: { Authorization: `Bearer ${asha}` },
    data: { message: `Add a comment to ticket ${ticketId} asking for an update` },
  })
  const reply = await asked.json()
  test.skip(reply.pending_action === null, 'the model did not propose a comment this time')
  const decision = await page.request.post(`${API}/agent/actions/${reply.pending_action.id}/decision`, {
    headers: { Authorization: `Bearer ${ben}` },
    data: { decision: 'approve' },
  })
  expect(decision.status()).toBe(404)
  const trace = await page.request.get(`${API}/agent/traces/${reply.trace_id}`, {
    headers: { Authorization: `Bearer ${ben}` },
  })
  expect(trace.status()).toBe(404)
})
