import { useState } from 'react'
import { ArrowUpRight, Clock3, Ticket, TrendingUp, Wallet } from 'lucide-react'
import { Link } from 'react-router-dom'
import { gameDate, marketName, money, odds } from '../format'
import type { Bet } from '../types'

export default function MyBets({ bets, live }: { bets: Bet[]; live: boolean }) {
  const [tab, setTab] = useState<'active' | 'completed'>('active')
  const active = bets.filter(bet => bet.status === 'pending')
  const completed = bets.filter(bet => bet.status !== 'pending')
  const visible = tab === 'active' ? active : completed
  const net = completed.reduce((sum, bet) => sum + bet.return_cents - bet.stake_cents, 0)
  return <section className="page-section">
    <span className="eyebrow">YOUR PLAYBOOK</span><div className="page-heading"><div><h1>My Bets<span>.</span></h1><p>Every pick. Every result. Your game-day record.</p></div><Link className="secondary-button" to="/">Find a pick <ArrowUpRight size={16} /></Link></div>
    <div className="stats-grid"><div className="stat-card"><Clock3 size={18} /><span>Active wagers</span><strong>{active.length}</strong></div><div className="stat-card"><Wallet size={18} /><span>In play</span><strong>{money(active.reduce((sum, bet) => sum + bet.stake_cents, 0))}</strong></div><div className="stat-card"><TrendingUp size={18} /><span>Settled profit / loss</span><strong className={net >= 0 ? 'positive' : 'negative'}>{net > 0 ? '+' : ''}{money(net)}</strong></div></div>
    <div className="tabs page-tabs"><button className={tab === 'active' ? 'active' : ''} onClick={() => setTab('active')}>Active <span>{active.length}</span></button><button className={tab === 'completed' ? 'active' : ''} onClick={() => setTab('completed')}>Completed <span>{completed.length}</span></button></div>
    <div className="bets-list">{visible.map(bet => <article key={bet.id} className="bet-card"><div className="bet-card-top"><span className="eyebrow">NFL <span> / </span> {marketName[bet.market]}</span><span className={`bet-status ${bet.status}`}>{bet.status === 'pending' ? 'Active' : bet.status === 'push' ? bet.event.status === 'cancelled' ? 'Cancelled · Refunded' : 'Push · Refunded' : bet.status}</span></div><div className="bet-card-pick"><h3>{bet.label}</h3><strong>{odds(bet.odds)}</strong></div><p className="muted text-sm">{bet.event.away_team} @ {bet.event.home_team}</p>{bet.event.status === 'final' && <p className="final-score">FINAL <strong>{bet.event.away_abbr} {bet.event.away_score} — {bet.event.home_abbr} {bet.event.home_score}</strong></p>}<div className="bet-money"><div><span>Wager</span><strong>{money(bet.stake_cents)}</strong></div><div><span>{bet.status === 'pending' ? 'Potential return' : 'Returned'}</span><strong className={bet.status === 'won' ? 'positive' : ''}>{money(bet.status === 'pending' ? bet.potential_return_cents : bet.return_cents)}</strong></div></div><div className="bet-receipt"><span>BET #{String(bet.id).padStart(5, '0')}</span><span>Placed {gameDate(bet.created_at)}</span></div></article>)}</div>
    {!visible.length && <div className="empty-state"><Ticket size={33} /><h3>{tab === 'active' ? 'Your first pick is waiting' : 'No results just yet'}</h3><p>{tab === 'active' ? 'Head to the sportsbook and back a team with virtual cash.' : live ? 'Bets settle automatically when final NFL scores arrive.' : 'Use the game simulator to settle your active bets.'}</p><Link className="secondary-button" to={tab === 'active' || live ? '/' : '/simulator'}>{tab === 'active' || live ? 'Explore the board' : 'Open simulator'}<ArrowUpRight size={16} /></Link></div>}
  </section>
}
