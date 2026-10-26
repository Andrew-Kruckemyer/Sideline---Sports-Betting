import { useState } from 'react'
import { Check, FlaskConical, LoaderCircle, Play } from 'lucide-react'
import { api } from '../api'
import { gameDate } from '../format'
import type { Game } from '../types'
import TeamBadge from '../components/TeamBadge'

function ScoreCard({ game, onSettled }: { game: Game; onSettled: (message: string) => Promise<void> }) {
  const [away, setAway] = useState('')
  const [home, setHome] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const valid = [away, home].every(value => /^\d+$/.test(value) && Number(value) <= 100)
  async function settle() {
    setBusy(true)
    setError('')
    try {
      const result = await api.settle(game.id, Number(away), Number(home))
      await onSettled(`Game settled. ${result.settled_bets} bet${result.settled_bets === 1 ? '' : 's'} graded and virtual balances updated.`)
    } catch (err) { setError(err instanceof Error ? err.message : 'Unable to settle this game.'); setConfirm(false) }
    finally { setBusy(false) }
  }
  return <article className="simulation-card"><div className="flex items-center justify-between"><span className="eyebrow">NFL · {gameDate(game.starts_at)}</span><span className={`bet-status ${game.status === 'final' ? 'push' : 'pending'}`}>{game.status === 'final' ? 'Final' : 'Awaiting result'}</span></div><div className="score-inputs">{(['away', 'home'] as const).map(side => <label key={side} className="score-team"><TeamBadge abbr={game[`${side}_abbr`]} color={game[`${side}_color`]} /><span>{game[`${side}_team`]}</span>{game.status === 'final' ? <strong className="settled-score">{game[`${side}_score`]}</strong> : <input type="number" inputMode="numeric" min="0" max="100" step="1" placeholder="0" aria-label={`${game[`${side}_team`]} final score`} value={side === 'away' ? away : home} disabled={busy} onChange={e => { (side === 'away' ? setAway : setHome)(e.target.value); setConfirm(false) }} />}</label>)}</div>{game.status === 'final' ? <div className="settled-message"><Check size={15} /> Result saved. Bets settled.</div> : confirm ? <div className="confirm-settle"><p>Save {game.away_abbr} {away} — {game.home_abbr} {home} as final? This settles all bets on this game and cannot be edited.</p><div className="flex gap-2"><button className="primary-button" disabled={busy} onClick={settle}>{busy ? <LoaderCircle size={15} className="animate-spin" /> : <Check size={15} />} Confirm result</button><button className="secondary-button" disabled={busy} onClick={() => setConfirm(false)}>Cancel</button></div></div> : <button className="secondary-button w-full justify-center" disabled={!valid} onClick={() => setConfirm(true)}><Play size={14} /> Set final score & settle bets</button>}{error && <p className="field-error" role="alert">{error}</p>}</article>
}

export default function Simulator({ games, live, onSettled }: { games: Game[]; live: boolean; onSettled: (message: string) => Promise<void> }) {
  if (live) return <section className="page-section"><h1>Real NFL scores</h1><p className="board-note">NFL scores update automatically. Simulator is available in demo mode.</p></section>
  return <section className="page-section"><span className="eyebrow">THE TEST LAB</span><div className="page-heading"><div><h1>Game Simulator<span>.</span></h1><p>Call the final score. See how your picks play out.</p></div><FlaskConical className="page-icon" size={34} /></div><div className="info-banner"><FlaskConical size={21} /><div><strong>You're in control of the final whistle.</strong><p>Enter a final score to settle every bet on a mock game. Winning bets return the wager plus profit; pushes refund the wager. Results apply to all demo accounts.</p></div></div><div className="simulation-grid">{games.map(game => <ScoreCard key={game.id} game={game} onSettled={onSettled} />)}</div><p className="board-note">Simulation is a local development tool. A final result cannot be changed.</p></section>
}
