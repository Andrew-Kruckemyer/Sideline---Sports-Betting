import { Check, Clock3 } from 'lucide-react'
import { gameDate, gameTime, isOpen, odds } from '../format'
import type { Game, Market, Outcome, Selection } from '../types'
import TeamBadge from './TeamBadge'

export default function GameCard({ game, selections, onSelect }: { game: Game; selections: Selection[]; onSelect: (game: Game, outcome: Outcome) => void }) {
  const open = isOpen(game)
  const demo = game.source === 'demo'
  const grid = demo ? 'game-grid' : 'game-grid moneyline-grid'
  const homeProbability = game.prediction?.home_probability
  const favorite = homeProbability === undefined || homeProbability === .5
    ? null : homeProbability > .5 ? game.home_team : game.away_team
  const context = game.context
  const forecastFresh = context?.weather_fetched_at && context.weather_forecast_for &&
    Date.now() - Date.parse(context.weather_fetched_at) < 2 * 60 * 60 * 1000 &&
    Date.parse(game.starts_at) - Date.parse(context.weather_forecast_for) >= 0 &&
    Date.parse(game.starts_at) - Date.parse(context.weather_forecast_for) < 60 * 60 * 1000
  function cell(market: Market, side: string) {
    const outcome = game.outcomes.find(item => item.market === market && item.side === side)
    if (!outcome || (!demo && !game.moneyline)) return <span className="market-unavailable" title="No price available">—</span>
    const selected = selections.some(item => item.outcome.id === outcome.id)
    const line = outcome.line === null ? '' : market === 'total' ? `${side === 'over' ? 'O' : 'U'} ${Number(outcome.line)}` : `${Number(outcome.line) > 0 ? '+' : ''}${Number(outcome.line)}`
    return <button type="button" className={`odds-button ${selected ? 'selected' : ''}`} disabled={!open} aria-pressed={selected}
      aria-label={`${outcome.label}, ${market}, ${odds(outcome.odds)}`} onClick={() => onSelect(game, outcome)}>
      {line && <span>{line}</span>}<strong>{odds(outcome.odds)}</strong>{selected && <Check size={12} className="odds-check" />}
    </button>
  }
  return <article className="game-card">
    <div className="game-meta"><span><Clock3 size={12} /> {gameDate(game.starts_at)} <span className="meta-dot">·</span> {gameTime(game.starts_at)}</span><span className={game.status === 'live' ? 'live-label' : game.status === 'final' ? 'final-label' : ''}>{game.status === 'scheduled' ? open ? 'PRE-GAME' : 'CLOSED' : game.status.toUpperCase()}</span></div>
    {game.source === 'nflverse' && <p className="game-feed-detail">{game.schedule && `${game.schedule.season_year} · ${game.schedule.label} · `}{game.status_detail} · nflverse</p>}
    {game.prediction && homeProbability !== undefined && <div className="game-prediction">
      <span>MODEL WIN PROBABILITY</span>
      <div><strong>{game.away_abbr} {((1 - homeProbability) * 100).toFixed(1)}%</strong><strong>{game.home_abbr} {(homeProbability * 100).toFixed(1)}%</strong></div>
      <div className="probability-track" aria-hidden="true"><span style={{ width: `${(1 - homeProbability) * 100}%`, backgroundColor: game.away_color }} /><span style={{ flex: 1, backgroundColor: game.home_color }} /></div>
      <strong className="model-pick">{favorite ? `Model pick: ${favorite}` : 'Model pick: Even matchup'}</strong>
      <small>Results through {game.prediction.data_through}</small>
    </div>}
    {game.source === 'nflverse' && game.status === 'scheduled' && context && <div className="pregame-context">
      {(context.away_qb_name || context.home_qb_name) && <p>Projected QBs <strong>{game.away_abbr}: {context.away_qb_name || 'Unknown'} · {game.home_abbr}: {context.home_qb_name || 'Unknown'}</strong><small>Schedule listed; not confirmed starters</small></p>}
      {forecastFresh && context.weather_temp_f !== null && <p>Outdoor forecast <strong>{context.weather_temp_f}°F · Wind {context.weather_wind_mph ?? 0} mph{context.weather_precip_pct !== null ? ` · ${context.weather_precip_pct}% precipitation` : ''}</strong><small>NWS forecast · Not a model input</small></p>}
    </div>}
    {!demo && !game.prediction && game.status === 'scheduled' && <p className="prediction-unavailable">Model estimate unavailable</p>}
    {!demo && game.status === 'scheduled' && (!game.moneyline || !open) &&
      <p className="prediction-unavailable">{game.moneyline && game.outcomes.length ? 'Price updates paused · Last saved prices' : 'DraftKings prices unavailable'}</p>}
    <div className={`${grid} market-head`}><span>Matchup</span><span>{demo ? 'Moneyline' : 'DraftKings ML'}</span>{demo && <><span>Spread</span><span>Total</span></>}</div>
    <div className={`${grid} team-row`}><div className="team-name"><TeamBadge abbr={game.away_abbr} color={game.away_color} /><span>{game.away_team}<small>Away</small></span>{game.away_score !== null && <b className="score">{game.away_score}</b>}</div>{cell('moneyline', 'away')}{demo && <>{cell('spread', 'away')}{cell('total', 'over')}</>}</div>
    <div className={`${grid} team-row`}><div className="team-name"><TeamBadge abbr={game.home_abbr} color={game.home_color} /><span>{game.home_team}<small>Home</small></span>{game.home_score !== null && <b className="score">{game.home_score}</b>}</div>{cell('moneyline', 'home')}{demo && <>{cell('spread', 'home')}{cell('total', 'under')}</>}</div>
    {game.moneyline && game.outcomes.length > 0 && <p className="game-feed-detail">Prices checked {gameDate(game.moneyline.checked_at)} · {gameTime(game.moneyline.checked_at)}</p>}
  </article>
}
