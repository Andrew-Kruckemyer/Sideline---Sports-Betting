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
  source: 'demo' | 'nflverse' | 'legacy'
  status_detail: string | null
  scores_updated_at: string | null
  schedule: { season_year: number; season_type: number; week_number: number; label: string } | null
  away_score: number | null
  home_score: number | null
  outcomes: Outcome[]
  moneyline?: { checked_at: string; book_updated_at: string; expires_at: string; available: boolean; links?: { home_id: string | null; away_id: string | null } | null } | null
  prediction?: { home_probability: number; model_version: string; data_through: string; stats_through: string | null; generated_at: string } | null
  context?: { home_qb_name: string | null; away_qb_name: string | null; injury_reports_available: boolean; stadium: string | null; roof: string | null; weather_temp_f: number | null; weather_wind_mph: number | null; weather_precip_pct: number | null; weather_summary: string | null; weather_fetched_at: string | null; weather_forecast_for: string | null } | null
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
export interface ParlayQuote extends Quote { decimal_odds: string; legs_count: number }
export interface ParlayLeg { id: number; event_id: number; outcome_id: number; market: Market; side: string; label: string; line: string | null; odds: number; status: 'pending' | 'won' | 'lost' | 'push'; event: Game }
export interface Parlay { id: number; stake_cents: number; decimal_odds: string; potential_return_cents: number; adjusted_return_cents: number; return_cents: number; status: 'pending' | 'won' | 'lost' | 'push'; created_at: string; settled_at: string | null; legs: ParlayLeg[] }
export interface Selection { game: Game; outcome: Outcome }
export interface Settlement { settled_bets: number; won: number; lost: number; push: number }
export interface FeedStatus {
  mode: 'live' | 'demo'
  provider: string
  last_success: string | null
  state: 'ready' | 'delayed' | 'demo'
  message: string | null
  poll_seconds: number
  odds_model?: ModelStatus
  draftkings?: { state: 'unconfigured' | 'waiting' | 'ready' | 'delayed'; message?: string; last_success?: string }
}

export interface ModelMetrics { games: number; accuracy: number; brier: number; log_loss: number }
export interface ModelStatus {
  state: 'ready' | 'delayed' | 'stale' | 'unavailable'
  message?: string | null
  name?: string
  version?: string
  results_through?: string
  stats_through?: string | null
  training_games?: number
  report?: { selected: string; test_season: number; test: ModelMetrics; elo_test: ModelMetrics; home_rate_baseline_test: ModelMetrics; limitations: string[]; calibration?: { range: [number, number]; games: number; predicted: number; observed: number }[]; current_season_monitor?: ModelMetrics }
}
