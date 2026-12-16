import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Check, LoaderCircle, Ticket, Trash2, X } from 'lucide-react'
import { api } from '../api'
import { marketName, money, odds } from '../format'
import type { ParlayQuote, Quote, Selection } from '../types'

interface Props {
  selections: Selection[]
  balance: number
  onRemove: (id: number) => void
  onClear: () => void
  onPlace: (selection: Selection, stake: string, requestId: string) => Promise<void>
  onPlaceParlay: (selections: Selection[], stake: string, requestId: string) => Promise<void>
  drawerOpen: boolean
  isCompact: boolean
  onClose: () => void
}

function SlipItem({ selection, balance, onRemove, onPlace }: Pick<Props, 'balance' | 'onRemove' | 'onPlace'> & { selection: Selection }) {
  const [stake, setStake] = useState('')
  const [quote, setQuote] = useState<Quote | null>(null)
  const [error, setError] = useState('')
  const [placing, setPlacing] = useState(false)
  const [quoting, setQuoting] = useState(false)
  const requestId = useRef(crypto.randomUUID())
  const { game, outcome } = selection
  const validStake = /^\d+(\.\d{1,2})?$/.test(stake) && Number(stake) > 0 && Number(stake) <= 1_000_000
  const tooLarge = Number(stake) * 100 > balance

  useEffect(() => {
    let cancelled = false
    setQuote(null)
    setError('')
    setQuoting(validStake)
    if (!validStake) return
    const timer = setTimeout(() => {
      api.quote(outcome.id, stake, outcome.odds).then(value => { if (!cancelled) setQuote(value) })
        .catch((err: Error) => { if (!cancelled) setError(err.message) })
        .finally(() => { if (!cancelled) setQuoting(false) })
    }, 250)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [stake, outcome.id, validStake])

  function changeStake(value: string) {
    setQuote(null)
    requestId.current = crypto.randomUUID()
    setStake(value)
  }
  async function submit() {
    setPlacing(true)
    setError('')
    try { await onPlace(selection, stake, requestId.current) }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to place bet.') }
    finally { setPlacing(false) }
  }

  return <div className="slip-item">
    <div className="flex items-center justify-between gap-2"><span className="eyebrow">{marketName[outcome.market]}</span><button className="icon-button" aria-label={`Remove ${outcome.label}`} disabled={placing} onClick={() => onRemove(outcome.id)}><X size={15} /></button></div>
    <div className="slip-pick"><strong>{outcome.label}</strong><b>{odds(outcome.odds)}</b></div>
    <p className="slip-matchup">{game.away_abbr} @ {game.home_abbr} <span>· NFL</span></p>
    <label className="input-label" htmlFor={`stake-${outcome.id}`}>Virtual wager</label>
    <div className="wager-input"><span>$</span><input id={`stake-${outcome.id}`} inputMode="decimal" type="text" autoComplete="off" placeholder="0.00" value={stake} disabled={placing} onChange={e => changeStake(e.target.value)} /><span>USD</span></div>
    <div className="quick-stakes">{[25, 50, 100].map(amount => <button key={amount} disabled={placing} onClick={() => changeStake(String(amount))}>${amount}</button>)}</div>
    <div className="return-row"><span>Potential profit</span><span>{quote ? money(quote.profit_cents) : '—'}</span></div>
    <div className="return-row total-return"><span>Total return <small>Includes wager</small></span><strong>{quoting ? <LoaderCircle size={17} className="animate-spin" /> : quote ? money(quote.potential_return_cents) : '$0.00'}</strong></div>
    {(error || tooLarge || (stake && !validStake)) && <p className="field-error" role="alert">{tooLarge ? 'Wager exceeds your virtual balance.' : error || 'Enter an amount of at least $0.01 with up to two decimal places.'}</p>}
    <button className="primary-button place-button" disabled={placing || !quote || tooLarge || quoting} onClick={submit}>{placing ? <><LoaderCircle size={16} className="animate-spin" /> Placing bet…</> : <>Place single bet <ArrowUpRight size={17} /></>}</button>
  </div>
}

export default function BetSlip(props: Props) {
  const [mode, setMode] = useState<'single' | 'parlay'>('single')
  const [stake, setStake] = useState('')
  const [quote, setQuote] = useState<ParlayQuote | null>(null)
  const [error, setError] = useState('')
  const [placing, setPlacing] = useState(false)
  const [quoting, setQuoting] = useState(false)
  const requestId = useRef(crypto.randomUUID())
  const ids = props.selections.map(item => `${item.outcome.id}:${item.outcome.odds}`).join(',')
  const validStake = /^\d+(\.\d{1,2})?$/.test(stake) && Number(stake) > 0 && Number(stake) <= 1_000_000
  const tooLarge = Number(stake) * 100 > props.balance
  const sameGame = new Set(props.selections.map(item => item.game.id)).size !== props.selections.length
  const validLegs = props.selections.length >= 2 && props.selections.length <= 10 && !sameGame

  useEffect(() => { requestId.current = crypto.randomUUID() }, [ids])

  useEffect(() => {
    let cancelled = false
    setQuote(null)
    setError('')
    setQuoting(validLegs && validStake)
    if (!validLegs || !validStake) return
    const timer = setTimeout(() => {
      api.parlayQuote(props.selections, stake).then(value => { if (!cancelled) setQuote(value) })
        .catch((err: Error) => { if (!cancelled) setError(err.message) })
        .finally(() => { if (!cancelled) setQuoting(false) })
    }, 250)
    return () => { cancelled = true; clearTimeout(timer) }
    // The odds and IDs identify the quoted slip; a new array on refresh does not change it.
  }, [ids, stake, validLegs, validStake])

  function changeStake(value: string) { setStake(value); setQuote(null); requestId.current = crypto.randomUUID() }
  async function submitParlay() {
    setPlacing(true)
    setError('')
    try { await props.onPlaceParlay(props.selections, stake, requestId.current); setStake(''); setQuote(null); requestId.current = crypto.randomUUID() }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to place parlay.') }
    finally { setPlacing(false) }
  }
  return <aside className={`bet-slip ${props.drawerOpen ? 'drawer-open' : ''}`} id="bet-slip" role={props.isCompact && props.drawerOpen ? 'dialog' : undefined} aria-modal={props.isCompact && props.drawerOpen ? true : undefined} aria-label={props.isCompact && props.drawerOpen ? 'Bet slip' : undefined}>
    <div className="slip-title"><div><Ticket size={19} /><h2>Bet slip</h2><span className="count-badge">{props.selections.length}</span></div><div className="slip-actions">{props.selections.length > 0 && <button className="icon-button" onClick={props.onClear} aria-label="Clear bet slip"><Trash2 size={15} /></button>}<button className="icon-button slip-close" onClick={props.onClose} aria-label="Close bet slip"><X size={19} /></button></div></div>
    <div className="slip-tabs" role="tablist" aria-label="Bet type"><button role="tab" aria-selected={mode === 'single'} className={mode === 'single' ? 'active' : ''} onClick={() => setMode('single')}><Check size={13} /> Singles</button><button role="tab" aria-selected={mode === 'parlay'} className={mode === 'parlay' ? 'active' : ''} onClick={() => setMode('parlay')}>Parlay</button></div>
    <div className="slip-content">
    {props.selections.length ? mode === 'single' ? props.selections.map(selection => <SlipItem key={selection.outcome.id} {...props} selection={selection} />) : <div className="slip-item"><p className="muted text-sm">Combine 2–10 picks from different games into one virtual wager.</p>{props.selections.map(({ game, outcome }) => <div key={outcome.id} className="parlay-pick"><div><span className="eyebrow">{marketName[outcome.market]} · {game.away_abbr} @ {game.home_abbr}</span><strong>{outcome.label}</strong></div><b>{odds(outcome.odds)}</b><button className="icon-button" aria-label={`Remove ${outcome.label}`} disabled={placing} onClick={() => props.onRemove(outcome.id)}><X size={15} /></button></div>)}<label className="input-label" htmlFor="parlay-stake">Virtual wager</label><div className="wager-input"><span>$</span><input id="parlay-stake" inputMode="decimal" type="text" autoComplete="off" placeholder="0.00" value={stake} disabled={placing} onChange={e => changeStake(e.target.value)} /><span>USD</span></div><div className="quick-stakes">{[25, 50, 100].map(amount => <button key={amount} disabled={placing} onClick={() => changeStake(String(amount))}>${amount}</button>)}</div><div className="return-row"><span>Combined odds</span><strong>{quote ? `${Number(quote.decimal_odds).toFixed(2)}× (${odds(quote.odds)})` : '—'}</strong></div><div className="return-row"><span>Potential profit</span><span>{quote ? money(quote.profit_cents) : '—'}</span></div><div className="return-row total-return"><span>Total return <small>Includes wager</small></span><strong>{quoting ? <LoaderCircle size={17} className="animate-spin" /> : quote ? money(quote.potential_return_cents) : '$0.00'}</strong></div><p className="muted text-sm">A losing leg loses the parlay. Pushed legs drop out and reduce the return. Maximum total return: $1,000,000.</p>{(error || tooLarge || (stake && !validStake) || sameGame || props.selections.length > 10) && <p className="field-error" role="alert">{tooLarge ? 'Wager exceeds your virtual balance.' : sameGame ? 'Choose only one pick per game.' : props.selections.length > 10 ? 'Parlays can have at most 10 legs.' : error || 'Enter an amount of at least $0.01 with up to two decimal places.'}</p>}<button className="primary-button place-button" disabled={placing || !quote || tooLarge || quoting || !validLegs} onClick={submitParlay}>{placing ? <><LoaderCircle size={16} className="animate-spin" /> Placing parlay…</> : <>Place parlay <ArrowUpRight size={17} /></>}</button></div> : <div className="empty-slip"><div className="ticket-illustration"><Ticket size={35} strokeWidth={1.2} /></div><h3>Your next pick starts here</h3><p>Select any odds to add a pick.<br />Then back it with virtual cash.</p><div className="empty-slip-dots"><span /><span /><span /></div></div>}
    <div className="slip-footer"><span className="status-dot" /><span>Virtual money. Real game-day energy.</span></div>
    <div className="how-it-works"><span className="eyebrow">THE PLAYBOOK</span><h3>A little practice.<br />A lot of possibility.</h3><ol><li><span>01</span> Find your matchup</li><li><span>02</span> Pick your odds & wager</li><li><span>03</span> Track your result</li></ol></div>
    </div>
  </aside>
}
