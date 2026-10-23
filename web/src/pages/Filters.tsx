import { useSearchParams } from 'react-router-dom'
import { fmtStake, isApiDate } from '../format'

/** Filtres de période et de cave partagés par Bilan et Parties, conservés dans l'URL (liens partageables, retour arrière). */
export function usePeriodFilters() {
  const [sp, setSp] = useSearchParams()
  const since = sp.get('since') ?? ''
  const until = sp.get('until') ?? ''
  const stake = sp.get('stake') ?? ''
  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v)
      else next.delete(k)
    }
    next.delete('offset')
    setSp(next, { replace: true })
  }
  return { sp, set, since, until, stake, sinceOk: !since || isApiDate(since), untilOk: !until || isApiDate(until) }
}

export function DateField({ label, value, ok, onChange }: { label: string; value: string; ok: boolean; onChange: (v: string) => void }) {
  return (
    <label className="field">
      {label}
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="JJ/MM ou JJ/MM/AAAA"
        className={ok ? '' : 'invalid'}
        title="Formats acceptés : JJ/MM, JJ/MM/AAAA, JJ/MM HHhMM (heure de Paris)"
        spellCheck={false}
      />
    </label>
  )
}

export function StakeField({ value, stakes, onChange }: { value: string; stakes: number[]; onChange: (v: string) => void }) {
  return (
    <label className="field">
      Cave
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">toutes</option>
        {stakes.map((s) => (
          <option key={s} value={String(s)}>
            {fmtStake(s)}
          </option>
        ))}
      </select>
    </label>
  )
}
