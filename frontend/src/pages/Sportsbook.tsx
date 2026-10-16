import { useState } from 'react'
import { ArrowDown, ArrowUpRight, Search, SlidersHorizontal, Trophy } from 'lucide-react'
import { isOpen } from '../format'
import type { Game, Outcome, Selection } from '../types'
import GameCard from '../components/GameCard'

export default function Sportsbook({ games, selections, onSelect }: { games: Game[]; selections: Selection[]; onSelect: (game: Game, outcome: Outcome) => void }) {
  const [search, setSearch] = useState('')
  const [tab, setTab] = useState<'upcoming' | 'results'>('upcoming')
  const filtered = games.filter(game => (tab === 'upcoming' ? game.status === 'scheduled' : game.status === 'final') && `${game.away_team} ${game.home_team}`.toLowerCase().includes(search.toLowerCase()))
  return <>
    <section className="hero">
      <div className="hero-copy"><span className="hero-kicker"><span className="status-dot" /> ALL GAME. NO STAKES.</span><h1>Big calls.<br /><em>Zero risk.</em></h1><p>Your picks. Your playbook. Start with $10,000<br className="desktop-break" /> in virtual cash and make game day yours.</p><a href="#matchups" className="hero-link">Find your next pick <ArrowDown size={15} /></a></div>
      <div className="field-art" aria-hidden="true"><div className="field-lines"><span>10</span><span>20</span><span>30</span><span>40</span><span>50</span></div><div className="field-route"><div className="route-dot" /><div className="route-line" /><ArrowUpRight className="route-arrow" size={66} strokeWidth={1.5} /></div><div className="field-ball">S</div><span className="field-caption">MAKE YOUR MOVE.</span></div>
      <span className="hero-corner">THE VIRTUAL SPORTSBOOK / VOL. 01</span>
    </section>
    <div className="intro-strip"><Trophy size={17} /><span>All the action. <strong>All virtual.</strong></span><span className="intro-separator" /><span>Mock matchups & odds · Built for practice</span></div>
    <section id="matchups" className="matchups-section">
      <div className="section-heading"><div><span className="eyebrow">THE BOARD</span><h2>NFL Football <span>{games.filter(isOpen).length} games open</span></h2></div><span className="league-chip">NFL</span></div>
      <div className="board-toolbar"><div className="tabs"><button className={tab === 'upcoming' ? 'active' : ''} onClick={() => setTab('upcoming')}>Upcoming <span>{games.filter(game => game.status === 'scheduled').length}</span></button><button className={tab === 'results' ? 'active' : ''} onClick={() => setTab('results')}>Results</button></div><label className="search-input"><Search size={15} /><input aria-label="Search teams" placeholder="Search teams" value={search} onChange={e => setSearch(e.target.value)} /></label></div>
      <div className="board-caption"><span><span className="status-dot" /> {tab === 'upcoming' ? 'PRE-GAME MARKETS' : 'FINAL SCORES'}</span><span><SlidersHorizontal size={12} /> American odds</span></div>
      <div className="games-list">{filtered.map(game => <GameCard key={game.id} game={game} selections={selections} onSelect={onSelect} />)}</div>
      {!filtered.length && <div className="empty-state"><Search size={28} /><h3>{search ? 'No matching teams' : tab === 'results' ? 'The final whistle is still to come' : 'The board is clear'}</h3><p>{search ? 'Try another team name.' : tab === 'results' ? 'Set a final score in the simulator to see results here.' : 'All mock games have been settled. View your results in My Bets.'}</p></div>}
      <p className="board-note">Fictional fixtures. Mock odds. Game times shown in your local time zone.</p>
    </section>
  </>
}
