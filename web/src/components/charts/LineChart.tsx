import { useMemo, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { fmtCompact } from '../../format'
import { ChartTip } from './Tooltip'
import { extent, niceTicks, pickIndices, SERIES, tipStyle, useWidth } from './chartUtils'

export interface LineSeries {
  name: string
  values: (number | null)[]
  color?: string
  /** Trait fin et pointillé (série secondaire). */
  thin?: boolean
}

export interface HLine {
  y: number
  label: string
  color?: string
}

interface Props {
  series: LineSeries[]
  /** Étiquette d'abscisse par indice (date courte, numéro de partie…), utilisée par l'axe et l'info-bulle. */
  labels: string[]
  /** Titre d'info-bulle par indice (sinon `labels[i]`). */
  tipTitles?: string[]
  /** Bande autour de la première série (±1,96 σ/√n). */
  band?: { lo: (number | null)[]; hi: (number | null)[] } | null
  hlines?: HLine[]
  /** Aire sous la première série (10 % d'opacité). */
  area?: boolean
  height?: number
  yFormat?: (v: number) => string
  /** Inclure 0 dans l'échelle (défaut : oui). */
  includeZero?: boolean
  title?: string
  sub?: string
  ariaLabel: string
  unit?: string
}

const M = { top: 10, right: 54, bottom: 24, left: 46 }

/**
 * Courbes (SVG maison) : une seule échelle, lignes 2 px, grille discrète, bande optionnelle, repères horizontaux,
 * étiquette directe à la fin de chaque série, réticule + info-bulle au survol (et au clavier ← →).
 */
export function LineChart({ series, labels, tipTitles, band, hlines = [], area = false, height = 220, yFormat = fmtCompact, includeZero = true, title, sub, ariaLabel, unit }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const [hover, setHover] = useState<number | null>(null)
  const n = labels.length
  const plotW = Math.max(40, width - M.left - M.right)
  const plotH = height - M.top - M.bottom

  const { yLo, yHi, ticks } = useMemo(() => {
    const [lo0, hi0] = extent(
      [...series.map((s) => s.values), ...(band ? [band.lo, band.hi] : [])],
      [...(includeZero ? [0] : []), ...hlines.map((h) => h.y)],
    )
    const pad = (hi0 - lo0) * 0.06
    const t = niceTicks(lo0 - pad, hi0 + pad, 4)
    const lo = Math.min(lo0 - pad, t[0] ?? lo0)
    const hi = Math.max(hi0 + pad, t[t.length - 1] ?? hi0)
    return { yLo: lo, yHi: hi, ticks: t }
  }, [series, band, hlines, includeZero])

  const x = (i: number) => M.left + (n <= 1 ? plotW / 2 : (i / (n - 1)) * plotW)
  const y = (v: number) => M.top + plotH - ((v - yLo) / (yHi - yLo || 1)) * plotH

  const paths = useMemo(
    () =>
      series.map((s) => {
        let d = ''
        let pen = false
        s.values.forEach((v, i) => {
          if (v === null || v === undefined || !Number.isFinite(v)) {
            pen = false
            return
          }
          d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`
          pen = true
        })
        return d
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [series, width, yLo, yHi, n],
  )

  const areaPath = useMemo(() => {
    if (!area || !series[0]) return ''
    const vals = series[0].values
    let first = -1
    let last = -1
    vals.forEach((v, i) => {
      if (v !== null && Number.isFinite(v)) {
        if (first < 0) first = i
        last = i
      }
    })
    if (first < 0) return ''
    const base = y(Math.max(yLo, Math.min(yHi, 0)))
    return `${paths[0]}L${x(last).toFixed(1)},${base.toFixed(1)}L${x(first).toFixed(1)},${base.toFixed(1)}Z`
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [area, paths, yLo, yHi, width])

  const bandPath = useMemo(() => {
    if (!band) return ''
    const segs: string[] = []
    let cur: number[] = []
    const flush = () => {
      if (cur.length >= 2) {
        const up = cur.map((i) => `${x(i).toFixed(1)},${y(band.hi[i]!).toFixed(1)}`).join('L')
        const down = [...cur]
          .reverse()
          .map((i) => `${x(i).toFixed(1)},${y(band.lo[i]!).toFixed(1)}`)
          .join('L')
        segs.push(`M${up}L${down}Z`)
      }
      cur = []
    }
    for (let i = 0; i < n; i++) {
      const lo = band.lo[i]
      const hi = band.hi[i]
      if (lo === null || lo === undefined || hi === null || hi === undefined) flush()
      else cur.push(i)
    }
    flush()
    return segs.join('')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [band, width, yLo, yHi, n])

  const xIdx = pickIndices(n, Math.max(2, Math.min(7, Math.floor(plotW / 70))))

  function onMove(e: PointerEvent<SVGRectElement>) {
    const rect = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - rect.left
    const i = n <= 1 ? 0 : Math.round((px / rect.width) * (n - 1))
    setHover(Math.max(0, Math.min(n - 1, i)))
  }
  function onKey(e: KeyboardEvent<SVGSVGElement>) {
    if (e.key === 'ArrowRight') setHover((h) => Math.min(n - 1, (h ?? -1) + 1))
    else if (e.key === 'ArrowLeft') setHover((h) => Math.max(0, (h ?? n) - 1))
    else if (e.key === 'Escape') setHover(null)
    else return
    e.preventDefault()
  }

  // étiquettes de fin de série, écartées si elles se chevauchent
  const ends = series
    .map((s, k) => {
      let last = -1
      for (let i = s.values.length - 1; i >= 0; i--) {
        const v = s.values[i]
        if (v !== null && v !== undefined && Number.isFinite(v)) {
          last = i
          break
        }
      }
      return last < 0 ? null : { k, i: last, v: s.values[last] as number, yy: y(s.values[last] as number) }
    })
    .filter((e): e is { k: number; i: number; v: number; yy: number } => e !== null)
    .sort((a, b) => a.yy - b.yy)
  for (let j = 1; j < ends.length; j++) {
    const prev = ends[j - 1]!
    const cur = ends[j]!
    if (cur.yy - prev.yy < 13) cur.yy = prev.yy + 13
  }

  // repères horizontaux : l'étiquette passe sous la ligne quand deux repères sont trop proches
  const hlinePlaced = [...hlines]
    .sort((a, b) => y(a.y) - y(b.y)) // du haut de l'écran vers le bas
    .map((h, k, arr) => {
      const prev = arr[k - 1]
      return { ...h, below: prev !== undefined && y(h.y) - y(prev.y) < 16 }
    })

  if (n === 0) return <div className="chart-empty">Pas encore de données pour ce graphique.</div>

  const hi = hover
  const tipRows = hi === null ? [] : series.map((s, k) => ({ name: s.name, value: s.values[hi] === null || s.values[hi] === undefined ? '—' : `${yFormat(s.values[hi] as number)}${unit ? ` ${unit}` : ''}`, color: s.color ?? SERIES[k % 3] }))

  return (
    <div className="chart" ref={ref}>
      {(title || sub) && (
        <div className="chart-head">
          {title && <span className="chart-title">{title}</span>}
          {sub && <span className="chart-sub">{sub}</span>}
        </div>
      )}
      <svg className="chart-svg" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel} tabIndex={0} onKeyDown={onKey} onBlur={() => setHover(null)}>
        <title>{ariaLabel}</title>
        {ticks.map((t) => (
          <g key={t}>
            <line className={t === 0 ? 'chart-axis' : 'chart-grid'} x1={M.left} x2={M.left + plotW} y1={y(t)} y2={y(t)} />
            <text className="chart-tick" x={M.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
              {yFormat(t)}
            </text>
          </g>
        ))}
        {xIdx.map((i) => (
          <text key={i} className="chart-tick" x={x(i)} y={height - 6} textAnchor={i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle'}>
            {labels[i]}
          </text>
        ))}
        {bandPath && <path d={bandPath} className="chart-band" style={{ fill: series[0]?.color ?? SERIES[0] }} />}
        {areaPath && <path d={areaPath} className="chart-area" style={{ fill: series[0]?.color ?? SERIES[0] }} />}
        {hlinePlaced.map((h) => (
          <g key={h.label}>
            <line className="chart-hline" x1={M.left} x2={M.left + plotW} y1={y(h.y)} y2={y(h.y)} style={{ stroke: h.color ?? 'var(--text-2)' }} />
            <text className="chart-hlabel" x={M.left + 4} y={h.below ? y(h.y) + 12 : y(h.y) - 4}>
              {h.label}
            </text>
          </g>
        ))}
        {series.map((s, k) => (
          <path key={s.name} d={paths[k]} className="chart-line" style={{ stroke: s.color ?? SERIES[k % 3], strokeWidth: s.thin ? 1.5 : 2, strokeDasharray: s.thin ? '3 3' : undefined }} />
        ))}
        {ends.map((e) => (
          <text key={e.k} className="chart-endlabel" x={M.left + plotW + 6} y={e.yy} dominantBaseline="middle">
            {yFormat(e.v)}
          </text>
        ))}
        {hi !== null && (
          <g>
            <line className="chart-crosshair" x1={x(hi)} x2={x(hi)} y1={M.top} y2={M.top + plotH} />
            {series.map((s, k) => {
              const v = s.values[hi]
              if (v === null || v === undefined) return null
              return <circle key={s.name} className="chart-dot" cx={x(hi)} cy={y(v)} r={4} style={{ fill: s.color ?? SERIES[k % 3] }} />
            })}
          </g>
        )}
        <rect x={M.left} y={M.top} width={plotW} height={plotH} className="chart-hit" onPointerMove={onMove} onPointerDown={onMove} onPointerLeave={() => setHover(null)} />
      </svg>
      {series.length >= 2 && (
        <div className="legend">
          {series.map((s, k) => (
            <span key={s.name}>
              <span className="legend-key line" style={{ background: s.color ?? SERIES[k % 3] }} />
              {s.name}
            </span>
          ))}
          {band && (
            <span>
              <span className="legend-key" style={{ background: series[0]?.color ?? SERIES[0], opacity: 0.3 }} />
              fourchette à 95 %
            </span>
          )}
        </div>
      )}
      {hi !== null && <ChartTip title={tipTitles?.[hi] ?? labels[hi] ?? ''} rows={tipRows} style={tipStyle(x(hi), M.top + 10, width)} />}
    </div>
  )
}
