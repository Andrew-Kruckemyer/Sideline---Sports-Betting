import { expect, test } from '@playwright/test'
import type { Game } from '../src/types'

const money = (cents: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(cents / 100)

test('switching teams replaces the moneyline pick in the slip', async ({ page }) => {
  await page.goto('/')
  const games = await (await page.request.get('/api/events')).json() as Game[]
  const game = games.find(item => item.status === 'scheduled')!
  const away = game.outcomes.find(item => item.market === 'moneyline' && item.side === 'away')!
  const home = game.outcomes.find(item => item.market === 'moneyline' && item.side === 'home')!
  const button = (pick: typeof away) => page.getByRole('button', { name: `${pick.label}, moneyline, ${pick.odds > 0 ? `+${pick.odds}` : pick.odds}`, exact: true })

  await button(away).click()
  await expect(button(away)).toHaveAttribute('aria-pressed', 'true')
  await button(home).click()
  await expect(button(away)).toHaveAttribute('aria-pressed', 'false')
  await expect(button(home)).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.count-badge')).toHaveText('1')
  if (await page.getByRole('link', { name: /View bet slip/ }).isVisible()) await page.getByRole('link', { name: /View bet slip/ }).click()
  await expect(page.locator('.slip-item')).toHaveCount(1)
  await expect(page.locator('.slip-pick')).toContainText(home.label)
  await expect(page.locator('.slip-pick')).not.toContainText(away.label)
})

test('slip scrolls independently on desktop and opens as a drawer on mobile', async ({ page }, testInfo) => {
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
    await page.getByRole('link', { name: /View bet slip/ }).click()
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

test('place a single, persist it, simulate a result, and credit winnings', async ({ page }, testInfo) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/')
  await expect(page.locator('.balance-box strong')).toHaveText('$10,000.00')
  await expect(page.getByRole('heading', { name: 'NFL Football' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('sportsbook.png'), fullPage: true })

  const games = await (await page.request.get('/api/events')).json() as Game[]
  const game = games.find(item => item.status === 'scheduled')!
  const pick = game.outcomes.find(item => item.market === 'moneyline' && item.side === 'away')!
  const formattedOdds = pick.odds > 0 ? `+${pick.odds}` : String(pick.odds)
  await page.getByRole('button', { name: `${pick.label}, moneyline, ${formattedOdds}`, exact: true }).click()
  if (testInfo.project.name === 'mobile') {
    await page.getByRole('link', { name: /View bet slip/ }).click()
    await expect(page.getByRole('heading', { name: 'Bet slip', exact: true })).toBeInViewport()
  }
  const wager = page.getByLabel('Virtual wager', { exact: true })
  await wager.fill('10001')
  await expect(page.getByText('Wager exceeds your virtual balance.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Place single bet' })).toBeDisabled()
  await page.getByRole('button', { name: '$100', exact: true }).click()
  const quoted = await (await page.request.post('/api/bets/quote', { data: { outcome_id: pick.id, stake: '100' } })).json()
  await expect(page.locator('.total-return strong')).toHaveText(money(quoted.potential_return_cents))
  await page.screenshot({ path: testInfo.outputPath('bet-slip.png'), fullPage: true })
  await page.getByRole('button', { name: 'Place single bet' }).click()
  await expect(page.getByRole('status')).toContainText('placed')
  await expect(page.locator('.balance-box strong')).toHaveText('$9,900.00')

  async function navigate(name: string) {
    if (await page.getByRole('button', { name: 'Open navigation' }).isVisible()) {
      await page.getByRole('button', { name: 'Open navigation' }).click()
    }
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name }).click()
  }

  await navigate('My Bets')
  await expect(page.locator('.bet-card')).toHaveCount(1)
  await expect(page.locator('.bet-card')).toContainText(pick.label)
  await page.reload()
  await expect(page.locator('.bet-card')).toHaveCount(1)
  await expect(page.locator('.balance-box strong')).toHaveText('$9,900.00')

  await navigate('Simulator')
  const card = page.locator('.simulation-card').filter({ hasText: game.away_team })
  await card.getByRole('spinbutton', { name: `${game.away_team} final score` }).fill('28')
  await card.getByRole('spinbutton', { name: `${game.home_team} final score` }).fill('21')
  await card.getByRole('button', { name: 'Set final score & settle bets' }).click()
  await card.getByRole('button', { name: 'Confirm result' }).click()
  await expect(card.getByText('Result saved. Bets settled.')).toBeVisible()
  await expect(page.locator('.balance-box strong')).toHaveText(money(990_000 + quoted.potential_return_cents))

  await navigate('My Bets')
  await page.getByRole('button', { name: 'Completed' }).click()
  await expect(page.locator('.bet-card .bet-status')).toHaveText('won')
  await expect(page.locator('.bet-money')).toContainText(money(quoted.potential_return_cents))
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('my-bets.png'), fullPage: true })
  expect(errors).toEqual([])
})

test('combine two games in a parlay and settle both legs', async ({ page }) => {
  await page.goto('/')
  const games = (await (await page.request.get('/api/events')).json() as Game[]).filter(game => game.status === 'scheduled')
  const picks = games.slice(0, 2).map(game => game.outcomes.find(item => item.market === 'moneyline' && item.side === 'away')!)
  for (const pick of picks) {
    const formatted = pick.odds > 0 ? `+${pick.odds}` : String(pick.odds)
    await page.getByRole('button', { name: `${pick.label}, moneyline, ${formatted}`, exact: true }).click()
  }
  if (await page.getByRole('link', { name: /View bet slip/ }).isVisible()) await page.getByRole('link', { name: /View bet slip/ }).click()
  await page.getByRole('tab', { name: 'Parlay' }).click()
  await page.getByLabel('Virtual wager').fill('100')
  const quote = await (await page.request.post('/api/parlays/quote', { data: { legs: picks.map(pick => ({ outcome_id: pick.id, expected_odds: pick.odds })), stake: '100' } })).json()
  await expect(page.locator('.total-return strong')).toHaveText(money(quote.potential_return_cents))
  await page.getByRole('button', { name: 'Place parlay' }).click()
  await expect(page.locator('.balance-box strong')).toHaveText('$9,900.00')
  if (await page.getByRole('button', { name: 'Open navigation' }).isVisible()) await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'My Bets' }).click()
  await expect(page.locator('.bet-card')).toContainText('2-LEG PARLAY')
  await page.reload()
  await expect(page.locator('.bet-card')).toContainText(picks[0].label)
  for (const game of games.slice(0, 2)) {
    const response = await page.request.post(`/api/simulation/events/${game.id}/settle`, { data: { away_score: 28, home_score: 20 } })
    expect(response.ok()).toBe(true)
  }
  await page.reload()
  await page.getByRole('button', { name: 'Completed' }).click()
  await expect(page.locator('.bet-card')).toContainText(money(quote.potential_return_cents))
  await expect(page.locator('.balance-box strong')).toHaveText(money(990000 + quote.potential_return_cents))
})
