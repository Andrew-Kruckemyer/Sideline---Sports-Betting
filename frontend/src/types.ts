export type Market = 'moneyline' | 'spread' | 'total'
export interface Outcome {
  id: number
  market: Market
  side: string
  label: string
  line: string | null
  odds: number
}
export interface Game {
  id: number
  sport: string
  away_team: string
  away_abbr: string
  away_color: string
  home_team: string
  home_abbr: string
  home_color: string
  starts_at: string
  status: 'scheduled' | 'final'
  away_score: number | null
  home_score: number | null
  outcomes: Outcome[]
}
export interface User { id: string; balance_cents: number }
export interface Bet {
  id: number
  event_id: number
  outcome_id: number
  market: Market
  side: string
  label: string
  line: string | null
  odds: number
  stake_cents: number
  potential_return_cents: number
  return_cents: number
  status: 'pending' | 'won' | 'lost' | 'push'
  created_at: string
  settled_at: string | null
  event: Game
}
export interface Quote { stake_cents: number; profit_cents: number; potential_return_cents: number; odds: number }
export interface Selection { game: Game; outcome: Outcome }
export interface Settlement { settled_bets: number; won: number; lost: number; push: number }
