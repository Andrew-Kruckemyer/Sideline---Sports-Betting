import { useCallback, useEffect, useState } from 'react'
import { Activity, ArrowUpRight, CheckCircle2, ChevronRight, CircleHelp, FlaskConical, LayoutGrid, LoaderCircle, Menu, RefreshCw, ShieldCheck, Ticket, Wallet, X } from 'lucide-react'
import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import { isOpen, money } from './format'
import type { Bet, FeedStatus, Game, Outcome, Selection, User } from './types'
import BetSlip from './components/BetSlip'
import Sportsbook from './pages/Sportsbook'
import MyBets from './pages/MyBets'
import Simulator from './pages/Simulator'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [games, setGames] = useState<Game[]>([])
  const [feed, setFeed] = useState<FeedStatus | null>(null)
  const [bets, setBets] = useState<Bet[]>([])
  const [selections, setSelections] = useState<Selection[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const [mobileNav, setMobileNav] = useState(false)
  const [help, setHelp] = useState(false)
  const [slipVisible, setSlipVisible] = useState(false)

  const refresh = useCallback(async () => {
    // Initialize the HttpOnly account cookie before making user-specific requests.
    await api.me()
    // Read scores first, then account/history so newly settled returns are visible.
    const [events, feedStatus] = await Promise.all([api.events(), api.feed()])
    const [account, history] = await Promise.all([api.me(), api.bets()])
    setUser(account)
    setGames(events)
    setFeed(feedStatus)
    setBets(history)
    setSelections(current => current.filter(item => events.some(event => event.id === item.game.id && isOpen(event))))
    setError('')
  }, [])

  useEffect(() => {
    // Avoid creating two accounts during React's development StrictMode replay.
    let cancelled = false
    const timer = setTimeout(() => {
      refresh().catch((err: Error) => { if (!cancelled) setError(err.message || 'Unable to reach the sportsbook.') })
        .finally(() => { if (!cancelled) setLoading(false) })
    }, 0)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [refresh])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), 6500)
    return () => clearTimeout(timer)
  }, [toast])

  useEffect(() => {
    const slip = document.getElementById('bet-slip')
    if (!slip) return
    const observer = new IntersectionObserver(entries => setSlipVisible(entries[0].isIntersecting))
    observer.observe(slip)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    function onFocus() { refresh().catch(() => { /* Existing data stays visible until a successful refresh. */ }) }
    const timer = window.setInterval(() => {
      if (!document.hidden) refresh().catch(() => setError('Updates are paused. Showing previously loaded scores.'))
    }, 30_000)
    window.addEventListener('focus', onFocus)
    return () => { window.removeEventListener('focus', onFocus); window.clearInterval(timer) }
  }, [refresh])

  function select(game: Game, outcome: Outcome) {
    setSelections(current => current.some(item => item.outcome.id === outcome.id) ? current.filter(item => item.outcome.id !== outcome.id) : [...current, { game, outcome }])
  }

  async function place(selection: Selection, stake: string, requestId: string) {
    const bet = await api.place(selection.outcome.id, stake, requestId)
    setSelections(current => current.filter(item => item.outcome.id !== selection.outcome.id))
    setToast(`Bet #${bet.id} placed. ${money(bet.stake_cents)} on ${bet.label}.`)
    try { await refresh() } catch { setError('Your bet was saved. Refresh to reload your balance and bet history.') }
  }

  async function settled(message: string) {
    setToast(message)
    try { await refresh() } catch { setError('The result was saved. Refresh to reload your balance and bets.') }
  }

  async function retry() {
    setLoading(true)
    try { await refresh() } catch { setError('Cannot connect to the backend. Start FastAPI on port 8000, then try again.') }
    finally { setLoading(false) }
  }

  return <div className="app-shell">
    {mobileNav && <button className="sidebar-scrim" aria-label="Close navigation" onClick={() => setMobileNav(false)} />}
    <aside className={`sidebar ${mobileNav ? 'mobile-open' : ''}`}>
      <Link to="/" className="brand" onClick={() => setMobileNav(false)}><span className="brand-mark">s<span /></span>sideline<span className="brand-period">.</span></Link>
      <span className="sidebar-label">THE CLUBHOUSE</span>
      <nav className="main-nav" aria-label="Main navigation"><NavLink to="/" end onClick={() => setMobileNav(false)}><LayoutGrid size={18} /> Sportsbook <ChevronRight size={14} className="nav-chevron" /></NavLink><NavLink to="/my-bets" onClick={() => setMobileNav(false)}><Ticket size={18} /> My Bets {bets.some(bet => bet.status === 'pending') && <span className="nav-count">{bets.filter(bet => bet.status === 'pending').length}</span>}</NavLink>{feed?.mode === 'demo' && <NavLink to="/simulator" onClick={() => setMobileNav(false)}><FlaskConical size={18} /> Simulator</NavLink>}</nav>
      <div className="sidebar-divider" /><span className="sidebar-label">ON THE BOARD</span><Link to="/" className="sport-link" onClick={() => setMobileNav(false)}><span className="football-icon">◈</span><span>NFL Football</span><span>{games.filter(isOpen).length}</span></Link>
      <div className="more-sports"><span>MORE SPORTS</span><p>A bigger playbook<br />is on the way.</p><span className="coming-soon">COMING SOON <ArrowUpRight size={11} /></span></div>
      <div className="sidebar-bottom"><div className="practice-card"><ShieldCheck size={22} /><strong>All play. Always.</strong><p>No deposits. No real money.<br />Just a feel for the game.</p></div><button className="help-button" onClick={() => setHelp(true)}><CircleHelp size={16} /> How Sideline works <ArrowUpRight size={13} /></button><span className="sidebar-version">SIDELINE / PHASE 01</span></div>
    </aside>
    <div className="main-shell"><header className="topbar"><div className="topbar-left"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMobileNav(true)}><Menu size={22} /></button><span className="live-indicator"><Activity size={15} /> THE VIRTUAL SPORTSBOOK</span><span className="practice-badge">PRACTICE MODE</span></div><div className="balance-box"><span className="wallet-icon"><Wallet size={18} /></span><div><span>VIRTUAL BALANCE</span><strong>{user ? money(user.balance_cents) : '—'}</strong></div><span className="account-avatar" title="Your browser's demo account">P1</span></div></header>
      <div className="workspace"><main className="main-content">
        {error && <div className="error-banner" role="alert"><div><strong>Connection needs a timeout</strong><p>{error.includes('fetch') || error.includes('JSON') ? 'Cannot reach FastAPI. Make sure the backend is running on port 8000.' : error}</p></div><button className="secondary-button" onClick={retry} disabled={loading}><RefreshCw size={15} /> Retry</button></div>}
        {loading && !user ? <div className="loading-state"><LoaderCircle className="animate-spin" size={29} /><h2>Getting the board ready…</h2></div> : <Routes><Route path="/" element={<Sportsbook games={games} feed={feed} selections={selections} onSelect={select} />} /><Route path="/my-bets" element={<MyBets bets={bets} live={feed?.mode === 'live'} />} /><Route path="/simulator" element={<Simulator games={games.filter(game => game.source === 'demo')} live={feed?.mode === 'live'} onSettled={settled} />} /><Route path="*" element={<div className="empty-state"><h1>Out of bounds.</h1><p>This page isn't on the playbook.</p><Link className="secondary-button" to="/">Back to the sportsbook</Link></div>} /></Routes>}
        <footer className="site-footer"><span className="footer-brand">sideline.</span><p>A virtual sportsbook for learning and entertainment.<br />Virtual funds have no cash value. No real-money wagering.</p><span>PLAY THE GAME.<br />KEEP IT VIRTUAL.</span></footer>
      </main><BetSlip selections={selections} balance={user?.balance_cents ?? 0} onRemove={id => setSelections(current => current.filter(item => item.outcome.id !== id))} onClear={() => setSelections([])} onPlace={place} /></div>
    </div>
    {selections.length > 0 && !slipVisible && <a className="mobile-slip-jump" href="#bet-slip"><span><Ticket size={16} /> {selections.length} pick{selections.length === 1 ? '' : 's'} in your slip</span><strong>View bet slip ↓</strong></a>}
    {toast && <div className="toast" role="status"><CheckCircle2 size={21} /><span>{toast}</span><button className="icon-button" aria-label="Dismiss notification" onClick={() => setToast('')}><X size={16} /></button></div>}
    {help && <div className="modal-backdrop" onClick={() => setHelp(false)}><section className="help-modal" role="dialog" aria-modal="true" aria-labelledby="help-title" onClick={e => e.stopPropagation()}><div className="flex items-center justify-between"><span className="eyebrow">WELCOME TO SIDELINE</span><button autoFocus className="icon-button" aria-label="Close help" onClick={() => setHelp(false)}><X size={20} /></button></div><h2 id="help-title">Your game. Your playbook.</h2><p>Start with $10,000 in virtual cash. Choose moneyline to pick the winner, spread to back a team with a points adjustment, or total to predict combined points.</p><p>Add picks to the slip and give each its own wager. Every bet is a separate single. Your potential return includes your original wager.</p><p>{feed?.mode === 'live' ? 'Real NFL scores refresh automatically. Bets settle when the provider reports a final score. Moneyline odds are fixed demo prices; spread and total markets are not offered for real games.' : 'Enter final scores in Simulator to settle bets.'} Ties on a market are pushes and return your wager. This browser keeps your demo account; clearing its cookie starts a new one.</p><button className="primary-button" onClick={() => setHelp(false)}>Let's play <ArrowUpRight size={16} /></button></section></div>}
  </div>
}
