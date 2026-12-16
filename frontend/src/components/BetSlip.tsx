import { useState } from 'react'
import { ArrowUpRight, Copy, Ticket, Trash2, X } from 'lucide-react'
import { gameDate, gameTime, marketName, odds } from '../format'
import { copySummary, draftKingsSlipUrl, formatCents, percent, slipPrice, stakeCents } from '../slip'
import type { Selection } from '../types'

interface Props {
  selections: Selection[]
  onRemove: (id: number) => void
  onClear: () => void
  drawerOpen: boolean
  isCompact: boolean
  onClose: () => void
}

function Pick({ selection, onRemove }: { selection: Selection; onRemove: Props['onRemove'] }) {
  const { game, outcome } = selection
  const isDraftKings = game.source === 'nflverse' && game.moneyline
  const line = outcome.line === null ? '' : ` ${outcome.market === 'spread' && Number(outcome.line) > 0 ? '+' : ''}${outcome.line}`
  return <div className="slip-leg">
    <div className="flex items-center justify-between gap-2">
      <span className="eyebrow">{marketName[outcome.market]} · {game.away_abbr} @ {game.home_abbr}</span>
      <button className="icon-button" aria-label={`Remove ${outcome.label}`} onClick={() => onRemove(outcome.id)}><X size={15} /></button>
    </div>
    <div className="slip-pick"><strong>{outcome.label}{line}</strong><b>{odds(outcome.odds)}</b></div>
    {isDraftKings && <p className="slip-matchup">DraftKings · {gameDate(isDraftKings.book_updated_at)} · {gameTime(isDraftKings.book_updated_at)}</p>}
  </div>
}

function SlipQuote({ selections, parlay, stake, onStake }: {
  selections: Selection[]; parlay: boolean; stake: string; onStake: (value: string) => void
}) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'manual'>('idle')
  const inputId = parlay ? 'parlay-stake' : `stake-${selections[0].outcome.id}`
  const price = slipPrice(selections)
  const cents = stakeCents(stake)
  const total = cents === null ? null : price.projectedReturn(cents)
  const summary = copySummary(selections, parlay)
  const sportsbook = draftKingsSlipUrl(selections)
  const compare = price.modelProbability === null ? null : (price.modelProbability - price.breakEven) * 100

  async function copy() {
    try {
      await navigator.clipboard.writeText(summary)
      setCopyState('copied')
    } catch {
      setCopyState('manual')
    }
  }

  return <>
    <div className="slip-probabilities">
      {parlay && <div className="return-row"><span>Combined decimal odds</span><strong>{price.decimal.toFixed(2)}×</strong></div>}
      <div className="return-row"><span>{parlay ? 'Model chance all legs win' : 'Model win chance'}</span><strong>{price.modelProbability === null ? 'Unavailable' : percent(price.modelProbability)}</strong></div>
      <div className="return-row"><span>Break-even chance</span><strong>{percent(price.breakEven)}</strong></div>
      {compare !== null && <div className="return-row"><span>Model vs. break-even</span><strong>{compare > 0 ? '+' : ''}{compare.toFixed(1)} pp</strong></div>}
      {parlay && price.modelProbability !== null && <p className="slip-note">Assumes game outcomes are independent and excludes ties.</p>}
      {!parlay && price.modelProbability === null && selections[0].outcome.market !== 'moneyline' && <p className="slip-note">Model probabilities are available for moneylines only.</p>}
    </div>
    <label className="input-label" htmlFor={inputId}>Stake to preview</label>
    <div className="wager-input"><span>$</span><input id={inputId} inputMode="decimal" type="text" autoComplete="off" placeholder="0.00" value={stake} onChange={e => onStake(e.target.value)} /><span>USD</span></div>
    {stake.trim() && cents === null && <p className="field-error" role="alert">Enter a positive amount with up to two decimal places.</p>}
    <div className="return-row"><span>Projected profit</span><span>{total === null || cents === null ? '—' : formatCents(total - cents)}</span></div>
    <div className="return-row total-return"><span>Projected payout <small>Includes stake</small></span><strong>{total === null ? '—' : formatCents(total)}</strong></div>
    {sportsbook && <a className="primary-button place-button" href={sportsbook} target="_blank" rel="noopener noreferrer">Open in DraftKings <ArrowUpRight size={17} /></a>}
    <button className="secondary-button slip-copy" onClick={copy}><Copy size={15} /> Copy {parlay ? 'slip' : 'pick'}</button>
    {copyState === 'copied' && <p className="slip-note" role="status">Copied to clipboard.</p>}
    {copyState === 'manual' && <textarea className="slip-copy-text" aria-label="Slip text to copy" readOnly value={summary} onFocus={event => event.target.select()} />}
    {selections.every(({ game }) => game.source === 'nflverse') && <p className="slip-note">{sportsbook ? 'Review the latest odds and payout in DraftKings.' : 'These picks aren’t available for automatic transfer. Copy them to rebuild this slip.'}</p>}
  </>
}

export default function BetSlip({ selections, onRemove, onClear, drawerOpen, isCompact, onClose }: Props) {
  const [parlay, setParlay] = useState(false)
  const [parlayStake, setParlayStake] = useState('')
  const [singleStakes, setSingleStakes] = useState<Record<number, string>>({})
  const sameGame = new Set(selections.map(item => item.game.id)).size !== selections.length
  const dialog = isCompact && drawerOpen
  const parlayError = sameGame ? 'Choose one pick per game to preview a parlay.'
    : selections.length < 2 ? 'Add a pick from another game to preview a parlay.'
      : selections.length > 10 ? 'Remove picks until the slip has 10 legs or fewer.' : null
  const parlayKey = selections.map(({ outcome }) => outcome.id).join(',')
  return <aside className={`bet-slip ${drawerOpen ? 'drawer-open' : ''}`} id="bet-slip" role={dialog ? 'dialog' : undefined} aria-modal={dialog || undefined} aria-label={dialog ? 'Bet slip' : undefined}>
    <div className="slip-title">
      <div><Ticket size={19} /><h2>Bet slip</h2><span className="count-badge">{selections.length}</span></div>
      <div className="slip-actions">
        {selections.length > 0 && <button className="icon-button" onClick={() => { onClear(); setSingleStakes({}); setParlayStake('') }} aria-label="Clear bet slip"><Trash2 size={15} /></button>}
        <button className="icon-button slip-close" onClick={onClose} aria-label="Close bet slip"><X size={19} /></button>
      </div>
    </div>
    <div className="slip-tabs" role="group" aria-label="Bet type">
      <button aria-pressed={!parlay} className={!parlay ? 'active' : ''} onClick={() => setParlay(false)}>Singles</button>
      <button aria-pressed={parlay} className={parlay ? 'active' : ''} onClick={() => setParlay(true)}>Parlay</button>
    </div>
    <div className="slip-content">
      {selections.length === 0 ? <div className="empty-slip">
        <div className="ticket-illustration"><Ticket size={35} strokeWidth={1.2} /></div>
        <h3>Your slip is empty</h3><p>Select odds on the board to add a pick.</p>
      </div> : parlay ? <div className="slip-item">
        {selections.map(selection => <Pick key={selection.outcome.id} selection={selection} onRemove={onRemove} />)}
        {parlayError ? <p className="slip-note" role="status">{parlayError}</p> : <SlipQuote key={parlayKey} selections={selections} parlay stake={parlayStake} onStake={setParlayStake} />}
      </div> : selections.map(selection => <div key={selection.outcome.id} className="slip-item">
        <Pick selection={selection} onRemove={onRemove} />
        <SlipQuote selections={[selection]} parlay={false} stake={singleStakes[selection.outcome.id] ?? ''}
          onStake={value => setSingleStakes(current => ({ ...current, [selection.outcome.id]: value }))} />
      </div>)}
    </div>
  </aside>
}
