import { chromium } from 'playwright-core'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

// Receive temporary credentials via stdin, never argv.
const {url, owner, reviewer} = JSON.parse(readFileSync(0, 'utf8'))
const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || 'msedge'})
const click = (page, name) => page.getByRole('button', {name, exact:true}).click()
async function login(token) {
  const page = await browser.newPage()
  page.setDefaultTimeout(12000)
  await page.goto(url)
  await page.locator('#token').fill(token)
  await click(page, 'Sign in')
  await page.getByText('Ticket queue', {exact:true}).waitFor()
  return page
}

try {
  const requester = await login(owner)
  const approver = await login(reviewer)
  await click(requester, 'Chats')
  for (const [action, choice, outcome] of [
    ['Wipe device LT-123', 'Approve simulation', 'device wipe approved'],
    ['Disable account', 'Decline', 'Approval declined'],
  ]) {
    await requester.getByLabel('Message IT Support').fill(action+' for test@example.org')
    await click(requester, 'Send')
    const waiting = requester.getByRole('button', {name:/Check decision/})
    await waiting.waitFor()
    assert.equal(await requester.getByText('Approve simulation').count(), 0)
    await click(approver, 'Reviews')
    const inbox = approver.getByRole('dialog')
    await inbox.getByText(action+' for [REDACTED_EMAIL_1]', {exact:true}).waitFor()
    assert.equal(await inbox.getByText(/test@example.org/).count(), 0)
    await click(approver, choice)
    await inbox.getByText(/^(Approved|Declined) ·/).waitFor()
    await click(inbox, 'Refresh')
    await inbox.getByText('No requests to review.').waitFor()
    await click(approver, 'Close')
    await waiting.click()
    await requester.getByText(outcome).waitFor()
    console.log(choice, 'recorded and visible to requester')
  }
} finally {
  await browser.close()
}
