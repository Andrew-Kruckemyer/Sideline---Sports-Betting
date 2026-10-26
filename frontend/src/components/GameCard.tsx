import { Check, Clock3 } from 'lucide-react'
import { gameDate, gameTime, isOpen, odds } from '../format'
import type { Game, Market, Outcome, Selection } from '../types'
import TeamBadge from './TeamBadge'

export default function GameCard({ game, selections, onSelect }: { game: Game; selections: Selection[]; onSelect: (game: Game, outcome: Outcome) => void }) {
  const open = isOpen(game)
  function cell(market: Market, side: string) {
    const outcome = game.outcomes.find(item => item.market === market && item.side === side)
    if (!outcome) return <span className="market-unavailable" title="This market is not offered">—</span>
    const selected = selections.some(item => item.outcome.id === outcome.id)
    const line = outcome.line === null ? '' : market === 'total' ? `${side === 'over' ? 'O' : 'U'} ${Number(outcome.line)}` : `${Number(outcome.line) > 0 ? '+' : ''}${Number(outcome.line)}`
    return <button type="button" className={`odds-button ${selected ? 'selected' : ''}`} disabled={!open} aria-pressed={selected}
      aria-label={`${outcome.label}, ${market}, ${odds(outcome.odds)}`} onClick={() => onSelect(game, outcome)}>
      {line && <span>{line}</span>}<strong>{odds(outcome.odds)}</strong>{selected && <Check size={12} className="odds-check" />}
    </button>
  }
  return <article className="game-card">
    <div className="game-meta"><span><Clock3 size={12} /> {gameDate(game.starts_at)} <span className="meta-dot">·</span> {gameTime(game.starts_at)}</span><span className={game.status === 'live' ? 'live-label' : game.status === 'final' ? 'final-label' : ''}>{game.status === 'scheduled' ? open ? 'PRE-GAME' : 'CLOSED' : game.status.toUpperCase()}</span></div>
    {game.source === 'espn' && <p className="game-feed-detail">{game.schedule && `${game.schedule.season_year} · ${game.schedule.label} · `}{game.status_detail} · Demo odds</p>}
    <div className="game-grid market-head"><span>Matchup</span><span>Moneyline</span><span>Spread</span><span>Total</span></div>
    <div className="game-grid team-row"><div className="team-name"><TeamBadge abbr={game.away_abbr} color={game.away_color} /><span>{game.away_team}<small>Away</small></span>{game.away_score !== null && <b className="score">{game.away_score}</b>}</div>{cell('moneyline', 'away')}{cell('spread', 'away')}{cell('total', 'over')}</div>
    <div className="game-grid team-row"><div className="team-name"><TeamBadge abbr={game.home_abbr} color={game.home_color} /><span>{game.home_team}<small>Home</small></span>{game.home_score !== null && <b className="score">{game.home_score}</b>}</div>{cell('moneyline', 'home')}{cell('spread', 'home')}{cell('total', 'under')}</div>
  </article>
}
