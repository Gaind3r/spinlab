import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { fmtStake, isApiDate, parisDaysAgo } from '../format'

/** Filtres de période et de cave partagés par Bilan, Parties et Fuites, conservés dans l'URL (liens partageables, retour arrière). */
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
        style={{ width: '8.5rem' }}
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

const PRESETS: { v: string; label: string; days: number | null }[] = [
  { v: 'all', label: 'tout', days: null },
  { v: '7', label: '7 jours', days: 7 },
  { v: '30', label: '30 jours', days: 30 },
  { v: '60', label: '60 jours', days: 60 },
  { v: '90', label: '90 jours', days: 90 },
  { v: 'custom', label: 'dates…', days: null },
]

function presetOf(since: string, until: string): string {
  if (!since && !until) return 'all'
  if (!until) for (const p of PRESETS) if (p.days && parisDaysAgo(p.days) === since) return p.v
  return 'custom'
}

/**
 * Période en une rangée : un choix rapide (tout / 7 / 30 / 60 / 90 jours) et, au besoin, deux dates libres
 * au format de l'API (heure de Paris), appliquées par le bouton « Appliquer ».
 */
export function PeriodFields({ f }: { f: ReturnType<typeof usePeriodFilters> }) {
  const [since, setSince] = useState(f.since)
  const [until, setUntil] = useState(f.until)
  const [preset, setPreset] = useState(() => presetOf(f.since, f.until))
  useEffect(() => {
    setSince(f.since)
    setUntil(f.until)
    setPreset(presetOf(f.since, f.until))
  }, [f.since, f.until])

  function choose(v: string) {
    setPreset(v)
    const p = PRESETS.find((x) => x.v === v)
    if (!p || v === 'custom') return
    f.set({ since: p.days ? parisDaysAgo(p.days) : '', until: '' })
  }
  function apply(e: FormEvent) {
    e.preventDefault()
    f.set({ since: since.trim(), until: until.trim() })
  }
  return (
    <>
      <label className="field">
        Période
        <select value={preset} onChange={(e) => choose(e.target.value)}>
          {PRESETS.map((p) => (
            <option key={p.v} value={p.v}>
              {p.label}
            </option>
          ))}
        </select>
      </label>
      {preset === 'custom' && (
        <>
          <DateField label="Depuis" value={since} ok={!since || isApiDate(since)} onChange={setSince} />
          <DateField label="Jusqu'au" value={until} ok={!until || isApiDate(until)} onChange={setUntil} />
          <button type="submit" className="btn btn-small" onClick={apply}>
            Appliquer
          </button>
        </>
      )}
    </>
  )
}

/** Rangée de filtres unique, en haut de la page ; tout ce qui suit s'y rapporte. */
export function FilterBar({ children, onSubmit }: { children: ReactNode; onSubmit?: (e: FormEvent) => void }) {
  return (
    <form className="filters" onSubmit={onSubmit ?? ((e) => e.preventDefault())}>
      {children}
    </form>
  )
}
