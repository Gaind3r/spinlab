import { useWidth } from './chartUtils'

/** Mini-courbe sans axes (12–900 points), avec une ligne de base optionnelle (0 ou un seuil). */
export function Sparkline({ values, height = 40, baseline, color = 'var(--s1)', ariaLabel }: { values: (number | null)[]; height?: number; baseline?: number; color?: string; ariaLabel: string }) {
  const [ref, width] = useWidth<HTMLDivElement>(240)
  const pts = values.map((v, i) => [i, v] as const).filter((p): p is readonly [number, number] => p[1] !== null && Number.isFinite(p[1]))
  if (pts.length < 2) return <div className="chart-empty small">—</div>
  const n = values.length
  let lo = Math.min(...pts.map((p) => p[1]))
  let hi = Math.max(...pts.map((p) => p[1]))
  if (baseline !== undefined) (lo = Math.min(lo, baseline)), (hi = Math.max(hi, baseline))
  if (lo === hi) (lo -= 1), (hi += 1)
  const pad = 3
  const x = (i: number) => (n <= 1 ? width / 2 : (i / (n - 1)) * width)
  const y = (v: number) => pad + (height - 2 * pad) - ((v - lo) / (hi - lo)) * (height - 2 * pad)
  const d = pts.map((p, k) => `${k === 0 ? 'M' : 'L'}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join('')
  const last = pts[pts.length - 1]!
  return (
    <div ref={ref} className="chart">
      <svg className="spark" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel}>
        <title>{ariaLabel}</title>
        {baseline !== undefined && <line className="spark-base" x1={0} x2={width} y1={y(baseline)} y2={y(baseline)} />}
        <path d={d} className="spark-line" style={{ stroke: color }} />
        <circle cx={x(last[0])} cy={y(last[1])} r={3} style={{ fill: color, stroke: 'var(--surface)', strokeWidth: 2 }} />
      </svg>
    </div>
  )
}
