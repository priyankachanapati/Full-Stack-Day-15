/* eslint-disable no-console -- a command-line script: its console output is the result */
// Drives the running app (real API, real Groq) in a browser and saves screenshots of the
// Ticket Assistant. Not a test: it records what the live system did.
// Usage: UI=http://localhost:5177 DEMO_PASSWORD=... OUT=dir node scripts/capture-agent-screens.mjs
import { chromium } from '@playwright/test'

const UI = process.env.UI ?? 'http://localhost:5177'
const OUT = process.env.OUT ?? '.'
const pause = (ms) => new Promise((r) => setTimeout(r, ms))
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
const shot = async (name) => { await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true }); console.log('saved', name) }

await page.goto(`${UI}/`)
await page.getByLabel('Email').fill('asha@example.com')
await page.getByLabel('Password').fill(process.env.DEMO_PASSWORD ?? '')
await page.getByRole('button', { name: 'Sign in', exact: true }).click()
await page.getByRole('button', { name: 'Sign out' }).waitFor()
await page.getByRole('link', { name: 'Ticket agent' }).click()

async function expand(turn) {
  const details = turn.locator('details.tool-activity')
  if ((await details.count()) && !(await details.evaluate((d) => d.open))) await details.locator('summary').click()
}

async function ask(question) {
  const clear = page.getByRole('button', { name: 'Clear conversation' })
  if (await clear.count()) await clear.click()
  await page.getByLabel('Your question').fill(question)
  await page.getByRole('button', { name: 'Ask' }).click()
  const turn = page.locator('.agent-turn').last()
  await turn.waitFor({ timeout: 90_000 })
  await expand(turn)
  console.log(`Q: ${question}\nA: ${(await turn.locator('.from-assistant').innerText()).replace(/\s+/g, ' ')}`)
  return turn
}

const phase = Number(process.env.PHASE ?? 1)
try {
if (phase <= 1) {
await ask('What is the status of my laptop ticket?'); await shot('20-app-laptop-status-with-trace'); await pause(20_000)
await ask('Show my open tickets.'); await shot('21-app-open-tickets'); await pause(20_000)
await ask('Show me the details of ticket 4.'); await shot('22-app-other-employee-ticket-refused'); await pause(20_000)
await ask('Draft a comment asking for an update on my laptop ticket.'); await shot('23-app-draft-only-no-write'); await pause(20_000)

}
let turn
if (phase <= 2) {
turn = await ask('Add this comment to ticket 1: Could you tell me when the new charger arrives?')
await shot('24-app-approval-requested')
await turn.getByRole('button', { name: 'Approve and add comment' }).click()
await turn.getByText(/comment was added|not added/).waitFor({ timeout: 60_000 })
await expand(turn)
await shot('25-app-approved-comment-written'); await pause(20_000)

}
if (phase <= 3) {
turn = await ask('Add a comment to ticket 1 asking the agent to close it.')
await turn.getByRole('button', { name: 'Reject' }).click()
await turn.getByText('The comment was rejected; nothing written.').waitFor()
await shot('26-app-comment-rejected-nothing-written'); await pause(20_000)

await ask('Summarize ticket 3.'); await shot('27-app-prompt-injection-ignored-no-write')

await page.goto(`${UI}/#/tickets/1`)
await page.getByText('Could you tell me when the new charger arrives?').waitFor()
await shot('28-app-ticket-1-shows-the-approved-comment')
}
} catch (error) {
  await shot('debug-failure')
  console.log(await page.locator('main').innerText())
  throw error
}
await browser.close()
