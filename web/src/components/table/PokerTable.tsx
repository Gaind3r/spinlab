import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import '../../table.css'
import { Board } from '../Cards'
import { fmtNum } from '../../format'
import type { TableFrame, TableSeat } from '../../tableTypes'
import { Seat } from './Seat'
import { STREET_LABEL, actionShort, bbChips, bbTxt } from './replay'

interface Pt {
  x: number
  y: number
}
interface Place {
  seat: Pt
  bet: Pt
}

/** Coordonnées (% de la zone de table) : héros en bas au centre, adversaires en haut ; deux jeux, écran large / étroit. */
const DESKTOP = {
  center: { x: 50, y: 46 },
  hero: { seat: { x: 50, y: 86 }, bet: { x: 50, y: 69 } },
  hu: { seat: { x: 50, y: 13 }, bet: { x: 50, y: 28 } },
  three: [
    { seat: { x: 18, y: 25 }, bet: { x: 27, y: 40 } },
    { seat: { x: 82, y: 25 }, bet: { x: 73, y: 40 } },
  ],
}
const MOBILE = {
  center: { x: 50, y: 52 },
  hero: { seat: { x: 50, y: 85 }, bet: { x: 50, y: 68 } },
  hu: { seat: { x: 50, y: 14 }, bet: { x: 50, y: 29 } },
  three: [
    { seat: { x: 18, y: 22 }, bet: { x: 21, y: 38 } },
    { seat: { x: 82, y: 22 }, bet: { x: 79, y: 38 } },
  ],
}

function lerp(a: Pt, b: Pt, t: number): Pt {
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t }
}

/** Place de chaque siège (ordre des sièges, héros en bas) ; au-delà de 3 joueurs, répartition sur l'ellipse. */
export function seatLayout(n: number, heroIdx: number, mobile: boolean): Place[] {
  const L = mobile ? MOBILE : DESKTOP
  const out: Place[] = []
  for (let k = 0; k < n; k++) {
    const rel = (k - heroIdx + n) % n
    if (rel === 0) out.push(L.hero)
    else if (n === 2) out.push(L.hu)
    else if (n === 3) out.push(L.three[rel - 1]!)
    else {
      const angle = Math.PI / 2 + (2 * Math.PI * rel) / n
      const seat = { x: 50 + 40 * Math.cos(angle), y: 50 + 38 * Math.sin(angle) }
      out.push({ seat, bet: lerp(seat, L.center, 0.45) })
    }
  }
  return out
}

function useMobile(): boolean {
  const [m, setM] = useState(() => (typeof window !== 'undefined' ? window.matchMedia('(max-width: 720px)').matches : false))
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 720px)')
    const fn = () => setM(mq.matches)
    mq.addEventListener('change', fn)
    return () => mq.removeEventListener('change', fn)
  }, [])
  return m
}

/** Compteur qui monte en douceur (pot) : arithmétique d'affichage, 300 ms. */
function useCountUp(value: number, ms = 300): number {
  const [shown, setShown] = useState(value)
  const from = useRef(value)
  useEffect(() => {
    const start = performance.now()
    const a = from.current
    if (a === value) return
    let raf = 0
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / ms)
      const v = a + (value - a) * (1 - Math.pow(1 - t, 3))
      setShown(v)
      if (t < 1) raf = requestAnimationFrame(tick)
      else from.current = value
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [value, ms])
  return shown
}

function chipClass(bb: number): string {
  if (bb < 1) return ''
  if (bb < 3) return 'blue'
  if (bb < 10) return 'green'
  return 'black'
}

export interface PokerTableProps {
  frame: TableFrame
  /** Chrono circulaire (mode pression) : secondes restantes et durée totale. */
  timer?: { left: number; total: number } | null
  /** Bandeau en haut à droite de la table (passer l'animation, vitesse). */
  overlay?: ReactNode
  /** Pas de mot d'action éphémère (navigation manuelle rapide). */
  quiet?: boolean
}

/**
 * Table ovale vue de dessus : sièges, bouton, mises, tableau, pot, niveau, rue. Tout vient de `frame` ;
 * les animations (mise qui avance, pot qui monte, carte qui tombe) sont en CSS et se déclenchent au changement d'image.
 */
export function PokerTable({ frame, timer, overlay, quiet }: PokerTableProps) {
  const mobile = useMobile()
  const seats: TableSeat[] = [...frame.seats].sort((a, b) => a.seat - b.seat)
  const heroIdx = Math.max(0, seats.findIndex((s) => s.is_hero))
  const places = seatLayout(seats.length, heroIdx, mobile)
  const bb = frame.level.bb
  const potShown = useCountUp(frame.pot_bb)
  const say = frame.last && !quiet && !frame.reveal && sayKind(frame.last.type, frame.last.allin) !== 'post' ? { name: frame.last.name, text: actionShort(frame.last), key: `${frame.index}`, kind: sayKind(frame.last.type, frame.last.allin) } : null
  const boardAria = frame.board.length ? `tableau : ${frame.board.join(' ')}` : 'pas de tableau'
  const shownOpp = frame.seats.some((s) => s.cards && !s.is_hero && !s.folded)
  const endLabel = frame.reveal ? (shownOpp ? 'Abattage' : 'Fin de la main') : STREET_LABEL[frame.street]

  return (
    <div className="pt-wrap">
      <div className="pt" role="img" aria-label={`table, ${endLabel}, pot ${bbTxt(frame.pot_bb, 1)}, ${boardAria}`}>
        <div className="pt-felt" />

        {/* centre : pot, tableau, rue + niveau */}
        <div className="pt-center">
          <div className="pt-pot" title="pot total, mises de la rue comprises">
            <span className={`pt-chip ${chipClass(frame.pot_bb)}`} />
            Pot {bbChips(potShown, bb, potShown >= 100 ? 0 : 1)}
          </div>
          <div className="pt-board" aria-hidden="true">
            {frame.board.map((c, i) => (
              <span key={`${c}-${i}`} className="pt-card-in">
                <Board cards={[c]} size="md" placeholders={false} />
              </span>
            ))}
            {Array.from({ length: Math.max(0, 5 - frame.board.length) }, (_, i) => (
              <span key={`e${i}`} className="card card-md card-slot" />
            ))}
          </div>
          <div className="pt-meta">
            <span className="pt-street">{endLabel}</span>
            {bb ? (
              <span className="pt-level" title="niveau de blindes">
                {fmtNum(frame.level.sb)}/{fmtNum(bb)}
                {frame.level.ante ? ` · ante ${fmtNum(frame.level.ante)}` : ''}
              </span>
            ) : (
              <span className="pt-level" title="drill : montants en grosses blindes">
                en BB
              </span>
            )}
          </div>
        </div>

        {/* sièges (avec jeton du donneur) */}
        {seats.map((s, k) => (
          <Seat
            key={s.name}
            seat={s}
            bb={bb}
            x={places[k]!.seat.x}
            y={places[k]!.seat.y}
            dealerSide={places[k]!.seat.x > 50 ? 'left' : 'right'}
            say={say && say.name === s.name ? { text: say.text, key: say.key, kind: say.kind } : null}
            result={frame.results?.[s.name]}
            reveal={frame.reveal}
          />
        ))}

        {/* mises engagées sur la rue */}
        {seats.map((s, k) =>
          s.committed_bb > 0 ? (
            <span key={`b-${s.name}-${frame.street}-${s.committed_bb}`} className="pt-bet" style={betStyle(places[k]!)} title={`${s.name} a engagé ${bbChips(s.committed_bb, bb)} sur cette rue`}>
              <span className={`pt-chip ${chipClass(s.committed_bb)}`} />
              {bbTxt(s.committed_bb)}
            </span>
          ) : null,
        )}

        {timer && <Timer left={timer.left} total={timer.total} />}
        {overlay && <div className="pt-anim">{overlay}</div>}
      </div>
    </div>
  )
}

function sayKind(type: string, allin: boolean): 'fold' | 'passive' | 'aggressive' | 'allin' | 'post' {
  if (allin) return 'allin'
  if (type === 'fold') return 'fold'
  if (type === 'check' || type === 'call') return 'passive'
  if (type === 'bet' || type === 'raise') return 'aggressive'
  return 'post'
}

function betStyle(p: Place): CSSProperties {
  const dx = (p.seat.x - p.bet.x) * 2
  const dy = (p.seat.y - p.bet.y) * 2
  return { left: `${p.bet.x}%`, top: `${p.bet.y}%`, ['--from-x' as string]: `${dx}%`, ['--from-y' as string]: `${dy}px` }
}

/** Anneau de 8 s (mode pression). */
function Timer({ left, total }: { left: number; total: number }) {
  const r = 24
  const c = 2 * Math.PI * r
  const frac = total > 0 ? Math.max(0, Math.min(1, left / total)) : 0
  return (
    <div className={`pt-timer${left <= 3 ? ' urgent' : ''}`} role="timer" aria-label={`${Math.ceil(left)} secondes restantes`}>
      <svg viewBox="0 0 60 60" aria-hidden="true">
        <circle className="track" cx="30" cy="30" r={r} />
        <circle className="arc" cx="30" cy="30" r={r} strokeDasharray={c} strokeDashoffset={c * (1 - frac)} />
      </svg>
      <div className="pt-timer-text">{Math.ceil(left)}</div>
    </div>
  )
}
