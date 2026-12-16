import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowUpRight, ChartNoAxesCombined, ChevronUp, CircleHelp, LayoutGrid, LoaderCircle, RefreshCw, Ticket, X } from 'lucide-react'
import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import { isOpen, marketName } from './format'
import { formatCents, slipIssue, slipPrice, stakeCents } from './slip'
import type { FeedStatus, Game, Outcome, Selection } from './types'
import BetSlip from './components/BetSlip'
import Sportsbook from './pages/Sportsbook'
import ModelPanel from './components/ModelPanel'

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
  const [stake, setStake] = useState('')
  const [help, setHelp] = useState(false)
  const [isCompact, setIsCompact] = useState(() => window.matchMedia('(max-width: 980px)').matches)
  const [slipOpen, setSlipOpen] = useState(false)
  const slipTrigger = useRef<HTMLButtonElement>(null)
  const replaceDialog = useRef<HTMLDialogElement>(null)
  const [replacement, setReplacement] = useState<{ previous: Outcome; next: Selection } | null>(null)

  useEffect(() => {
    const dialog = replaceDialog.current
    if (replacement && dialog && !dialog.open) {
      dialog.returnValue = ''
      dialog.showModal()
    }
  }, [replacement])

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
    dialog?.querySelector<HTMLButtonElement>('.slip-close')?.focus({ preventScroll: true })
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
    requestAnimationFrame(() => slipTrigger.current?.focus({ preventScroll: true }))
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
    if (pickIds.includes(outcome.id)) {
      setPickIds(current => current.filter(id => id !== outcome.id))
      return
    }
    const existing = selections.find(item => item.game.id === game.id)
    if (existing) {
      setReplacement({ previous: existing.outcome, next: { game, outcome } })
      return
    }
    setPickIds(current => [...current, outcome.id])
  }

  function finishReplacement(confirmed: boolean) {
    if (confirmed && replacement) {
      const { game, outcome } = replacement.next
      if (available.has(outcome.id)) {
        const otherOutcomes = new Set(game.outcomes.map(pick => pick.id))
        setPickIds(current => [...current.filter(id => !otherOutcomes.has(id)), outcome.id])
      }
    }
    setReplacement(null)
  }

  async function retry() {
    setLoading(true)
    try { await refresh() } catch { setError('Cannot connect to the backend. Start FastAPI on port 8000, then try again.') }
    finally { setLoading(false) }
  }

  const cents = stakeCents(stake)
  const hasMobileSlip = isCompact && selections.length > 0
  const showSlipBar = hasMobileSlip && !slipOpen
  const mobilePayout = showSlipBar && cents !== null && !slipIssue(selections)
    ? formatCents(slipPrice(selections).projectedReturn(cents)) : null

  return <div className={`research-app ${hasMobileSlip ? 'with-slip-bar' : ''}`}>
    <header className="research-header">
      <div className="research-header-inner">
        <Link to="/" className="research-brand" aria-label="Sideline home"><span className="research-mark" aria-hidden="true">s</span>sideline<span>.</span></Link>
        <nav className="research-nav" aria-label="Main navigation">
          <NavLink to="/" end><LayoutGrid size={15} /> NFL board</NavLink>
          <NavLink to="/model"><ChartNoAxesCombined size={15} /> Model performance</NavLink>
        </nav>
        <button className="icon-button research-help" aria-label="How Sideline works" onClick={() => setHelp(true)}><CircleHelp size={20} /></button>
      </div>
    </header>
    <div className="research-workspace">
      <main className="main-content">
        {error && <div className="error-banner" role="alert"><div><strong>Unable to refresh the board</strong><p>{error.includes('fetch') || error.includes('JSON') ? 'Cannot reach FastAPI. Make sure the backend is running on port 8000.' : error}</p></div><button className="secondary-button" onClick={retry} disabled={loading}><RefreshCw size={15} /> Retry</button></div>}
        {loading && !feed ? <div className="loading-state"><LoaderCircle className="animate-spin" size={29} /><h2>Getting the board ready…</h2></div> : <Routes>
          <Route path="/" element={<Sportsbook games={games} feed={feed} selections={selections} onSelect={select} />} />
          <Route path="/model" element={<section className="performance-page">
            <header className="research-heading"><h1>Model performance</h1><p>How Sideline’s NFL forecasts performed on games held out of training.</p></header>
            <ModelPanel model={feed?.odds_model} />
          </section>} />
          <Route path="*" element={<div className="empty-state"><h1>Page unavailable</h1><Link className="secondary-button" to="/">Back to the NFL board</Link></div>} />
        </Routes>}
      </main>
      <BetSlip selections={selections} stake={stake} onStake={setStake}
        onRemove={id => setPickIds(current => current.filter(pick => pick !== id))}
        onClear={() => { setPickIds([]); setStake('') }}
        drawerOpen={slipOpen} isCompact={isCompact} onClose={closeSlip} />
    </div>
    {slipOpen && isCompact && <button className="slip-scrim" aria-label="Close bet slip" onClick={closeSlip} />}
    {showSlipBar && <button ref={slipTrigger} type="button" className="research-slip-bar" aria-controls="bet-slip"
      aria-label="View bet slip" onClick={() => setSlipOpen(true)}>
      <span className="slip-bar-count"><Ticket size={17} /> {selections.length} {selections.length === 1 ? 'pick' : 'picks'}</span>
      <span className="slip-bar-value">{mobilePayout ? <><small>Projected payout</small><strong>{mobilePayout}</strong></> : <strong>View bet slip</strong>}</span>
      <ChevronUp size={19} />
    </button>}
    <dialog ref={replaceDialog} className="help-modal replace-pick-dialog" aria-labelledby="replace-pick-title"
      aria-describedby="replace-pick-description" onClose={event => finishReplacement(event.currentTarget.returnValue === 'replace')}>
      <h2 id="replace-pick-title">Replace this pick?</h2>
      <p id="replace-pick-description">{replacement && <>
        Replace {replacement.previous.label} ({marketName[replacement.previous.market]}) with {replacement.next.outcome.label} ({marketName[replacement.next.outcome.market]})? The slip supports one pick per game.
      </>}</p>
      <form method="dialog" className="replace-pick-actions">
        <button value="keep" className="secondary-button" autoFocus>Keep current pick</button>
        <button value="replace" className="primary-button">Replace pick</button>
      </form>
    </dialog>
    {help && <div className="modal-backdrop" onClick={() => setHelp(false)}>
      <section className="help-modal" role="dialog" aria-modal="true" aria-labelledby="help-title" onClick={event => event.stopPropagation()}>
        <div className="flex items-center justify-between"><h2 id="help-title">How Sideline works</h2><button autoFocus className="icon-button" aria-label="Close help" onClick={() => setHelp(false)}><X size={20} /></button></div>
        <p>Add picks to your slip, then enter a stake to preview the return at the displayed odds. One pick is a single. Add picks from different games to preview a parlay of up to 10 legs.</p>
        <p>Break-even chance is the win rate the posted payout requires. Sideline estimates moneyline win chances with its NFL model. Parlay estimates assume independent games.</p>
        <button className="primary-button" onClick={() => setHelp(false)}>View the board <ArrowUpRight size={16} /></button>
      </section>
    </div>}
  </div>
}
