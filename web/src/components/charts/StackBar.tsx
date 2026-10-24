import { fmtPct } from '../../format'

export interface StackPart {
  label: string
  value: number
  color: string
}

/** Barre de probabilité empilée (parts qui somment à 1), avec légende obligatoire (plusieurs parts). */
export function StackBar({ parts, ariaLabel }: { parts: StackPart[]; ariaLabel: string }) {
  const total = parts.reduce((s, p) => s + Math.max(0, p.value), 0) || 1
  return (
    <div role="img" aria-label={ariaLabel}>
      <div className="bar-stack">
        {parts.map((p) => (
          <span key={p.label} style={{ width: `${(Math.max(0, p.value) / total) * 100}%`, background: p.color }} title={`${p.label} : ${fmtPct(p.value, 1)}`} />
        ))}
      </div>
      <div className="legend">
        {parts.map((p) => (
          <span key={p.label}>
            <span className="legend-key" style={{ background: p.color }} />
            {p.label} <b>{fmtPct(p.value, p.value < 0.1 ? 1 : 0)}</b>
          </span>
        ))}
      </div>
    </div>
  )
}
