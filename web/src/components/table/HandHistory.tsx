import type { ReactNode } from 'react'
import { Board, HandCards } from '../Cards'
import type { TableAction, TableFrame, TableStreet } from '../../tableTypes'
import { STREETS, STREET_LABEL, actionVerb, actorLabel, bbChips, bbTxt, resultLabel } from './replay'

export interface HistoryBadge {
  label: string
  cls: string
  onClick?: () => void
}

export interface HandHistoryProps {
  frame: TableFrame
  /** « À toi de jouer » : nom du joueur attendu (décision en cours). */
  pending?: string | null
  /** Badges sur les actions du héros (replayer : verdicts), par `ord`. */
  badges?: Map<number, HistoryBadge>
  /** Action courante à encadrer (replayer), par `ord`. */
  currentOrd?: number | null
  title?: ReactNode
  /** Ouvre toutes les rues (par défaut : seule la rue courante). */
  openAll?: boolean
}

/** Historique de la main groupé par rue, une ligne par action, actions du héros surlignées, rue courante ouverte. */
export function HandHistory({ frame, pending, badges, currentOrd, title, openAll }: HandHistoryProps) {
  const bb = frame.level.bb
  const byStreet = new Map<TableStreet, { a: TableAction; pot: number }[]>()
  let pot = 0
  for (const a of frame.history) {
    pot += a.amount_bb
    const list = byStreet.get(a.street) ?? []
    list.push({ a, pot })
    byStreet.set(a.street, list)
  }
  const dealt = (s: TableStreet) => s === 'preflop' || frame.board.length >= { preflop: 0, flop: 3, turn: 4, river: 5 }[s]
  const streets = STREETS.filter((s) => byStreet.has(s) || s === frame.street || (frame.reveal && dealt(s)))
  const allIn = frame.seats.filter((x) => !x.folded).length > 0 && frame.seats.filter((x) => !x.folded && !(x.allin || x.stack_bb <= 0)).length <= 1
  const boardFor = (s: TableStreet) => (s === 'flop' ? frame.board.slice(0, 3) : s === 'turn' ? frame.board.slice(3, 4) : s === 'river' ? frame.board.slice(4, 5) : [])
  const shown = frame.reveal ? frame.seats.filter((s) => !s.folded) : []
  return (
    <div className="hh" aria-label="historique de la main">
      <h3>{title ?? 'Historique de la main'}</h3>
      {streets.map((s) => {
        const rows = byStreet.get(s) ?? []
        const isCur = s === frame.street && !frame.reveal
        const potEnd = rows.length ? rows[rows.length - 1]!.pot : null
        const b = boardFor(s)
        return (
          <details key={s} open={openAll || isCur || (frame.reveal && s === frame.street)} className={isCur ? 'current' : ''}>
            <summary>
              <span>{STREET_LABEL[s]}</span>
              <span className="hh-sum">
                {b.length > 0 && <Board cards={b} size="sm" placeholders={false} />}
                {potEnd !== null ? ` pot ${bbTxt(potEnd, 1)}` : ''}
              </span>
            </summary>
            {rows.length === 0 && !(pending && isCur) ? (
              <div className="hh-empty">{allIn || frame.reveal ? 'Pas d’action : les joueurs sont à tapis, les cartes tombent.' : 'Aucune action pour l’instant.'}</div>
            ) : (
              <ol>
                {rows.map(({ a, pot: p }, i) => {
                  const badge = a.ord !== null && a.ord !== undefined ? badges?.get(a.ord) : undefined
                  const cls = [a.is_hero ? 'hero' : '', a.allin ? 'allin' : '', currentOrd !== null && currentOrd !== undefined && a.ord === currentOrd ? 'current' : ''].filter(Boolean).join(' ')
                  return (
                    <li key={a.ord ?? `${s}-${i}`} className={cls}>
                      <span className="who">{actorLabel(a)}</span>
                      <span className="what">
                        {actionVerb(a)}
                        {badge && (
                          <button type="button" className={`verdict ${badge.cls}`} onClick={badge.onClick} title="voir cette décision">
                            {badge.label}
                          </button>
                        )}
                      </span>
                      <span className="pot" title="pot après l'action">
                        {bbChips(p, bb, 1)}
                      </span>
                    </li>
                  )
                })}
                {pending && isCur && (
                  <li className="hero pending">
                    <span className="who">{pending}</span>
                    <span className="what">à toi de jouer…</span>
                    <span className="pot" />
                  </li>
                )}
              </ol>
            )}
          </details>
        )
      })}
      {frame.reveal && (
        <div className="hh-end">
          <strong>{shown.some((s) => s.cards && !s.is_hero) ? 'Abattage' : 'Fin de la main'}</strong>
          <ol>
            {frame.seats
              .filter((s) => !s.folded)
              .map((s) => (
                <li key={s.name} className={s.is_hero ? 'hero' : ''}>
                  <span className="who">{s.name}</span>
                  <span className="what">{s.cards ? <HandCards cards={s.cards} size="sm" /> : <span className="rv-muted">ne montre pas</span>}</span>
                  <span className="pot">{frame.results && s.name in frame.results ? resultLabel(frame.results[s.name]!, bb) : ''}</span>
                </li>
              ))}
          </ol>
        </div>
      )}
    </div>
  )
}

