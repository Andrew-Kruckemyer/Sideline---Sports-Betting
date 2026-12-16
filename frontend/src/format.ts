import type { Game } from './types'

export const money = (cents: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(cents / 100)
export const odds = (value: number) => value > 0 ? `+${value}` : `${value}`
export const marketName = { moneyline: 'Moneyline', spread: 'Point spread', total: 'Total points' }
export const gameDate = (value: string) => new Date(value).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
export const gameTime = (value: string) => new Date(value).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit', timeZoneName: 'short' })
export const isOpen = (game: Game) => game.status === 'scheduled' && new Date(game.starts_at).getTime() > Date.now()
  && (game.source === 'demo' || (game.source === 'nflverse' && game.moneyline?.available === true
    && Date.parse(game.moneyline.expires_at) > Date.now() && game.scores_updated_at !== null
    && Date.now() - Date.parse(game.scores_updated_at) < 15 * 60_000
    && game.outcomes.some(outcome => outcome.market === 'moneyline')))
