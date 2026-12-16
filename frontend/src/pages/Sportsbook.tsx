import { useState } from 'react'
import { ArrowDown, ArrowUpRight, Search, SlidersHorizontal, Trophy } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { isOpen } from '../format'
import type { FeedStatus, Game, Outcome, Selection } from '../types'
import GameCard from '../components/GameCard'
import ModelPanel from '../components/ModelPanel'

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

export default function Sportsbook({ games, feed, selections, onSelect }: { games: Game[]; feed: FeedStatus | null; selections: Selection[]; onSelect: (game: Game, outcome: Outcome) => void }) {
  const live = feed?.mode === 'live'
  const [search, setSearch] = useState('')
  const [params, setParams] = useSearchParams()
  const weeks = [...new Map(games.flatMap(game => game.schedule ? [[weekKey(game.schedule), game.schedule] as const] : [])).values()]
    .sort((a, b) => a.season_year - b.season_year || a.season_type - b.season_type || a.week_number - b.week_number)
  const selectedWeek = params.get('week') || 'all'
  const activeWeek = weeks.some(week => weekKey(week) === selectedWeek) ? selectedWeek : 'all'
  const weekGames = gamesInWeek(games, activeWeek)
  const view = params.get('view')
  const tab = view === 'upcoming' || view === 'live' || view === 'results' ? view : defaultTab(weekGames)
  const filtered = weekGames.filter(game => statuses[tab].includes(game.status) && `${game.away_team} ${game.home_team}`.toLowerCase().includes(search.toLowerCase()))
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
      if (value === 'all') next.delete('week')
      else next.set('week', value)
      next.delete('view')
      return next
    }, { replace: true })
  }
  return <>
    <section className="hero">
      <div className="hero-copy"><span className="hero-kicker"><span className="status-dot" /> NFL GAME PREDICTIONS</span><h1>Build your<br /><em>bet slip.</em></h1><p>Compare NFL win probabilities with posted odds and preview the payout for singles and parlays.</p><a href="#matchups" className="hero-link">Find your next pick <ArrowDown size={15} /></a></div>
      <div className="field-art" aria-hidden="true"><div className="field-lines"><span>10</span><span>20</span><span>30</span><span>40</span><span>50</span></div><div className="field-route"><div className="route-dot" /><div className="route-line" /><ArrowUpRight className="route-arrow" size={66} strokeWidth={1.5} /></div><div className="field-ball">S</div><span className="field-caption">MAKE YOUR MOVE.</span></div>
      <span className="hero-corner">SIDELINE NFL</span>
    </section>
    <div className="intro-strip"><Trophy size={17} /><span><strong>NFL picks &amp; payouts</strong></span><span className="intro-separator" /><span>{live ? 'NFL model picks · DraftKings moneylines' : 'Demo matchups and odds'}</span></div>
    {live && <div className={`feed-status ${feed?.state === 'delayed' ? 'feed-delayed' : ''}`} role="status"><strong>{feed?.state === 'ready' ? 'NFL results · nflverse' : 'NFL updates delayed'}</strong><span>{feed?.last_success ? `Last refreshed ${new Date(feed.last_success).toLocaleTimeString()}. Checks every ${feed.poll_seconds} seconds.` : 'Connecting to the NFL score feed…'}</span>{feed?.message && <span>{feed.message}</span>}</div>}
    {live && <ModelPanel model={feed?.odds_model} />}
    {live && feed.draftkings?.message && <div className="feed-status" role="status"><strong>DraftKings moneylines</strong><span>{feed.draftkings.message}</span></div>}
    <section id="matchups" className="matchups-section">
      <div className="section-heading"><div><span className="eyebrow">THE BOARD</span><h2>NFL Football <span>{weekGames.filter(isOpen).length} games open</span></h2></div><span className="league-chip">NFL</span></div>
      {live && <div className="week-filter"><label htmlFor="nfl-week">Season week</label><select id="nfl-week" value={activeWeek} onChange={e => chooseWeek(e.target.value)}><option value="all">All weeks</option>{weeks.map(week => <option key={weekKey(week)} value={weekKey(week)}>{week.season_year} · {week.label}</option>)}</select><span>{activeWeek === 'all' ? 'Remaining season and saved results' : `${weekGames.length} game${weekGames.length === 1 ? '' : 's'} this week`}</span></div>}
      <div className="board-toolbar"><div className="tabs"><button aria-pressed={tab === 'upcoming'} className={tab === 'upcoming' ? 'active' : ''} onClick={() => setTab('upcoming')}>Upcoming <span>{weekGames.filter(game => game.status === 'scheduled').length}</span></button>{live && <button aria-pressed={tab === 'live'} className={tab === 'live' ? 'active' : ''} onClick={() => setTab('live')}>Live <span>{weekGames.filter(game => statuses.live.includes(game.status)).length}</span></button>}<button aria-pressed={tab === 'results'} className={tab === 'results' ? 'active' : ''} onClick={() => setTab('results')}>Results</button></div><label className="search-input"><Search size={15} /><input aria-label="Search teams" placeholder="Search teams" value={search} onChange={e => setSearch(e.target.value)} /></label></div>
      <div className="board-caption"><span><span className="status-dot" /> {tab === 'upcoming' ? 'PRE-GAME MARKETS' : tab === 'live' ? 'GAMES IN PROGRESS' : 'FINAL SCORES'}</span><span><SlidersHorizontal size={12} /> {live ? 'DraftKings via The Odds API' : 'Demo American odds'}</span></div>
      <div className="games-list">{filtered.map(game => <GameCard key={game.id} game={game} selections={selections} onSelect={onSelect} />)}</div>
      {!filtered.length && <div className="empty-state"><Search size={28} /><h3>{search ? 'No matching teams' : tab === 'results' ? 'The final whistle is still to come' : 'The board is clear'}</h3><p>{search ? 'Try another team name.' : live ? tab === 'live' ? 'No games are in progress right now.' : tab === 'results' ? 'Final scores will appear here automatically.' : 'No upcoming games loaded. The schedule refreshes automatically.' : tab === 'results' ? 'No demo results yet.' : 'All demo games have ended.'}</p></div>}
      <p className="board-note">{live ? 'Published schedules and final results from nflverse. Experimental moneyline probabilities are conditional on no tie; ties refund stakes. No live play-by-play scores. Live prices currently cover moneylines. Estimates for later weeks will change as more games are played.' : 'Fictional fixtures. Mock odds.'} Game times shown in your local time zone.</p>
    </section>
    {live && <p className="data-attribution">Data: <a href="https://github.com/nflverse/nflverse-data" target="_blank" rel="noreferrer">nflverse and credited providers</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a> · Transformed into rolling features and model estimates. No affiliation or endorsement.</p>}
  </>
}
