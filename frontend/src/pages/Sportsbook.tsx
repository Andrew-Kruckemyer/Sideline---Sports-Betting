import { useState } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { gameTime } from '../format'
import type { FeedStatus, Game, Outcome, Selection } from '../types'
import GameCard from '../components/GameCard'

type BoardTab = 'upcoming' | 'live' | 'results'
const statuses: Record<BoardTab, Game['status'][]> = {
  upcoming: ['scheduled', 'postponed', 'unavailable'],
  live: ['live', 'suspended'],
  results: ['final', 'cancelled'],
}
const weekKey = (week: NonNullable<Game['schedule']>) => `${week.season_year}-${week.season_type}-${week.week_number}`
const gamesInWeek = (games: Game[], week: string) =>
  games.filter(game => week === 'all' || (game.schedule && weekKey(game.schedule) === week))

function defaultTab(games: Game[]): BoardTab {
  if (games.some(game => game.status === 'scheduled' || game.status === 'postponed')) return 'upcoming'
  if (games.some(game => statuses.live.includes(game.status))) return 'live'
  return games.some(game => statuses.results.includes(game.status)) ? 'results' : 'upcoming'
}

function defaultWeek(games: Game[], weekKeys: string[], tab: BoardTab) {
  const matching = new Set(games.flatMap(game =>
    game.schedule && statuses[tab].includes(game.status) ? [weekKey(game.schedule)] : []))
  if (tab === 'upcoming') {
    const scheduled = new Set(games.flatMap(game =>
      game.schedule && (game.status === 'scheduled' || game.status === 'postponed') ? [weekKey(game.schedule)] : []))
    return weekKeys.find(key => scheduled.has(key)) ?? weekKeys.find(key => matching.has(key)) ?? 'all'
  }
  return weekKeys.filter(key => matching.has(key)).at(-1) ?? 'all'
}

export default function Sportsbook({ games, feed, selections, onSelect }: { games: Game[]; feed: FeedStatus | null; selections: Selection[]; onSelect: (game: Game, outcome: Outcome) => void }) {
  const live = feed?.mode === 'live'
  const priceUpdate = feed?.draftkings?.last_success
  const [search, setSearch] = useState('')
  const [params, setParams] = useSearchParams()
  const weeks = [...new Map(games.flatMap(game => game.schedule ? [[weekKey(game.schedule), game.schedule] as const] : [])).values()]
    .sort((a, b) => a.season_year - b.season_year || a.season_type - b.season_type || a.week_number - b.week_number)
  const weekKeys = weeks.map(weekKey)
  const requestedWeek = params.get('week')
  const pinnedWeek = requestedWeek === 'all' || (requestedWeek && weekKeys.includes(requestedWeek)) ? requestedWeek : null
  const view = params.get('view')
  const tab = view === 'upcoming' || view === 'live' || view === 'results'
    ? view
    : defaultTab(pinnedWeek ? gamesInWeek(games, pinnedWeek) : games)
  const weekForTab = (target: BoardTab) => pinnedWeek ?? defaultWeek(games, weekKeys, target)
  const activeWeek = weekForTab(tab)
  const weekIndex = weekKeys.indexOf(activeWeek)
  const weekGames = gamesInWeek(games, activeWeek)
  const upcomingCount = gamesInWeek(games, weekForTab('upcoming')).filter(game => game.status === 'scheduled').length
  const liveCount = gamesInWeek(games, weekForTab('live')).filter(game => statuses.live.includes(game.status)).length
  const filtered = weekGames.filter(game => statuses[tab].includes(game.status) &&
    `${game.away_team} ${game.away_abbr} ${game.home_team} ${game.home_abbr}`.toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a, b) => (tab === 'results' ? -1 : 1) * (Date.parse(a.starts_at) - Date.parse(b.starts_at)) || a.id - b.id)

  function setTab(value: BoardTab) {
    setParams(current => {
      const next = new URLSearchParams(current)
      next.set('view', value)
      return next
    }, { replace: true })
  }

  function chooseWeek(value: string) {
    setParams(current => {
      const next = new URLSearchParams(current)
      next.set('week', value)
      if (value !== 'all') next.delete('view')
      return next
    }, { replace: true })
  }
  return <section id="matchups">
    <header className="research-heading board-heading">
      <div>
        <h1>NFL matchups</h1>
        <p>{live ? 'Compare model win chances with DraftKings moneylines.' : 'Explore the slip builder with demo games and odds.'}</p>
      </div>
      {live && <dl className="board-freshness">
        <div><dt>Model data through</dt><dd>{feed.odds_model?.results_through ?? 'Unavailable'}</dd></div>
        <div><dt>Odds checked</dt><dd>{priceUpdate ? gameTime(priceUpdate) : 'Unavailable'}</dd></div>
      </dl>}
    </header>
    {live && feed.state === 'delayed' && <div className="feed-status feed-delayed" role="status"><strong>NFL updates delayed</strong><span>{feed.message ?? 'Showing the last schedule update.'}</span></div>}
    {live && feed.draftkings?.message && <div className="feed-status" role="status"><strong>DraftKings moneylines</strong><span>{feed.draftkings.message}</span></div>}
    <div className="research-controls">
      <div className="research-filters">
        {live && weeks.length > 0 && <div className="research-field">
          <label htmlFor="nfl-week">Season week</label>
          <div className="research-week-picker">
            <button type="button" className="icon-button" aria-label="Previous week" title="Previous week"
              disabled={weekIndex <= 0} onClick={() => chooseWeek(weekKeys[weekIndex - 1])}><ChevronLeft size={17} /></button>
            <select id="nfl-week" value={activeWeek} onChange={e => chooseWeek(e.target.value)}>
              <option value="all">All weeks</option>
              {weeks.map(week => <option key={weekKey(week)} value={weekKey(week)}>{week.season_year} · {week.label}</option>)}
            </select>
            <button type="button" className="icon-button" aria-label="Next week" title="Next week"
              disabled={weekIndex === -1 || weekIndex === weeks.length - 1}
              onClick={() => chooseWeek(weekKeys[weekIndex + 1])}><ChevronRight size={17} /></button>
          </div>
        </div>}
        <label className="research-field research-search">
          <span>Search teams</span>
          <span className="research-search-input"><Search size={16} aria-hidden="true" /><input placeholder="Team name or abbreviation" value={search} onChange={e => setSearch(e.target.value)} /></span>
        </label>
      </div>
      <div className="research-tabs" role="group" aria-label="Matchup status">
        <button aria-pressed={tab === 'upcoming'} onClick={() => setTab('upcoming')}>Upcoming <span>{upcomingCount}</span></button>
        {live && <button aria-pressed={tab === 'live'} onClick={() => setTab('live')}>Live <span>{liveCount}</span></button>}
        <button aria-pressed={tab === 'results'} onClick={() => setTab('results')}>Results</button>
      </div>
    </div>
    {live && tab === 'upcoming' && filtered.length > 0 && <p className="research-guide"><strong>Break-even</strong> is the win rate required by the posted price. The gap is the model’s win chance minus that rate, in percentage points.</p>}
    <div className="games-list">{filtered.map(game => <GameCard key={game.id} game={game} selections={selections} onSelect={onSelect} />)}</div>
    {!filtered.length && <div className="empty-state"><Search size={26} /><h2>{search ? 'No matching teams' : tab === 'results' ? 'No results for this week' : tab === 'live' ? 'No games in progress' : 'No upcoming matchups'}</h2>{search && <p>Try another team name or abbreviation.</p>}</div>}
    {live && <p className="research-attribution">Schedules and final scores from <a href="https://github.com/nflverse/nflverse-data" target="_blank" rel="noreferrer">nflverse</a> under <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a>. DraftKings prices are supplied by The Odds API. Model win chances are conditional on a decisive result.</p>}
  </section>
}
