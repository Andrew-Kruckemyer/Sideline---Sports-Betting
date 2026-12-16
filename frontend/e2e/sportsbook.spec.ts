import { expect, test } from '@playwright/test'
import type { Game } from '../src/types'

const money = (cents: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(cents / 100)

test('a second pick in the same game requires confirmation', async ({ page }) => {
  await page.goto('/')
  const games = await (await page.request.get('/api/events')).json() as Game[]
  const game = games.find(item => item.status === 'scheduled')!
  const away = game.outcomes.find(item => item.market === 'moneyline' && item.side === 'away')!
  const home = game.outcomes.find(item => item.market === 'moneyline' && item.side === 'home')!
  const button = (pick: typeof away) => page.getByRole('button', { name: `${pick.label}, moneyline, ${pick.odds > 0 ? `+${pick.odds}` : pick.odds}`, exact: true })

  await button(away).click()
  await expect(button(away)).toHaveAttribute('aria-pressed', 'true')
  await button(home).click()
  const confirmation = page.getByRole('dialog', { name: 'Replace this pick?' })
  await expect(confirmation).toBeVisible()
  await confirmation.getByRole('button', { name: 'Keep current pick' }).click()
  await expect(button(away)).toHaveAttribute('aria-pressed', 'true')
  await expect(button(home)).toHaveAttribute('aria-pressed', 'false')
  await button(home).click()
  await confirmation.getByRole('button', { name: 'Replace pick', exact: true }).click()
  await expect(button(away)).toHaveAttribute('aria-pressed', 'false')
  await expect(button(home)).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.count-badge')).toHaveText('1')
  if (await page.getByRole('button', { name: 'View bet slip' }).isVisible()) await page.getByRole('button', { name: 'View bet slip' }).click()
  await expect(page.locator('.slip-item')).toHaveCount(1)
  await expect(page.locator('.slip-pick')).toContainText(home.label)
  await expect(page.locator('.slip-pick')).not.toContainText(away.label)
  const closeSlip = page.locator('#bet-slip').getByRole('button', { name: 'Close bet slip' })
  if (await closeSlip.isVisible()) await closeSlip.click()
  const spread = game.outcomes.find(pick => pick.market === 'spread' && pick.side === 'home')!
  const spreadOdds = spread.odds > 0 ? `+${spread.odds}` : String(spread.odds)
  await page.getByRole('button', { name: `${spread.label}, spread, ${spreadOdds}`, exact: true }).click()
  await expect(confirmation).toContainText('Point spread')
  await confirmation.getByRole('button', { name: 'Replace pick', exact: true }).click()
  await expect(page.locator('.count-badge')).toHaveText('1')
  await expect(button(home)).toHaveAttribute('aria-pressed', 'false')
})

test('slip scrolls independently on desktop and opens as a drawer on mobile', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'desktop') await page.setViewportSize({ width: 1440, height: 630 })
  await page.goto('/')
  const games = (await (await page.request.get('/api/events')).json() as Game[]).filter(game => game.status === 'scheduled')
  for (const game of games) {
    const pick = game.outcomes.find(item => item.market === 'moneyline' && item.side === 'away')!
    const formatted = pick.odds > 0 ? `+${pick.odds}` : String(pick.odds)
    await page.getByRole('button', { name: `${pick.label}, moneyline, ${formatted}`, exact: true }).click()
  }
  const slip = page.locator('#bet-slip')
  const content = slip.locator('.slip-content')
  if (testInfo.project.name === 'mobile') {
    await expect(slip).toBeHidden()
    const before = await page.evaluate(() => window.scrollY)
    await page.getByRole('button', { name: 'View bet slip' }).click()
    await expect(slip).toBeVisible()
    await expect(slip).toHaveAttribute('role', 'dialog')
    expect(await page.evaluate(() => document.body.style.overflow)).toBe('hidden')
    await content.hover()
    await page.mouse.wheel(0, 500)
    await expect.poll(async () => content.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
    await slip.getByRole('button', { name: 'Close bet slip' }).click()
    await expect(slip).toBeHidden()
    expect(await page.evaluate(() => document.body.style.overflow)).toBe('')
    expect(await page.evaluate(() => window.scrollY)).toBe(before)
  } else {
    const dimensions = await slip.evaluate(element => ({ height: element.getBoundingClientRect().height, viewport: window.innerHeight }))
    expect(dimensions.height).toBeLessThan(dimensions.viewport)
    const before = await page.evaluate(() => window.scrollY)
    await content.hover()
    await page.mouse.wheel(0, 500)
    await expect.poll(async () => content.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
    expect(await page.evaluate(() => window.scrollY)).toBe(before)
  }
})

test('previews a stake above the old balance and restores the pick after reload', async ({ page }, testInfo) => {
  const writes: string[] = []
  page.on('request', request => {
    if (request.url().includes('/api/') && request.method() !== 'GET') writes.push(request.url())
  })
  await page.goto('/')
  const games = await (await page.request.get('/api/events')).json() as Game[]
  const game = games.find(item => item.status === 'scheduled')!
  const pick = game.outcomes.find(item => item.market === 'moneyline' && item.side === 'away')!
  const formattedOdds = pick.odds > 0 ? `+${pick.odds}` : String(pick.odds)
  const button = page.getByRole('button', { name: `${pick.label}, moneyline, ${formattedOdds}`, exact: true })
  await button.click()
  if (testInfo.project.name === 'mobile') await page.getByRole('button', { name: 'View bet slip' }).click()
  const stake = page.getByLabel('Stake to preview')
  await stake.fill('10001.001')
  await expect(page.getByRole('alert')).toContainText('up to two decimal places')
  await stake.fill('10001.25')
  const quote = await (await page.request.post('/api/bets/quote', { data: { outcome_id: pick.id, stake: '10001.25' } })).json()
  await expect(page.locator('.total-return strong')).toHaveText(money(quote.potential_return_cents))
  await expect(page.locator('.balance-box')).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Open in DraftKings' })).toHaveCount(0)
  expect(writes).toEqual([])
  await page.reload()
  await expect(button).toHaveAttribute('aria-pressed', 'true')
})
