import type { ReactNode } from 'react'
import { fmtNum, fmtSigned, NBSP } from '../../format'

export interface DivergingDatum {
  label: string
  value: number
  n?: number
  /** Petite ligne sous le libellé. */
  sub?: string
}

interface Props {
  data: DivergingDatum[]
  /** Unité écrite dans l'info-bulle et la légende (jetons/partie, €…). */
  unit?: string
  fmt?: (v: number) => string
  /** Trier par valeur décroissante (défaut : ordre donné). */
  sorted?: boolean
  caption?: ReactNode
  /** Une seule couleur (série) au lieu de vert / rouge. */
  neutral?: boolean
  wideLabel?: boolean
  ariaLabel: string
}

/**
 * Barres horizontales divergentes en HTML : le zéro au centre, vert à droite, rouge à gauche, valeur au bout,
 * effectif en petit sous la valeur. Les libellés passent à la ligne au lieu de déborder.
 */
export function DivergingBars({ data, unit = 'jetons/partie', fmt, sorted = false, caption, neutral = false, wideLabel = false, ariaLabel }: Props) {
  if (data.length === 0) return <div className="chart-empty">Aucune donnée.</div>
  const rows = sorted ? [...data].sort((a, b) => b.value - a.value) : data
  const max = Math.max(1e-9, ...rows.map((d) => Math.abs(d.value)))
  const f = fmt ?? ((v: number) => fmtSigned(v, Math.abs(v) < 10 ? 1 : 0))
  return (
    <div className="dbars" role="img" aria-label={ariaLabel}>
      {rows.map((d) => {
        const w = Math.max(1, (Math.abs(d.value) / max) * 50)
        const pos = d.value >= 0
        return (
          <div key={d.label} className={`dbar${wideLabel ? ' wide-label' : ''}`} title={`${d.label} : ${f(d.value)}${NBSP}${unit}${d.n !== undefined ? ` (n${NBSP}= ${fmtNum(d.n)})` : ''}`}>
            <div className="dbar-label">
              {d.label}
              {d.sub && <small>{d.sub}</small>}
            </div>
            <div className="dbar-track">
              <div className="dbar-zero" />
              <div className={`dbar-fill ${pos ? 'pos' : 'neg'}${neutral ? ' neutral' : ''}`} style={{ width: `${w}%` }} />
            </div>
            <div className="dbar-value">
              <span className={neutral ? '' : pos ? 'gain' : 'loss'}>{f(d.value)}</span>
              {d.n !== undefined && <small>n{NBSP}= {fmtNum(d.n)}</small>}
            </div>
          </div>
        )
      })}
      {caption !== undefined && <div className="dbars-caption">{caption}</div>}
    </div>
  )
}
