import type { CSSProperties } from 'react'

export interface TipRow {
  name: string
  value: string
  color?: string
}

/** Info-bulle des graphiques : la valeur en gras d'abord, le nom de la série ensuite, clé de ligne colorée. */
export function ChartTip({ title, rows, style }: { title: string; rows: TipRow[]; style: CSSProperties }) {
  return (
    <div className="chart-tip" role="status" style={style}>
      <div className="chart-tip-title">{title}</div>
      {rows.map((r, i) => (
        <div key={`${r.name}-${i}`} className="chart-tip-row">
          <span className="row" style={{ gap: '0.4rem', flexWrap: 'nowrap' }}>
            {r.color && <span className="chart-tip-key" style={{ background: r.color }} />}
            <span>{r.name}</span>
          </span>
          <b>{r.value}</b>
        </div>
      ))}
    </div>
  )
}
