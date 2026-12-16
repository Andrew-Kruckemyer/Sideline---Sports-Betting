import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, ArrowUpRight, ChevronRight, CircleHelp, LayoutGrid, LoaderCircle, Menu, RefreshCw, ShieldCheck, Ticket, X } from 'lucide-react'
import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import { isOpen } from './format'
import type { FeedStatus, Game, Outcome, Selection } from './types'
import BetSlip from './components/BetSlip'
import Sportsbook from './pages/Sportsbook'

export default function App() {
  const [games, setGames] = useState<Game[]>([])
  const [feed, setFeed] = useState<FeedStatus | null>(null)
  const [pickIds, setPickIds] = useState<number[]>(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem('sideline-picks') ?? '[]')
      return Array.isArray(saved) ? saved.filter((value: unknown) => Number.isSafeInteger(value)) : []
    } catch { return [] }
  })
  const available = new Map<number, Selection>()
  for (const game of games.filter(isOpen)) {
    for (const outcome of game.outcomes) available.set(outcome.id, { game, outcome })
  }
  const selections = pickIds.flatMap(id => {
    const pick = available.get(id)
    return pick ? [pick] : []
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [mobileNav, setMobileNav] = useState(false)
  const [help, setHelp] = useState(false)
  const [isCompact, setIsCompact] = useState(() => window.matchMedia('(max-width: 980px)').matches)
  const [slipOpen, setSlipOpen] = useState(false)
  const slipTrigger = useRef<HTMLAnchorElement>(null)

  const refresh = useCallback(async () => {
    const [events, feedStatus] = await Promise.all([api.events(), api.feed()])
    setGames(events)
    setFeed(feedStatus)
    setError('')
  }, [])

  useEffect(() => {
    let cancelled = false
    const timer = setTimeout(() => {
      refresh().catch((err: Error) => { if (!cancelled) setError(err.message || 'Unable to reach the sportsbook.') })
        .finally(() => { if (!cancelled) setLoading(false) })
    }, 0)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [refresh])

  useEffect(() => {
    try { localStorage.setItem('sideline-picks', JSON.stringify(pickIds)) } catch { /* The cart still works in memory. */ }
  }, [pickIds])

  useEffect(() => {
    const media = window.matchMedia('(max-width: 980px)')
    const update = () => { setIsCompact(media.matches); if (!media.matches) setSlipOpen(false) }
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])

  useEffect(() => {
    if (!slipOpen || !isCompact) return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const dialog = document.getElementById('bet-slip')
    dialog?.querySelector<HTMLButtonElement>('.slip-close')?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { closeSlip(); return }
      if (event.key !== 'Tab' || !dialog) return
      const controls = [...dialog.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), textarea, a[href]')]
      if (!controls.length) return
      const first = controls[0]
      const last = controls[controls.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => { document.body.style.overflow = previousOverflow; window.removeEventListener('keydown', onKeyDown) }
  }, [slipOpen, isCompact])

  useEffect(() => { if (!selections.length) setSlipOpen(false) }, [selections.length])

  function closeSlip() {
    setSlipOpen(false)
    requestAnimationFrame(() => slipTrigger.current?.focus())
  }

  useEffect(() => {
    function onFocus() { refresh().catch(() => { /* Existing data stays visible until a successful refresh. */ }) }
    const timer = window.setInterval(() => {
      if (!document.hidden) refresh().catch(() => setError('Updates are paused. Showing previously loaded scores.'))
    }, 30_000)
    window.addEventListener('focus', onFocus)
    return () => { window.removeEventListener('focus', onFocus); window.clearInterval(timer) }
  }, [refresh])

  function select(game: Game, outcome: Outcome) {
    setPickIds(current => {
      if (current.includes(outcome.id)) return current.filter(id => id !== outcome.id)
      const sameMarket = new Set(game.outcomes.filter(pick => pick.market === outcome.market).map(pick => pick.id))
      return [...current.filter(id => !sameMarket.has(id)), outcome.id]
    })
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
      <nav className="main-nav" aria-label="Main navigation"><NavLink to="/" end onClick={() => setMobileNav(false)}><LayoutGrid size={18} /> NFL Board <ChevronRight size={14} className="nav-chevron" /></NavLink></nav>
      <div className="sidebar-divider" /><span className="sidebar-label">ON THE BOARD</span><Link to="/" className="sport-link" onClick={() => setMobileNav(false)}><span className="football-icon">◈</span><span>NFL Football</span><span>{games.filter(isOpen).length}</span></Link>
      <div className="more-sports"><span>MORE SPORTS</span><p>A bigger playbook<br />is on the way.</p><span className="coming-soon">COMING SOON <ArrowUpRight size={11} /></span></div>
      <div className="sidebar-bottom"><div className="practice-card"><ShieldCheck size={22} /><strong>NFL pick analysis</strong><p>Compare model probabilities with sportsbook prices.</p></div><button className="help-button" onClick={() => setHelp(true)}><CircleHelp size={16} /> How Sideline works <ArrowUpRight size={13} /></button><span className="sidebar-version">SIDELINE / PHASE 01</span></div>
    </aside>
    <div className="main-shell"><header className="topbar"><div className="topbar-left"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMobileNav(true)}><Menu size={22} /></button><span className="live-indicator"><Activity size={15} /> NFL PICKS &amp; ODDS</span></div></header>
      <div className="workspace"><main className="main-content">
        {error && <div className="error-banner" role="alert"><div><strong>Connection needs a timeout</strong><p>{error.includes('fetch') || error.includes('JSON') ? 'Cannot reach FastAPI. Make sure the backend is running on port 8000.' : error}</p></div><button className="secondary-button" onClick={retry} disabled={loading}><RefreshCw size={15} /> Retry</button></div>}
        {loading && games.length === 0 ? <div className="loading-state"><LoaderCircle className="animate-spin" size={29} /><h2>Getting the board ready…</h2></div> : <Routes>
          <Route path="/" element={<Sportsbook games={games} feed={feed} selections={selections} onSelect={select} />} />
          <Route path="*" element={<div className="empty-state"><h1>Page unavailable</h1><Link className="secondary-button" to="/">Back to the NFL board</Link></div>} />
        </Routes>}
        <footer className="site-footer"><span className="footer-brand">sideline.</span><p>Independent NFL forecasts and payout estimates.</p></footer>
      </main><BetSlip selections={selections} onRemove={id => setPickIds(current => current.filter(pick => pick !== id))} onClear={() => setPickIds([])} drawerOpen={slipOpen} isCompact={isCompact} onClose={closeSlip} /></div>
    </div>
    {slipOpen && isCompact && <button className="slip-scrim" aria-label="Close bet slip" onClick={closeSlip} />}
    {selections.length > 0 && !slipOpen && <a ref={slipTrigger} className="mobile-slip-jump" href="#bet-slip" onClick={event => { event.preventDefault(); setSlipOpen(true) }}><span><Ticket size={16} /> {selections.length} pick{selections.length === 1 ? '' : 's'} in your slip</span><strong>View bet slip ↑</strong></a>}
    {help && <div className="modal-backdrop" onClick={() => setHelp(false)}>
      <section className="help-modal" role="dialog" aria-modal="true" aria-labelledby="help-title" onClick={event => event.stopPropagation()}>
        <div className="flex items-center justify-between"><h2 id="help-title">How Sideline works</h2><button autoFocus className="icon-button" aria-label="Close help" onClick={() => setHelp(false)}><X size={20} /></button></div>
        <p>Add picks to your slip, then enter a stake to preview the return at the displayed odds. Choose Parlay to preview 2–10 picks from different games.</p>
        <p>Break-even chance is the win rate the posted payout requires. Sideline estimates moneyline win chances with its NFL model. Parlay estimates assume independent games.</p>
        <button className="primary-button" onClick={() => setHelp(false)}>View the board <ArrowUpRight size={16} /></button>
      </section>
    </div>}
  </div>
}
