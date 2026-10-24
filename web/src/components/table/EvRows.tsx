import { fmtNum, fmtPct, fmtSigned } from '../../format'

export interface EvRowView {
  option: string
  ev_bb: number | null
  equity?: number | null
  fold_equity_observed?: number | null
  fold_equity_needed?: number | null
  n_pop?: number | null
  detail?: { excluded?: unknown; [k: string]: unknown }
}

/** Table d'EV compacte : option, EV, écart à la meilleure, équité, folds obtenus / nécessaires, n (si présents). */
export function EvRows({ rows, mine, labelOf }: { rows: EvRowView[]; mine?: string | null; labelOf: (id: string) => string }) {
  const evs = rows.filter((r) => r.ev_bb !== null) as (EvRowView & { ev_bb: number })[]
  if (evs.length === 0) return null
  const isExcluded = (r: EvRowView) => typeof r.detail?.excluded === 'string' && r.detail.excluded.length > 0
  const eligible = evs.filter((r) => !isExcluded(r))
  const best = (eligible.length ? eligible : evs).reduce((a, b) => (b.ev_bb > a.ev_bb ? b : a))
  const hasEq = evs.some((r) => typeof r.equity === 'number')
  const hasFe = evs.some((r) => typeof r.fold_equity_observed === 'number' || typeof r.fold_equity_needed === 'number')
  const hasN = evs.some((r) => typeof r.n_pop === 'number')
  const sorted = [...evs].sort((a, b) => b.ev_bb - a.ev_bb)
  return (
    <div className="ev-wrap">
      <table className="ev-rows">
        <thead>
          <tr>
            <th>Option</th>
            <th>EV (BB)</th>
            <th>Écart</th>
            {hasEq && <th>Équité</th>}
            {hasFe && <th title="folds obtenus (observés) / folds nécessaires pour que la mise soit rentable">Folds obt./néc.</th>}
            {hasN && <th>n</th>}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr key={r.option} className={`${r === best ? 'best' : ''}${r.option === mine ? ' mine' : ''}`}>
              <td>
                {labelOf(r.option)}
                {r === best && <span className="rv-badge good">meilleure</span>}
                {r.option === mine && <span className="rv-badge accent">ta réponse</span>}
                {isExcluded(r) && (
                  <span className="rv-badge" title={String(r.detail?.excluded)}>
                    non retenue
                  </span>
                )}
              </td>
              <td className={r.ev_bb > 0 ? 'gain' : r.ev_bb < 0 ? 'loss' : ''}>{fmtSigned(r.ev_bb, 2)}</td>
              <td>{r === best ? '—' : fmtSigned(r.ev_bb - best.ev_bb, 2)}</td>
              {hasEq && <td>{typeof r.equity === 'number' ? fmtPct(r.equity) : '—'}</td>}
              {hasFe && (
                <td>
                  {typeof r.fold_equity_observed === 'number' || typeof r.fold_equity_needed === 'number'
                    ? `${typeof r.fold_equity_observed === 'number' ? fmtPct(r.fold_equity_observed) : '—'} / ${typeof r.fold_equity_needed === 'number' ? fmtPct(r.fold_equity_needed) : '—'}`
                    : '—'}
                </td>
              )}
              {hasN && <td className={typeof r.n_pop === 'number' && r.n_pop < 30 ? 'n-weak' : ''}>{typeof r.n_pop === 'number' ? fmtNum(r.n_pop) : '—'}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
