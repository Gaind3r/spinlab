import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { fmtNum, NBSP } from '../../format'
import type { FreeAction, TableFrame, TableState } from '../../tableTypes'
import { legalActions, roundStep, type Legal } from './actions'
import { bbChips, bbTxt } from './replay'

export interface RngView {
  draw: number
  threshold: number
  actionLabel: string
  altLabel: string | null
}

export interface ActionBarProps {
  state: TableState | TableFrame
  /** Accepte les clics et le clavier. */
  active: boolean
  onAct: (a: FreeAction) => void
  /** Action déjà choisie (barre figée après réponse). */
  chosen?: FreeAction | null
  bb: number | null
  rng?: RngView | null
  /** Texte quand la barre est inactive (« la main se rejoue… »). */
  waitText?: string
  extra?: ReactNode
}

function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null
  return !!t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA' || t.isContentEditable)
}

/**
 * Barre d'action façon Winamax : crans de taille + curseur + montant, puis [Se coucher] [Parole / Suivre X]
 * [Miser X / Relancer à X / Tapis]. Toutes les actions légales sont toujours proposées ; la correspondance avec le
 * menu évalué se fait après coup (serveur ou `matchAction`). Touches F / C / R / A, 1–5 crans, ← → curseur, Entrée.
 */
export function ActionBar({ state, active, onAct, chosen, bb, rng, waitText, extra }: ActionBarProps) {
  const legal: Legal = useMemo(() => legalActions(state), [state])
  const sz = legal.sizing
  const [amount, setAmount] = useState<number>(sz ? sz.min : 0)
  const [text, setText] = useState<string>('')
  const locked = !active || !!chosen
  const numRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    setAmount(sz ? sz.min : 0)
    setText('')
  }, [sz])

  const clamp = useCallback((x: number) => (sz ? Math.min(sz.max, Math.max(sz.min, x)) : 0), [sz])
  const setAmt = useCallback(
    (x: number) => {
      const v = clamp(x)
      setAmount(v)
      setText('')
    },
    [clamp],
  )
  const isAllIn = !!sz && amount >= sz.max - 1e-9
  /** Plus qu'une relance possible : tout le tapis → pas de curseur, juste le bouton Tapis. */
  const onlyAllIn = !!sz && sz.min >= sz.max - 1e-9
  const aggressive: FreeAction | null = sz ? (isAllIn ? { kind: 'allin', amount_bb: sz.max } : { kind: sz.kind, amount_bb: amount }) : null

  const act = useCallback(
    (a: FreeAction | null) => {
      if (!a || locked) return
      onAct(a)
    },
    [locked, onAct],
  )

  useEffect(() => {
    if (locked) return
    function onKey(e: KeyboardEvent) {
      if (e.altKey || e.ctrlKey || e.metaKey) return
      const typing = isTyping(e)
      const k = e.key
      const upper = k.length === 1 ? k.toUpperCase() : k
      if (typing && k !== 'Enter' && k !== 'Escape') return
      if (upper === 'F') {
        e.preventDefault()
        act({ kind: 'fold' })
      } else if (upper === 'C') {
        e.preventDefault()
        act(legal.canCheck ? { kind: 'check' } : legal.canCall ? { kind: 'call', amount_bb: legal.callAmount } : null)
      } else if (upper === 'A') {
        e.preventDefault()
        if (sz) act({ kind: 'allin', amount_bb: sz.max })
        else if (legal.callIsAllIn) act({ kind: 'call', amount_bb: legal.callAmount })
      } else if (upper === 'R' || k === 'Enter') {
        if (!sz) return
        e.preventDefault()
        if (typing) (e.target as HTMLInputElement).blur()
        act(aggressive)
      } else if (sz && /^[1-5]$/.test(k)) {
        const p = sz.presets.find((x) => x.key === k)
        if (p) {
          e.preventDefault()
          setAmt(p.amount)
        }
      } else if (sz && (k === 'ArrowRight' || k === 'ArrowUp')) {
        e.preventDefault()
        setAmt(roundStep(amount + sz.step, sz.step))
      } else if (sz && (k === 'ArrowLeft' || k === 'ArrowDown')) {
        e.preventDefault()
        setAmt(roundStep(amount - sz.step, sz.step))
      } else if (k === 'Escape' && typing) {
        ;(e.target as HTMLInputElement).blur()
      }
    }
    // phase de capture : la barre traite ses touches avant les raccourcis de la page (`defaultPrevented`).
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [locked, legal, sz, aggressive, amount, act, setAmt])

  const chosenKind = chosen?.kind ?? null
  const chips = (x: number) => (bb ? ` (${fmtNum(Math.round(x * bb))})` : '')
  const aggLabel = sz
    ? isAllIn
      ? `Tapis ${bbTxt(sz.max)}`
      : sz.kind === 'bet'
        ? `Miser ${bbTxt(amount)}`
        : `Relancer à ${bbTxt(amount)}`
    : 'Relancer'
  const passiveLabel = legal.canCheck ? 'Parole' : legal.callIsAllIn ? `Tapis ${bbTxt(legal.callAmount)}` : `Suivre ${bbTxt(legal.callAmount)}`
  const passiveAction: FreeAction | null = legal.canCheck ? { kind: 'check' } : legal.canCall ? { kind: 'call', amount_bb: legal.callAmount } : null

  function commitText() {
    if (!sz) return
    const v = Number(text.replace(',', '.'))
    if (Number.isFinite(v) && v > 0) setAmt(roundStep(v, 0.01))
    else setText('')
  }

  return (
    <div className={`wx${locked ? ' locked' : ''}`} aria-label="barre d'action">
      <div className="wx-top">
        {legal.canCall ? (
          <span>
            À payer <strong>{bbChips(legal.callAmount, bb)}</strong>
          </span>
        ) : (
          <span className="wx-muted">Rien à payer</span>
        )}
        {rng && (
          <span className="wx-rng" title="nœud mixte : le tirage décide entre les deux actions">
            <span className="wx-rng-draw">{fmtNum(rng.draw)}</span>
            <span>
              tirage sur 100 · &lt;{NBSP}{fmtNum(rng.threshold)} → {rng.actionLabel}
              {rng.altLabel ? `, sinon ${rng.altLabel}` : ''}
            </span>
          </span>
        )}
        {extra}
        <span className="spacer" />
        {!locked && (
          <span className="wx-keys" aria-hidden="true">
            <span className="kbd">F</span> <span className="kbd">C</span> <span className="kbd">R</span> <span className="kbd">A</span>
            {sz && !onlyAllIn ? (
              <>
                {' '}
                · crans <span className="kbd">1</span>…<span className="kbd">{sz.presets.length}</span> · <span className="kbd">←</span>
                <span className="kbd">→</span>
              </>
            ) : null}
          </span>
        )}
      </div>

      {sz && !locked && !onlyAllIn && (
        <div className="wx-size" role="group" aria-label="taille de la mise">
          <div className="wx-presets">
            {sz.presets.map((p) => (
              <button key={p.label} type="button" className={`wx-preset${Math.abs(p.amount - amount) < 1e-9 ? ' on' : ''}${p.label === 'Tapis' ? ' allin' : ''}`} onClick={() => setAmt(p.amount)} title={`${p.label} : ${bbTxt(p.amount)}${chips(p.amount)}`}>
                <span className="wx-preset-key">{p.key}</span>
                {p.label}
              </button>
            ))}
          </div>
          <div className="wx-slider">
            <button type="button" className="wx-step" onClick={() => setAmt(roundStep(amount - sz.step, sz.step))} aria-label="moins" disabled={amount <= sz.min + 1e-9}>
              −
            </button>
            <input type="range" min={sz.min} max={sz.max} step={sz.step} value={amount} onChange={(e) => setAmt(Number(e.target.value))} aria-label="montant" />
            <button type="button" className="wx-step" onClick={() => setAmt(roundStep(amount + sz.step, sz.step))} aria-label="plus" disabled={amount >= sz.max - 1e-9}>
              +
            </button>
            <label className="wx-amount">
              <input
                ref={numRef}
                type="text"
                inputMode="decimal"
                value={text !== '' ? text : amount.toLocaleString('fr-FR', { maximumFractionDigits: 2 })}
                onChange={(e) => setText(e.target.value)}
                onFocus={() => setText(amount.toLocaleString('fr-FR', { maximumFractionDigits: 2 }))}
                onBlur={commitText}
                aria-label="montant en grosses blindes"
              />
              <span>BB{bb ? <small>{chips(amount)}</small> : null}</span>
            </label>
          </div>
        </div>
      )}

      <div className="wx-btns">
        <button type="button" className={`wx-btn fold${chosenKind === 'fold' ? ' chosen' : ''}`} disabled={locked} onClick={() => act({ kind: 'fold' })}>
          <span className="wx-key">F</span>
          Se coucher
        </button>
        <button type="button" className={`wx-btn passive${chosenKind === 'check' || chosenKind === 'call' ? ' chosen' : ''}`} disabled={locked || !passiveAction} onClick={() => act(passiveAction)}>
          <span className="wx-key">C</span>
          {chosen && (chosen.kind === 'check' || chosen.kind === 'call') ? passiveLabel : passiveLabel}
          {legal.canCall && bb ? <small className="wx-chips">{chips(legal.callAmount).trim()}</small> : null}
        </button>
        <button
          type="button"
          className={`wx-btn aggressive${isAllIn ? ' allin' : ''}${chosenKind === 'bet' || chosenKind === 'raise' || chosenKind === 'allin' ? ' chosen' : ''}`}
          disabled={locked || !sz}
          onClick={() => act(aggressive)}
          title={sz ? `${aggLabel} (R / Entrée) · tapis direct : A` : "plus de relance possible : tout ton tapis part en suivant"}
        >
          <span className="wx-key">{isAllIn ? 'A' : 'R'}</span>
          {chosen && (chosen.kind === 'bet' || chosen.kind === 'raise' || chosen.kind === 'allin')
            ? chosen.kind === 'allin'
              ? `Tapis ${bbTxt(chosen.amount_bb ?? sz?.max ?? 0)}`
              : `${chosen.kind === 'bet' ? 'Miser' : 'Relancer à'} ${bbTxt(chosen.amount_bb ?? 0)}`
            : aggLabel}
          {sz && bb ? <small className="wx-chips">{chips(isAllIn ? sz.max : amount).trim()}</small> : null}
        </button>
      </div>
      {!active && waitText && <div className="wx-wait">{waitText}</div>}
    </div>
  )
}
