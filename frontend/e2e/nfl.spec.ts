import { expect, test } from '@playwright/test'
import type { FeedStatus, Game } from '../src/types'

test('live slip previews parlays and builds full or fallback handoffs', async ({ page }, testInfo) => {
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  const now = new Date().toISOString()
  const games: Game[] = [1, 2].map(id => ({
    id, sport: 'NFL', source: 'nflverse', away_team: `Away ${id}`, away_abbr: 'DET', away_color: '#0076b6',
    home_team: `Home ${id}`, home_abbr: 'CHI', home_color: '#0b1c3a',
    starts_at: new Date(Date.now() + id * 86_400_000).toISOString(), status: 'scheduled',
    away_score: null, home_score: null, status_detail: null, scores_updated_at: now, schedule: null,
    prediction: { home_probability: 0.7, model_version: 'test', data_through: now, stats_through: null, generated_at: now },
    moneyline: { available: true, checked_at: now, book_updated_at: now, expires_at: new Date(Date.now() + 600_000).toISOString(), links: { home_id: `0ML123${id}_1`, away_id: null } },
    outcomes: [{ id: id * 10, market: 'moneyline', side: 'home', label: `Home ${id}`, line: null, odds: id === 1 ? 125 : -150 }],
  }))
  await page.route('**/api/events', route => route.fulfill({ json: games }))
  await page.route('**/api/feed', route => route.fulfill({ json: { mode: 'live', state: 'ready', last_success: now, poll_seconds: 300 } }))
  await page.goto('/')
  const mobile = testInfo.project.name === 'mobile'
  const slip = page.locator('#bet-slip')
  const stake = slip.getByLabel('Stake to preview')
  const handoff = slip.getByRole('button', { name: 'Open in DraftKings' })
  const imports = slip.getByRole('link', { name: /^Import / })
  await page.context().route('https://sportsbook.draftkings.com/**', route => route.fulfill({ body: 'DraftKings test page' }))
  await page.getByRole('button', { name: 'Home 1, moneyline, +125' }).click()
  if (mobile) await page.getByRole('button', { name: 'View bet slip' }).click()
  await expect(slip.getByText('Single', { exact: true })).toBeVisible()
  await expect(imports).toHaveCount(0)
  await handoff.click()
  await expect(slip.getByText('Bet Slip → Clear All')).toBeVisible()
  await expect(slip.getByRole('link', { name: 'Open DraftKings to clear' })).toHaveAttribute('href', 'https://sportsbook.draftkings.com/')
  const singleUrl = 'https://sportsbook.draftkings.com/?outcomes=0ML1231_1'
  await expect(imports).toHaveAttribute('href', singleUrl)
  const [popup] = await Promise.all([page.waitForEvent('popup'), imports.click()])
  await expect(popup).toHaveURL(singleUrl)
  await popup.close()
  await expect(handoff).toHaveAttribute('aria-expanded', 'false')
  await expect(imports).toHaveCount(0)
  await stake.fill('0.10')
  await expect(slip.locator('.total-return strong')).toHaveText('$0.23')
  if (mobile) {
    await slip.getByRole('button', { name: 'Close bet slip' }).click()
    await expect(page.getByRole('button', { name: 'View bet slip' })).toContainText('$0.23')
  }
  await page.getByRole('button', { name: 'Home 2, moneyline, -150' }).click()
  if (mobile) await page.getByRole('button', { name: 'View bet slip' }).click()
  await expect(slip.getByText('2-leg parlay', { exact: true })).toBeVisible()
  await expect(stake).toHaveValue('0.10')
  await expect(slip.locator('.total-return strong')).toHaveText('$0.38')
  await expect(slip.getByText('49.0%', { exact: true })).toBeVisible()
  await expect(slip.getByText('26.7%', { exact: true })).toBeVisible()
  await expect(imports).toHaveCount(0)
  await handoff.click()
  await expect(imports).toHaveAttribute('href', 'https://sportsbook.draftkings.com/?outcomes=0ML1231_1+0ML1232_1')
  games[1].moneyline!.links = null
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await expect(handoff).toHaveCount(0)
  await expect(imports).toHaveCount(0)
  await slip.getByRole('button', { name: 'Copy slip' }).click()
  await expect(slip.getByRole('status')).toHaveText('Copied to clipboard.')
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain('Home 2 (-150)')
  await slip.getByRole('button', { name: 'Remove Home 2' }).click()
  await expect(slip.getByText('Single', { exact: true })).toBeVisible()
  await expect(stake).toHaveValue('0.10')
  await expect(slip.locator('.total-return strong')).toHaveText('$0.23')
  await expect(imports).toHaveCount(0)
  await handoff.click()
  await expect(imports).toHaveAttribute('href', singleUrl)
})

test('NFL board compares probabilities and prices and shows the model report', async ({ page }, testInfo) => {
  const now = Date.now()
  const base: Game = {
    id: 101, sport: 'NFL', source: 'nflverse',
    away_team: 'Detroit Lions', away_abbr: 'DET', away_color: '#0076b6',
    home_team: 'Chicago Bears', home_abbr: 'CHI', home_color: '#0b1c3a',
    starts_at: new Date(now + 86_400_000).toISOString(), status: 'scheduled',
    away_score: null, home_score: null, status_detail: 'Scheduled', scores_updated_at: new Date(now).toISOString(),
    schedule: { season_year: 2026, season_type: 2, week_number: 7, label: 'Week 7' },
    prediction: { home_probability: 0.6, model_version: 'test-model', data_through: '2026-11-09', stats_through: '2026-11-09', generated_at: new Date(now).toISOString() },
    moneyline: { checked_at: new Date(now).toISOString(), book_updated_at: new Date(now).toISOString(), expires_at: new Date(now + 135 * 60_000).toISOString(), available: true },
    context: { away_qb_name: 'Lions QB', home_qb_name: 'Bears QB', injury_reports_available: false,
      stadium: 'Soldier Field', roof: 'outdoors', weather_temp_f: 42, weather_wind_mph: 12,
      weather_precip_pct: 20, weather_summary: 'Cloudy', weather_fetched_at: new Date(now).toISOString(),
      weather_forecast_for: new Date(now + 86_400_000).toISOString() },
    outcomes: [
      { id: 501, market: 'moneyline', side: 'away', label: 'Detroit Lions', odds: 125, line: null },
      { id: 502, market: 'moneyline', side: 'home', label: 'Chicago Bears', odds: -145, line: null },
    ],
  }
  const games: Game[] = [base,
    { ...base, id: 102, status: 'live', status_detail: 'Q3 8:21', away_score: 14, home_score: 10 },
    { ...base, id: 103, status: 'final', status_detail: 'Final', away_score: 28, home_score: 21 },
    { ...base, id: 104, status: 'cancelled', status_detail: 'Cancelled' },
  ]
  const metrics = { games: 284, accuracy: 0.637, brier: 0.218, log_loss: 0.623 }
  let feed: FeedStatus = {
    mode: 'live', provider: 'nflverse', state: 'ready', last_success: new Date(now).toISOString(), message: null, poll_seconds: 300,
    draftkings: { state: 'ready', last_success: new Date(now).toISOString() },
    odds_model: { name: 'NFL win model', state: 'ready', version: 'test-model', results_through: '2026-11-09',
      report: { selected: 'logistic', test_season: 2025, test: metrics, elo_test: { ...metrics, accuracy: .60, brier: .23, log_loss: .65 },
        home_rate_baseline_test: { ...metrics, accuracy: .55, brier: .24, log_loss: .68 },
        limitations: ['Historical files can change.'],
        calibration: [{ range: [0.6, 0.7], games: 22, predicted: 0.65, observed: 0.61 }] } },
  }
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    const data = path === '/api/events' ? games : path === '/api/feed' ? feed : []
    await route.fulfill({ json: data })
  })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'NFL matchups' })).toBeVisible()
  const board = page.locator('.game-card')
  const lions = board.getByRole('row').filter({ hasText: 'Detroit Lions' })
  const bears = board.getByRole('row').filter({ hasText: 'Chicago Bears' })
  await expect(lions).toContainText('40.0%')
  await expect(lions).toContainText('44.4%')
  await expect(lions).toContainText('-4.4 pp')
  await expect(bears).toContainText('60.0%')
  await expect(bears).toContainText('59.2%')
  await expect(bears).toContainText('+0.8 pp')
  await board.getByText('Game context', { exact: true }).click()
  await expect(board.getByText('Projected QBs')).toBeVisible()
  await expect(board.getByText('42°F · Wind 12 mph', { exact: false })).toBeVisible()
  await board.getByText('Game context', { exact: true }).click()
  await page.getByRole('link', { name: 'Model performance' }).click()
  await expect(page.getByRole('heading', { name: 'Model performance' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Calibration' })).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: '60–70%' })).toContainText('61.0%')
  await page.screenshot({ path: testInfo.outputPath('model-performance.png'), fullPage: true })
  await page.getByRole('link', { name: 'NFL board' }).click()
  await expect(page.getByRole('heading', { name: 'NFL matchups' })).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('nfl-board.png'), fullPage: true })
  await expect(page.getByRole('link', { name: 'Simulator', exact: true })).toHaveCount(0)
  await expect(page.locator('.game-card')).toHaveCount(1)
  await expect(page.getByRole('button', { name: 'Detroit Lions, moneyline, +125', exact: true })).toBeEnabled()
  await page.getByRole('button', { name: /Live 1/ }).click()
  await expect(page.locator('.game-card')).toHaveCount(1)
  await expect(page.locator('.game-card')).toContainText('Q3 8:21')
  await expect(page.locator('.score')).toHaveText(['14', '10'])
  await expect(page.locator('.game-card button').first()).toBeDisabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('live-nfl.png'), fullPage: true })
  await page.getByRole('button', { name: 'Results', exact: true }).click()
  await expect(page.locator('.game-card')).toHaveCount(2)
  await expect(page.locator('.score')).toHaveText(['28', '21'])
  await expect(page.getByText('Cancelled', { exact: true })).toBeVisible()
  feed = { ...feed, state: 'delayed', message: 'NFL updates are temporarily unavailable.' }
  games[0] = { ...base, scores_updated_at: new Date(now - 16 * 60_000).toISOString() }
  await page.goto('/?view=upcoming')
  await expect(page.getByText('NFL updates delayed')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Detroit Lions, moneyline, +125', exact: true })).toBeDisabled()
})

test('filter the remaining season by week and keep that choice after reload', async ({ page }, testInfo) => {
  const now = Date.now()
  const makeGame = (id: number, week: number, team: string, days: number): Game => ({
    id, sport: 'NFL', source: 'nflverse', away_team: team, away_abbr: 'DET', away_color: '#0076b6',
    home_team: 'Chicago Bears', home_abbr: 'CHI', home_color: '#0b1c3a',
    starts_at: new Date(now + days * 86_400_000).toISOString(), status: 'scheduled',
    away_score: null, home_score: null, status_detail: 'Scheduled', scores_updated_at: new Date(now).toISOString(),
    schedule: { season_year: 2026, season_type: 2, week_number: week, label: `Week ${week}` }, outcomes: [],
  })
  const games: Game[] = [
    makeGame(108, 8, 'Seattle Seahawks', 3), makeGame(107, 7, 'Detroit Lions', 1),
    makeGame(118, 18, 'Buffalo Bills', 80), makeGame(109, 8, 'Green Bay Packers', 2),
    { ...makeGame(180, 8, 'Dallas Cowboys', -1), status: 'final', away_score: 21, home_score: 14 },
    { ...makeGame(181, 8, 'New York Jets', 0), status: 'live', away_score: 7, home_score: 0 },
    { ...makeGame(179, 6, 'Minnesota Vikings', -11), status: 'final', away_score: 27, home_score: 21 },
    { ...makeGame(201, 1, 'Baltimore Ravens', 90), schedule: { season_year: 2026, season_type: 3, week_number: 1, label: 'Postseason · Wild Card' } },
  ]
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    await route.fulfill({ json: path === '/api/events' ? games : path === '/api/feed' ? {
      mode: 'live', provider: 'nflverse', state: 'ready', last_success: new Date(now).toISOString(), message: null, poll_seconds: 300,
    } : [] })
  })
  await page.goto('/')
  const week = page.getByRole('combobox', { name: 'Season week' })
  await expect(week.locator('option')).toHaveText(['All weeks', '2026 · Week 6', '2026 · Week 7', '2026 · Week 8', '2026 · Week 18', '2026 · Postseason · Wild Card'])
  await expect(week).toHaveValue('2026-2-7')
  await expect(page.locator('.game-card')).toHaveCount(1)
  await expect(page.locator('.game-card')).toContainText('Detroit Lions')
  await page.getByRole('button', { name: 'Results', exact: true }).click()
  await expect(week).toHaveValue('2026-2-8')
  await expect(page.locator('.game-card')).toContainText('Dallas Cowboys')
  await page.getByRole('button', { name: 'Upcoming 1' }).click()
  await expect(week).toHaveValue('2026-2-7')
  await page.getByRole('button', { name: 'Next week', exact: true }).click()
  await expect(week).toHaveValue('2026-2-8')
  await page.getByRole('button', { name: 'Previous week', exact: true }).click()
  await expect(week).toHaveValue('2026-2-7')
  await week.selectOption('2026-2-6')
  await expect(page.getByRole('button', { name: 'Results', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.game-card')).toContainText('Minnesota Vikings')
  await page.reload()
  await expect(page.locator('.score')).toHaveText(['27', '21'])
  await week.selectOption('2026-2-8')
  await expect(page.locator('.game-card')).toHaveCount(2)
  await expect(page.locator('.game-card').first()).toContainText('Green Bay Packers')
  await expect(page.getByRole('button', { name: 'Upcoming 2' })).toBeVisible()
  await page.getByLabel('Search teams').fill('Seattle')
  await expect(page.locator('.game-card')).toHaveCount(1)
  await expect(page.locator('.game-card')).toContainText('Seattle Seahawks')
  await page.getByLabel('Search teams').fill('')
  await page.getByRole('button', { name: 'Results', exact: true }).click()
  await expect(page.locator('.game-card')).toHaveCount(1)
  await expect(page.locator('.game-card')).toContainText('Dallas Cowboys')
  await page.getByRole('button', { name: 'Live 1' }).click()
  await expect(page.locator('.game-card')).toContainText('New York Jets')
  await page.getByRole('button', { name: 'Upcoming 2' }).click()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('nfl-week-filter.png'), fullPage: true })
  await week.selectOption('2026-2-18')
  await expect(page.locator('.game-card')).toHaveCount(1)
  await expect(page.locator('.game-card')).toContainText('Buffalo Bills')
  await page.reload()
  await expect(week).toHaveValue('2026-2-18')
  await expect(page.locator('.game-card')).toContainText('Buffalo Bills')
  await week.selectOption('2026-3-1')
  await expect(page.locator('.game-card')).toContainText('Baltimore Ravens')
  await week.selectOption('all')
  await expect(page.locator('.game-card')).toHaveCount(5)
  await page.reload()
  await expect(week).toHaveValue('all')
  await expect(page.locator('.game-card')).toHaveCount(5)
})
