import type { Bet, FeedStatus, Game, Parlay, ParlayQuote, Quote, Selection, Settlement, User } from './types'

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    credentials: 'include',
    ...(body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : 'The request could not be completed. Check your inputs and try again.')
  }
  return response.json() as Promise<T>
}

export const api = {
  me: () => request<User>('/me'),
  events: () => request<Game[]>('/events'),
  feed: () => request<FeedStatus>('/feed'),
  bets: () => request<Bet[]>('/bets'),
  parlays: () => request<Parlay[]>('/parlays'),
  parlayQuote: (selections: Selection[], stake: string) => request<ParlayQuote>('/parlays/quote', { legs: selections.map(({ outcome }) => ({ outcome_id: outcome.id, expected_odds: outcome.odds })), stake }),
  placeParlay: (selections: Selection[], stake: string, request_id: string) => request<Parlay>('/parlays', { legs: selections.map(({ outcome }) => ({ outcome_id: outcome.id, expected_odds: outcome.odds })), stake, request_id }),
  quote: (outcome_id: number, stake: string, expected_odds?: number) => request<Quote>('/bets/quote', { outcome_id, stake, expected_odds }),
  place: (outcome_id: number, stake: string, request_id: string, expected_odds?: number) => request<Bet>('/bets', { outcome_id, stake, request_id, expected_odds }),
  settle: (id: number, away_score: number, home_score: number) => request<Settlement>(`/simulation/events/${id}/settle`, { away_score, home_score }),
}
