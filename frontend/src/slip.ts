import { gameDate, marketName, odds } from './format'
import type { Selection } from './types'

export const percent = (value: number) => `${(value * 100).toFixed(1)}%`
const dollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })

export function formatCents(value: bigint) {
  const cents = (value % 100n).toString().padStart(2, '0')
  return dollars.formatToParts(value / 100n)
    .map(part => part.type === 'fraction' ? cents : part.value).join('')
}

export function stakeCents(value: string): bigint | null {
  const amount = value.trim()
  if (!/^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/.test(amount)) return null
  const [whole, fraction = ''] = amount.split('.')
  const cents = BigInt(whole || '0') * 100n + BigInt(fraction.padEnd(2, '0'))
  return cents > 0n ? cents : null
}

export function slipIssue(selections: Selection[]) {
  if (new Set(selections.map(item => item.game.id)).size !== selections.length) {
    return 'Keep one pick per game to preview this parlay.'
  }
  return selections.length > 10 ? 'Remove picks until the slip has 10 legs or fewer.' : null
}

export function slipPrice(selections: Selection[]) {
  // Use a fraction to keep payouts exact until the final cent is rounded.
  let numerator = 1n
  let denominator = 1n
  let modelProbability: number | null = 1
  for (const { game, outcome } of selections) {
    const price = BigInt(outcome.odds)
    const base = price > 0n ? 100n : -price
    numerator *= base + (price > 0n ? price : 100n)
    denominator *= base
    const home = game.prediction?.home_probability
    if (modelProbability !== null && outcome.market === 'moneyline' && home !== undefined
      && (outcome.side === 'home' || outcome.side === 'away')) {
      modelProbability *= outcome.side === 'home' ? home : 1 - home
    } else {
      modelProbability = null
    }
  }
  return {
    decimal: Number(numerator) / Number(denominator),
    breakEven: Number(denominator) / Number(numerator),
    modelProbability,
    projectedReturn: (stake: bigint) => (stake * numerator + denominator / 2n) / denominator,
  }
}

export function copySummary(selections: Selection[], parlay: boolean) {
  return [
    parlay ? 'Sideline parlay' : 'Sideline single',
    ...selections.map(({ game, outcome }) => {
      const line = outcome.line === null ? '' : ` ${outcome.market === 'spread' && Number(outcome.line) > 0 ? '+' : ''}${outcome.line}`
      return `${gameDate(game.starts_at)} · ${game.away_abbr} @ ${game.home_abbr} · ${marketName[outcome.market]} · ${outcome.label}${line} (${odds(outcome.odds)})`
    }),
  ].join('\n')
}

export function draftKingsSlipUrl(selections: Selection[]) {
  const ids = selections.map(({ game, outcome }) => {
    if (game.source !== 'nflverse' || outcome.market !== 'moneyline') return null
    return outcome.side === 'home' ? game.moneyline?.links?.home_id : game.moneyline?.links?.away_id
  })
  // The sportsbook accepts a + separated list of outcome IDs. Only link if every leg is known.
  if (!ids.length || ids.some(id => !id || !/^0ML\d+_\d+$/.test(id)) || new Set(ids).size !== ids.length) return null
  return `https://sportsbook.draftkings.com/?outcomes=${ids.join('+')}`
}
