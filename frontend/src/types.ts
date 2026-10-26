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
  status: 'scheduled' | 'live' | 'final' | 'postponed' | 'suspended' | 'cancelled' | 'unavailable'
  source: 'demo' | 'espn'
  status_detail: string | null
  scores_updated_at: string | null
  schedule: { season_year: number; season_type: number; week_number: number; label: string } | null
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
export interface FeedStatus {
  mode: 'live' | 'demo'
  provider: string
  last_success: string | null
  state: 'ready' | 'delayed' | 'demo'
  message: string | null
  poll_seconds: number
}
