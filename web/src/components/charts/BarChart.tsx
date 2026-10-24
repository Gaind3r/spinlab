import { useMemo, useState } from 'react'
import { fmtCompact } from '../../format'
import { ChartTip } from './Tooltip'
import { barPath, extent, NEG, niceTicks, POS, SERIES, tipStyle, useWidth } from './chartUtils'

export interface BarDatum {
  label: string
  value: number
  /** Ligne secondaire de l'info-bulle (effectif, part…). */
  sub?: string
}

interface Props {
  data: BarDatum[]
  height?: number
  yFormat?: (v: number) => string
  /** Vert au-dessus de zéro, rouge en dessous (gains / pertes). Sinon une seule couleur de série. */
  polarity?: boolean
  color?: string
  title?: string
  sub?: string
  ariaLabel: string
  unit?: string
  /** Repère horizontal (point mort, cible). */
  hline?: { y: number; label: string }
  /** Étiquettes directes : aucune, les extrêmes, ou toutes (petites séries seulement). */
  values?: 'none' | 'extremes' | 'all'
}

const M = { top: 16, right: 8, bottom: 24, left: 40 }

/**
 * Colonnes (SVG maison) : ≤ 24 px, bout arrondi 4 px côté données, 2 px d'espace, une seule échelle,
 * info-bulle par barre (la barre entière est la cible), étiquettes sélectives.
 */
export function BarChart({ data, height = 180, yFormat = fmtCompact, polarity = false, color = SERIES[0], title, sub, ariaLabel, unit, hline, values = 'extremes' }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const n = data.length
  const plotW = Math.max(40, width - M.left - M.right)
  const plotH = height - M.top - M.bottom

  const { yLo, yHi, ticks } = useMemo(() => {
    const [lo0, hi0] = extent([data.map((d) => d.value)], [0, ...(hline ? [hline.y] : [])])
    const pad = (hi0 - lo0) * 0.08
    const t = niceTicks(lo0 - (lo0 < 0 ? pad : 0), hi0 + pad, 3)
    return { yLo: Math.min(lo0 - (lo0 < 0 ? pad : 0), t[0] ?? 0), yHi: Math.max(hi0 + pad, t[t.length - 1] ?? hi0), ticks: t }
  }, [data, hline])

  const band = n ? plotW / n : plotW
  const bw = Math.max(2, Math.min(24, band - 2))
  const x = (i: number) => M.left + i * band + (band - bw) / 2
  const y = (v: number) => M.top + plotH - ((v - yLo) / (yHi - yLo || 1)) * plotH
  const zero = y(0)
  const every = Math.max(1, Math.ceil((n * 44) / plotW))

  let iMax = -1
  let iMin = -1
  data.forEach((d, i) => {
    if (iMax < 0 || d.value > data[iMax]!.value) iMax = i
    if (iMin < 0 || d.value < data[iMin]!.value) iMin = i
  })
  const labelled = new Set<number>()
  if (values === 'all') data.forEach((_, i) => labelled.add(i))
  else if (values === 'extremes') {
    if (iMax >= 0) labelled.add(iMax)
    if (polarity && iMin >= 0 && data[iMin]!.value < 0) labelled.add(iMin)
  }

  if (n === 0) return <div className="chart-empty">Pas encore de données pour ce graphique.</div>

  return (
    <div className="chart" ref={ref}>
      {(title || sub) && (
        <div className="chart-head">
          {title && <span className="chart-title">{title}</span>}
          {sub && <span className="chart-sub">{sub}</span>}
        </div>
      )}
      <svg className="chart-svg" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel}>
        <title>{ariaLabel}</title>
        {ticks.map((t) => (
          <g key={t}>
            <line className={t === 0 ? 'chart-axis' : 'chart-grid'} x1={M.left} x2={M.left + plotW} y1={y(t)} y2={y(t)} />
            <text className="chart-tick" x={M.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
              {yFormat(t)}
            </text>
          </g>
        ))}
        {hline && (
          <g>
            <line className="chart-hline" x1={M.left} x2={M.left + plotW} y1={y(hline.y)} y2={y(hline.y)} style={{ stroke: 'var(--text-2)' }} />
            <text className="chart-hlabel" x={M.left + 4} y={y(hline.y) - 4}>
              {hline.label}
            </text>
          </g>
        )}
        {data.map((d, i) => {
          const up = d.value >= 0
          const top = up ? y(d.value) : zero
          const h = Math.max(1, Math.abs(y(d.value) - zero))
          const fill = polarity ? (up ? POS : NEG) : color
          return (
            <g key={`${d.label}-${i}`} className={`chart-bar${hover === i ? ' active' : ''}`} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)} onPointerDown={() => setHover(i)}>
              <rect className="chart-hit" x={M.left + i * band} y={M.top} width={band} height={plotH} />
              <path d={barPath(x(i), top, bw, h, 4, up)} style={{ fill }} />
              {labelled.has(i) && (
                <text className="chart-barlabel" x={x(i) + bw / 2} y={up ? top - 4 : top + h + 11} textAnchor="middle">
                  {yFormat(d.value)}
                </text>
              )}
            </g>
          )
        })}
        {data.map((d, i) =>
          i % every === 0 || i === n - 1 ? (
            <text key={`x${i}`} className="chart-tick" x={x(i) + bw / 2} y={height - 6} textAnchor="middle">
              {d.label}
            </text>
          ) : null,
        )}
      </svg>
      {hover !== null && data[hover] && (
        <ChartTip
          title={data[hover]!.label}
          rows={[{ name: data[hover]!.sub ?? '', value: `${yFormat(data[hover]!.value)}${unit ? ` ${unit}` : ''}`, color: polarity ? (data[hover]!.value >= 0 ? POS : NEG) : color }]}
          style={tipStyle(x(hover) + bw / 2, M.top + 10, width)}
        />
      )}
    </div>
  )
}
