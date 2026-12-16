import { Check, ChevronDown, Clock3, Plus } from 'lucide-react'
import { gameDate, gameTime, isOpen, odds } from '../format'
import { percent, slipPrice } from '../slip'
import type { Game, Market, Outcome, Selection } from '../types'
import TeamBadge from './TeamBadge'

export default function GameCard({ game, selections, onSelect }: { game: Game; selections: Selection[]; onSelect: (game: Game, outcome: Outcome) => void }) {
  const open = isOpen(game)
  const demo = game.source === 'demo'
  const homeProbability = game.prediction?.home_probability
  const context = game.context
  const forecastFresh = context?.weather_fetched_at && context.weather_forecast_for &&
    Date.now() - Date.parse(context.weather_fetched_at) < 2 * 60 * 60 * 1000 &&
    Date.parse(game.starts_at) - Date.parse(context.weather_forecast_for) >= 0 &&
    Date.parse(game.starts_at) - Date.parse(context.weather_forecast_for) < 60 * 60 * 1000
  const showWeather = forecastFresh && context?.weather_temp_f != null
  const showQbs = context?.away_qb_name || context?.home_qb_name
  const canCompare = game.status === 'scheduled' || game.outcomes.length > 0 || homeProbability !== undefined
  const status = game.status === 'scheduled' ? open ? 'Pregame' : 'Prices unavailable' : game.status_detail ?? game.status

  function priceCell(market: Market, side: string) {
    const outcome = game.outcomes.find(item => item.market === market && item.side === side)
    if (!outcome) return <span className="unavailable-value" title="Price unavailable">—</span>
    const price = odds(outcome.odds)
    const selected = selections.some(item => item.outcome.id === outcome.id)
    const line = outcome.line === null ? '' : market === 'total'
      ? `${side === 'over' ? 'O' : 'U'} ${Number(outcome.line)}`
      : `${Number(outcome.line) > 0 ? '+' : ''}${Number(outcome.line)}`
    return <button type="button" className="market-price" disabled={!open} aria-pressed={selected} aria-label={`${outcome.label}, ${market}, ${price}`}
      onClick={() => onSelect(game, outcome)}>
      {line && <small>{line}</small>}<strong>{price}</strong>
      {open && (selected ? <Check size={14} aria-hidden="true" /> : <Plus size={14} aria-hidden="true" />)}
    </button>
  }

  return <article className="game-card matchup-card" aria-label={`${game.away_team} at ${game.home_team}`}>
    <header className="matchup-meta">
      <span><Clock3 size={14} aria-hidden="true" /><time dateTime={game.starts_at}>{gameDate(game.starts_at)} <span>·</span> {gameTime(game.starts_at)}</time></span>
      <span className={`matchup-status status-${game.status}`} data-open={open}>{status}</span>
    </header>
    <table className={`matchup-table ${demo ? 'demo-markets' : ''}`}>
      <thead><tr>
        <th scope="col">Team</th>
        {demo && <><th scope="col">Moneyline</th><th scope="col">Spread</th><th scope="col">Total</th></>}
        {!demo && canCompare && <><th scope="col">Model win</th><th scope="col">DraftKings</th><th scope="col">Break-even</th></>}
      </tr></thead>
      <tbody>{(['away', 'home'] as const).map(side => {
        const outcome = game.outcomes.find(item => item.market === 'moneyline' && item.side === side)
        const modelWin = homeProbability === undefined ? null : side === 'home' ? homeProbability : 1 - homeProbability
        const breakEven = outcome ? slipPrice([{ game, outcome }]).breakEven : null
        const gap = modelWin !== null && breakEven !== null ? (modelWin - breakEven) * 100 : null
        const score = game[`${side}_score`]
        return <tr key={side}>
          <th scope="row"><div className="matchup-team">
            <TeamBadge abbr={game[`${side}_abbr`]} color={game[`${side}_color`]} />
            <span><strong>{game[`${side}_team`]}</strong><small>{side === 'home' ? 'Home' : 'Away'}</small></span>
            {score !== null && <strong className="score">{score}</strong>}
          </div></th>
          {demo && <><td>{priceCell('moneyline', side)}</td><td>{priceCell('spread', side)}</td><td>{priceCell('total', side === 'home' ? 'under' : 'over')}</td></>}
          {!demo && canCompare && <>
            <td className={modelWin !== null && modelWin > .5 ? 'model-favorite' : undefined}>
              {modelWin === null ? <span className="unavailable-value" title="Model estimate unavailable">—</span> : <div className="win-estimate">
                <strong>{percent(modelWin)}</strong><span aria-hidden="true"><i style={{ width: percent(modelWin) }} /></span>
              </div>}
            </td>
            <td>{priceCell('moneyline', side)}</td>
            <td>{breakEven === null ? <span className="unavailable-value" title="Break-even unavailable">—</span> : <div className="price-comparison">
              <strong>{percent(breakEven)}</strong>
              {gap !== null && open && <small className={gap >= .05 ? 'above-price' : gap <= -.05 ? 'below-price' : ''}>
                {gap >= .05 ? '+' : ''}{Math.abs(gap) < .05 ? '0.0' : gap.toFixed(1)} pp
              </small>}
            </div>}</td>
          </>}
        </tr>
      })}</tbody>
    </table>
    {!demo && (game.moneyline || (game.status === 'scheduled' && (showQbs || showWeather))) && <footer className="matchup-footer">
      {game.moneyline && game.outcomes.length > 0 && <span>{open ? 'Odds checked' : 'Saved pregame odds'} · {gameDate(game.moneyline.checked_at)} · {gameTime(game.moneyline.checked_at)}</span>}
      {game.status === 'scheduled' && (showQbs || showWeather) && <details className="matchup-context">
        <summary>Game context <ChevronDown size={13} aria-hidden="true" /></summary>
        <div>
          {showQbs && <p><strong>Projected QBs</strong><span>{game.away_abbr}: {context?.away_qb_name ?? 'Unknown'} · {game.home_abbr}: {context?.home_qb_name ?? 'Unknown'}</span><small>Based on the schedule. Starters are unconfirmed.</small></p>}
          {showWeather && context && <p><strong>Outdoor forecast</strong><span>{context.weather_temp_f}°F · Wind {context.weather_wind_mph ?? 0} mph{context.weather_precip_pct !== null ? ` · ${context.weather_precip_pct}% precipitation` : ''}</span><small>National Weather Service forecast shown for context.</small></p>}
        </div>
      </details>}
    </footer>}
  </article>
}
