import type { Game } from './types'

export const money = (cents: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(cents / 100)
export const odds = (value: number) => value > 0 ? `+${value}` : `${value}`
export const marketName = { moneyline: 'Moneyline', spread: 'Point spread', total: 'Total points' }
export const gameDate = (value: string) => new Date(value).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
export const gameTime = (value: string) => new Date(value).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit', timeZoneName: 'short' })
export const isOpen = (game: Game) => game.status === 'scheduled' && new Date(game.starts_at).getTime() > Date.now()
  && (game.source === 'demo' || (!!game.prediction && game.source === 'nflverse' && game.scores_updated_at !== null && Date.now() - new Date(game.scores_updated_at).getTime() < 15 * 60_000))
