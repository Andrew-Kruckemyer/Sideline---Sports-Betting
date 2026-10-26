import type { Bet, FeedStatus, Game, Quote, Settlement, User } from './types'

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
  quote: (outcome_id: number, stake: string) => request<Quote>('/bets/quote', { outcome_id, stake }),
  place: (outcome_id: number, stake: string, request_id: string) => request<Bet>('/bets', { outcome_id, stake, request_id }),
  settle: (id: number, away_score: number, home_score: number) => request<Settlement>(`/simulation/events/${id}/settle`, { away_score, home_score }),
}
