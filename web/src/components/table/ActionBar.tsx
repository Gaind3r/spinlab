import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { fmtNum, NBSP } from '../../format'
import type { TableOption } from '../../tableTypes'
import { bbChips, groupOptions, isShove, optionAmount, optionLabelFr, optionVerb } from './replay'

export interface RngView {
  draw: number
  threshold: number
  actionLabel: string
  altLabel: string | null
}

export interface ActionBarProps {
  options: TableOption[]
  /** Accepte les clics et le clavier. */
  active: boolean
  onChoose: (id: string) => void
  /** Option déjà choisie (barre figée après réponse). */
  chosen?: string | null
  toCallBb: number
  bb: number | null
  rng?: RngView | null
  /** Texte quand la barre est inactive (« l'animation se joue… »). */
  waitText?: string
  extra?: ReactNode
}

function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null
  return !!t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA' || t.isContentEditable)
}

/**
 * Barre d'action façon Winamax : [Se coucher] [Parole / Suivre X] [Miser / Relancer / Tapis]. Plusieurs tailles →
 * le bouton agressif ouvre une rangée (1/2/3, flèches, Entrée). Touches F / C / R / A ; les options absentes sont grisées.
 * Les drills « population » (pourcentages) affichent leurs choix en gros boutons 1/2/3.
 */
export function ActionBar({ options, active, onChoose, chosen, toCallBb, bb, rng, waitText, extra }: ActionBarProps) {
  const g = useMemo(() => groupOptions(options), [options])
  const [open, setOpen] = useState(false)
  const [focus, setFocus] = useState(0)
  const sizes = g.aggressive
  const shove = sizes.find((o) => isShove(o.id)) ?? null
  const single = sizes.length === 1 ? sizes[0]! : null
  const locked = !active || !!chosen

  useEffect(() => {
    setOpen(false)
    setFocus(0)
  }, [options])

  const choose = useCallback(
    (o: TableOption | null | undefined) => {
      if (!o || locked) return
      setOpen(false)
      onChoose(o.id)
    },
    [locked, onChoose],
  )

  const pressR = useCallback(() => {
    if (locked || sizes.length === 0) return
    if (single) choose(single)
    else {
      setOpen((v) => !v)
      setFocus(Math.max(0, sizes.findIndex((o) => !isShove(o.id))))
    }
  }, [locked, sizes, single, choose])

  useEffect(() => {
    if (locked) return
    function onKey(e: KeyboardEvent) {
      if (isTyping(e) || e.altKey || e.ctrlKey || e.metaKey) return
      const k = e.key
      const upper = k.length === 1 ? k.toUpperCase() : k
      if (g.other.length > 0 && /^[1-9]$/.test(k)) {
        const o = g.other[Number(k) - 1]
        if (o) {
          e.preventDefault()
          choose(o)
        }
        return
      }
      if (upper === 'F' && g.fold) {
        e.preventDefault()
        choose(g.fold)
      } else if (upper === 'C' && g.passive) {
        e.preventDefault()
        choose(g.passive)
      } else if (upper === 'A' && shove) {
        e.preventDefault()
        choose(shove)
      } else if (upper === 'R') {
        e.preventDefault()
        pressR()
      } else if (open) {
        if (/^[1-9]$/.test(k)) {
          const o = sizes[Number(k) - 1]
          if (o) {
            e.preventDefault()
            choose(o)
          }
        } else if (k === 'ArrowLeft' || k === 'ArrowUp') {
          e.preventDefault()
          setFocus((f) => (f - 1 + sizes.length) % sizes.length)
        } else if (k === 'ArrowRight' || k === 'ArrowDown') {
          e.preventDefault()
          setFocus((f) => (f + 1) % sizes.length)
        } else if (k === 'Enter') {
          e.preventDefault()
          choose(sizes[focus])
        } else if (k === 'Escape') {
          e.preventDefault()
          setOpen(false)
        }
      }
    }
    // phase de capture : la barre traite F/C/R/A, chiffres, flèches, Entrée, Échap avant les raccourcis de la page,
    // qui ignorent les événements déjà traités (`defaultPrevented`).
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [locked, g, shove, sizes, open, focus, choose, pressR])

  const aggLabel = (): { verb: string; amount: string; key: string } => {
    if (single) return { verb: optionVerb(single), amount: optionAmount(single), key: isShove(single.id) ? 'A' : 'R' }
    if (sizes.length === 0) return { verb: 'Relancer', amount: '', key: 'R' }
    const nonShove = sizes.filter((o) => !isShove(o.id))
    const verb = nonShove.length ? optionVerb(nonShove[0]!) : 'Tapis'
    return { verb, amount: `${fmtNum(sizes.length)} tailles`, key: 'R' }
  }
  const agg = aggLabel()
  const chosenIn = (ids: (string | undefined)[]) => !!chosen && ids.includes(chosen)

  if (g.other.length > 0 && !g.fold && !g.passive && sizes.length === 0) {
    return (
      <div className="ab" aria-label="choix">
        <div className="pop-choices">
          {g.other.map((o, i) => (
            <button key={o.id} type="button" className={`ab-btn other${chosen === o.id ? ' chosen' : ''}`} disabled={locked} onClick={() => choose(o)}>
              <span className="ab-key">{i + 1}</span>
              {o.label || o.id}
            </button>
          ))}
        </div>
        {!active && waitText && <div className="ab-wait">{waitText}</div>}
      </div>
    )
  }

  return (
    <div className="ab" aria-label="barre d'action">
      <div className="ab-info">
        {toCallBb > 0 ? (
          <span>
            À payer : <strong>{bbChips(toCallBb, bb)}</strong>
          </span>
        ) : (
          <span>Rien à payer</span>
        )}
        {rng && (
          <span className="ab-rng" title="nœud mixte : le tirage décide entre les deux actions">
            <span className="ab-rng-draw">{fmtNum(rng.draw)}</span>
            <span>
              tirage sur 100 · &lt;{NBSP}{fmtNum(rng.threshold)} → {rng.actionLabel}
              {rng.altLabel ? `, sinon ${rng.altLabel}` : ''}
            </span>
          </span>
        )}
        {extra}
        <span className="spacer" />
        <span className="rv-muted">
          <span className="kbd">F</span> <span className="kbd">C</span> <span className="kbd">R</span> <span className="kbd">A</span>
          {sizes.length > 1 ? (
            <>
              {' '}
              · tailles <span className="kbd">1</span>…<span className="kbd">{sizes.length}</span>
            </>
          ) : null}
        </span>
      </div>

      {open && sizes.length > 1 && (
        <div className="ab-sizes" role="group" aria-label="tailles">
          {sizes.map((o, i) => (
            <button
              key={o.id}
              type="button"
              className={`ab-size${isShove(o.id) ? ' shove' : ''}${i === focus ? ' focus' : ''}`}
              disabled={locked}
              onMouseEnter={() => setFocus(i)}
              onClick={() => choose(o)}
              title={optionLabelFr(o)}
            >
              <span>
                <span className="ab-key">{isShove(o.id) && shove === o ? 'A' : i + 1}</span>
                {optionVerb(o)}
              </span>
              <span className="ab-amount">{optionAmount(o) || '—'}</span>
            </button>
          ))}
        </div>
      )}

      <div className="ab-row">
        <button type="button" className={`ab-btn fold${chosenIn([g.fold?.id]) ? ' chosen' : ''}`} disabled={locked || !g.fold} onClick={() => choose(g.fold)} title={g.fold ? 'Se coucher (F)' : 'pas une option dans ce spot'}>
          <span className="ab-key">F</span>
          Se coucher
        </button>
        <button type="button" className={`ab-btn passive${chosenIn([g.passive?.id]) ? ' chosen' : ''}`} disabled={locked || !g.passive} onClick={() => choose(g.passive)} title={g.passive ? `${optionLabelFr(g.passive)} (C)` : 'pas une option dans ce spot'}>
          <span className="ab-key">C</span>
          {g.passive ? optionVerb(g.passive) : toCallBb > 0 ? 'Suivre' : 'Parole'}
          {g.passive && optionAmount(g.passive) ? <span className="ab-amount">{optionAmount(g.passive)}</span> : null}
        </button>
        <button
          type="button"
          className={`ab-btn aggressive${sizes.length > 1 ? (open ? ' open' : ' closed') : ''}${chosenIn(sizes.map((o) => o.id)) ? ' chosen' : ''}`}
          disabled={locked || sizes.length === 0}
          onClick={pressR}
          title={sizes.length === 0 ? 'pas une option dans ce spot' : single ? `${optionLabelFr(single)} (${agg.key})` : 'choisir une taille (R)'}
        >
          <span className="ab-key">{agg.key}</span>
          {agg.verb}
          {agg.amount ? <span className="ab-amount">{agg.amount}</span> : null}
        </button>
      </div>
      {!active && waitText && <div className="ab-wait">{waitText}</div>}
    </div>
  )
}
