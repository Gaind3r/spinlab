import { fmtSigned, NBSP } from '../format'

export interface BarDatum {
  label: string
  value: number
  n?: number
}

/**
 * Barres horizontales simples (SVG inline, sans bibliothèque) pour des écarts signés : vert à droite du zéro,
 * rouge à gauche. Valeur écrite au bout de chaque barre ; `unit` est l'unité affichée (jetons/partie).
 */
export function Bars({ data, unit = 'jetons/partie', title }: { data: BarDatum[]; unit?: string; title: string }) {
  if (data.length === 0) return <p className="muted">Aucune donnée.</p>
  const max = Math.max(1, ...data.map((d) => Math.abs(d.value)))
  const rowH = 30
  const labelW = 96
  const valueW = 64
  const plotW = 320
  const width = labelW + plotW + valueW * 2
  const height = rowH * data.length + 8
  const zeroX = labelW + valueW + plotW / 2
  const scale = plotW / 2 / max

  return (
    <figure className="bars">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title}, en ${unit}`} className="bars-svg">
        <title>{`${title} (${unit})`}</title>
        <line x1={zeroX} x2={zeroX} y1={0} y2={height} className="bars-axis" />
        {data.map((d, i) => {
          const y = i * rowH + 4
          const w = Math.max(2, Math.abs(d.value) * scale)
          const x = d.value >= 0 ? zeroX : zeroX - w
          const pos = d.value >= 0
          const txt = `${fmtSigned(d.value, Math.abs(d.value) < 10 ? 1 : 0)}`
          const tooltip = `${d.label} : ${txt}${NBSP}${unit}${d.n !== undefined ? ` (n${NBSP}= ${d.n})` : ''}`
          return (
            <g key={d.label} className="bars-row">
              <title>{tooltip}</title>
              <text x={labelW - 8} y={y + rowH / 2 - 4} textAnchor="end" dominantBaseline="middle" className="bars-label">
                {d.label}
              </text>
              <rect x={x} y={y + 4} width={w} height={rowH - 16} rx={3} className={pos ? 'bar-pos' : 'bar-neg'} />
              <text
                x={pos ? x + w + 6 : x - 6}
                y={y + rowH / 2 - 4}
                textAnchor={pos ? 'start' : 'end'}
                dominantBaseline="middle"
                className="bars-value"
              >
                {txt}
              </text>
            </g>
          )
        })}
      </svg>
      <figcaption className="muted small">{unit} ; à droite du trait : gain, à gauche : perte.</figcaption>
    </figure>
  )
}
