import { fmtNum, fmtPct, fmtSigned, NBSP } from '../../format'

export interface EvBarRow {
  option: string
  ev_bb: number | null
  amount_bb?: number | null
  equity?: number | null
  fold_equity_observed?: number | null
  n_pop?: number | null
  convention?: string | null
  excluded?: string | null
}

/**
 * EV de chaque option en barres horizontales (un seul axe, zéro = jeter) : meilleure en vert, ta réponse marquée,
 * les autres en gris. Une option sans EV retenue (zone préflop) s'affiche « — ».
 */
export function EvBars({ rows, mine, best, labelOf, compact }: { rows: EvBarRow[]; mine: string | null; best: string; labelOf: (id: string) => string; compact?: boolean }) {
  const withEv = rows.filter((r) => r.ev_bb !== null) as (EvBarRow & { ev_bb: number })[]
  if (rows.length === 0) return null
  const max = Math.max(0, ...withEv.map((r) => r.ev_bb))
  const min = Math.min(0, ...withEv.map((r) => r.ev_bb))
  const range = max - min || 1
  const zero = ((0 - min) / range) * 100
  const sorted = [...rows].sort((a, b) => (b.ev_bb ?? -1e9) - (a.ev_bb ?? -1e9))
  const bestEv = withEv.find((r) => r.option === best)?.ev_bb ?? null
  const showDetail = !compact && withEv.some((r) => typeof r.equity === 'number' || typeof r.fold_equity_observed === 'number')
  return (
    <div className={`evb${compact ? ' compact' : ''}`} role="table" aria-label="EV de chaque option">
      {sorted.map((r) => {
        const isBest = r.option === best
        const isMine = r.option === mine
        const ev = r.ev_bb
        const left = ev === null ? zero : ((Math.min(ev, 0) - min) / range) * 100
        const width = ev === null ? 0 : (Math.abs(ev) / range) * 100
        const gap = ev !== null && bestEv !== null && !isBest ? ev - bestEv : null
        return (
          <div key={r.option} className={`evb-row${isBest ? ' best' : ''}${isMine ? ' mine' : ''}${r.excluded ? ' excluded' : ''}`} role="row">
            <div className="evb-label" role="cell">
              <span className="evb-name">{labelOf(r.option)}</span>
              {isBest && <span className="evb-tag best">meilleure</span>}
              {isMine && <span className="evb-tag mine">toi</span>}
              {r.excluded ? (
                <span className="evb-tag excluded" title={r.excluded}>
                  non retenue
                </span>
              ) : null}
            </div>
            <div className="evb-track" role="cell" aria-label={ev === null ? 'EV non retenue' : `${fmtSigned(ev, 2)} BB`}>
              <span className="evb-zero" style={{ left: `${zero}%` }} />
              {ev !== null && <span className={`evb-fill${ev < 0 ? ' neg' : ''}`} style={{ left: `${left}%`, width: `${Math.max(width, 0.6)}%` }} />}
            </div>
            <div className="evb-val" role="cell">
              {ev === null ? (
                <span className="evb-na" title={r.convention ?? 'EV non retenue (la zone solveur tranche)'}>
                  —
                </span>
              ) : (
                <>
                  <b className={ev > 0 ? 'gain' : ev < 0 ? 'loss' : ''}>{fmtSigned(ev, 2)}</b>
                  <small>{NBSP}BB</small>
                  {gap !== null && gap < -0.005 ? <span className="evb-gap">{fmtSigned(gap, 2)}</span> : null}
                </>
              )}
            </div>
            {showDetail && (
              <div className="evb-detail" role="cell">
                {typeof r.equity === 'number' ? <span title="équité quand la mise est payée">éq. {fmtPct(r.equity)}</span> : null}
                {typeof r.fold_equity_observed === 'number' ? <span title="folds observés face à cette action">folds {fmtPct(r.fold_equity_observed)}</span> : null}
                {typeof r.n_pop === 'number' ? <span className={r.n_pop < 30 ? 'n-weak' : ''}>n{NBSP}={NBSP}{fmtNum(r.n_pop)}</span> : null}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
