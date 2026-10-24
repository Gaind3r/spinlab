/**
 * Mise en forme « à la française » : virgule décimale, espace fine insécable pour les milliers,
 * signe explicite pour les écarts, dates en heure de Paris. Aucune logique métier ici.
 */

const NBSP = ' ' // espace insécable (avant %, €, BB)
const MINUS = '−' // vrai signe moins typographique

const cache = new Map<string, Intl.NumberFormat>()
function nf(decimals: number, sign: 'auto' | 'always' | 'exceptZero'): Intl.NumberFormat {
  const key = `${decimals}|${sign}`
  let f = cache.get(key)
  if (!f) {
    f = new Intl.NumberFormat('fr-FR', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
      signDisplay: sign,
      useGrouping: true,
    })
    cache.set(key, f)
  }
  return f
}

/** Nombre simple : `1 234,5` (espace fine insécable, virgule). */
export function fmtNum(x: number | null | undefined, decimals = 0): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  return nf(decimals, 'auto').format(x).replace('-', MINUS)
}

/** Écart signé : `+36` / `−4` / `0` (signe explicite sauf pour zéro). */
export function fmtSigned(x: number | null | undefined, decimals = 0): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  return nf(decimals, 'exceptZero').format(x).replace('-', MINUS)
}

/** Euros : `4,00 €` ou signé `+4,00 €`. */
export function fmtEur(x: number | null | undefined, opts: { signed?: boolean; decimals?: number } = {}): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  const d = opts.decimals ?? 2
  const s = opts.signed ? fmtSigned(x, d) : fmtNum(x, d)
  return `${s}${NBSP}€`
}

/** Cave : `1 €`, `2 €`, `0,50 €`. */
export function fmtStake(stake: number | null | undefined): string {
  if (stake === null || stake === undefined) return '—'
  const d = Number.isInteger(stake) ? 0 : 2
  return `${fmtNum(stake, d)}${NBSP}€`
}

/** Pourcentage à partir d'une proportion 0–1 : `61 %`. */
export function fmtPct(p: number | null | undefined, decimals = 0): string {
  if (p === null || p === undefined || Number.isNaN(p)) return '—'
  return `${fmtNum(p * 100, decimals)}${NBSP}%`
}

/** Jetons : entier, sans unité (`128`) ; signé si demandé. */
export function fmtChips(x: number | null | undefined, signed = false): string {
  return signed ? fmtSigned(x, 0) : fmtNum(x, 0)
}

/** Montant en grosses blindes avec les jetons entre parenthèses : `6,4 BB (128)`. */
export function fmtBB(chips: number | null | undefined, bb: number | null | undefined, opts: { signed?: boolean; decimals?: number } = {}): string {
  if (chips === null || chips === undefined || Number.isNaN(chips)) return '—'
  if (!bb) return `${opts.signed ? fmtSigned(chips) : fmtNum(chips)} jetons`
  const v = chips / bb
  const d = opts.decimals ?? (Math.abs(v) >= 100 ? 0 : 1)
  const s = opts.signed ? fmtSigned(v, d) : fmtNum(v, d)
  const c = opts.signed ? fmtSigned(chips, 0) : fmtNum(chips, 0)
  return `${s}${NBSP}BB (${c})`
}

/** Fourchette à 95 % : `[−2 ; +89] à 95 %` (signée par défaut, car il s'agit d'écarts). */
export function fmtCI(ci: [number, number] | null | undefined, opts: { signed?: boolean; decimals?: number; suffix?: boolean } = {}): string {
  if (!ci) return '—'
  const f = (x: number) => (opts.signed ?? true ? fmtSigned(x, opts.decimals ?? 0) : fmtNum(x, opts.decimals ?? 0))
  const core = `[${f(ci[0])}${NBSP}; ${f(ci[1])}]`
  return opts.suffix === false ? core : `${core} à 95${NBSP}%`
}

/** Multiplicateur : `x2`, `x4`, `x10`. */
export function fmtMult(m: number | null | undefined): string {
  if (m === null || m === undefined) return '—'
  return `x${fmtNum(m, Number.isInteger(m) ? 0 : 1)}`
}

/** Place : `1re`, `2e`, `3e`. */
export function fmtPlace(p: number | null | undefined): string {
  if (p === null || p === undefined) return '—'
  return p === 1 ? '1re' : `${p}e`
}

// ----------------------------------------------------------------------------- dates (heure de Paris)

const TZ = 'Europe/Paris'
const partsFmt = new Intl.DateTimeFormat('fr-FR', {
  timeZone: TZ,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})

function parts(d: Date): Record<string, string> {
  const out: Record<string, string> = {}
  for (const p of partsFmt.formatToParts(d)) out[p.type] = p.value
  if (out.hour === '24') out.hour = '00'
  return out
}

/** Accepte une chaîne ISO (avec `Z`, `+00:00` ou sans fuseau = UTC) ou un `Date`. */
export function toDate(x: string | Date | null | undefined): Date | null {
  if (!x) return null
  if (x instanceof Date) return Number.isNaN(x.getTime()) ? null : x
  let s = x.trim()
  if (!/([zZ]|[+-]\d\d:?\d\d)$/.test(s)) s += 'Z' // les horodatages sans fuseau sont en UTC
  const d = new Date(s)
  return Number.isNaN(d.getTime()) ? null : d
}

/** `21/10 18h29` (style des bilans) ; avec l'année si `withYear`. */
export function fmtDateTime(x: string | Date | null | undefined, withYear = false): string {
  const d = toDate(x)
  if (!d) return '—'
  const p = parts(d)
  return withYear ? `${p.day}/${p.month}/${p.year} ${p.hour}h${p.minute}` : `${p.day}/${p.month} ${p.hour}h${p.minute}`
}

/** `21/10/2026`. */
export function fmtDate(x: string | Date | null | undefined, withYear = true): string {
  const d = toDate(x)
  if (!d) return '—'
  const p = parts(d)
  return withYear ? `${p.day}/${p.month}/${p.year}` : `${p.day}/${p.month}`
}

/** `18h29`. */
export function fmtTime(x: string | Date | null | undefined): string {
  const d = toDate(x)
  if (!d) return '—'
  const p = parts(d)
  return `${p.hour}h${p.minute}`
}

/** Durée entre deux instants : `5 min` / `1 h 12`. */
export function fmtDuration(a: string | null | undefined, b: string | null | undefined): string {
  const da = toDate(a)
  const db = toDate(b)
  if (!da || !db) return '—'
  const min = Math.round((db.getTime() - da.getTime()) / 60000)
  if (min < 60) return `${min}${NBSP}min`
  return `${Math.floor(min / 60)}${NBSP}h${NBSP}${String(min % 60).padStart(2, '0')}`
}

/** Vrai si la chaîne est une date acceptée par l'API : `JJ/MM`, `JJ/MM/AAAA`, `JJ/MM HHhMM`. */
export function isApiDate(s: string): boolean {
  return /^\d{1,2}\/\d{1,2}(\/\d{4})?(\s+\d{1,2}h\d{2})?$/.test(s.trim())
}

const isoParis = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })

/** Date du jour à Paris au format `AAAA-MM-JJ` (clé des cool-downs et des cases d'échauffement). */
export function todayParis(d: Date = new Date()): string {
  return isoParis.format(d)
}

/** Durée en secondes → `mm:ss` (chrono de bloc). */
export function fmtClock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds))
  const m = Math.floor(s / 60)
  return `${String(m).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

/** `2026-W43` → `S43` (axe des graphiques par semaine). */
export function fmtWeek(key: string): string {
  const m = key.match(/W(\d{2})$/)
  return m ? `S${Number(m[1])}` : key
}

/** `2026-10-22` → `22/10` (axe des graphiques par jour). */
export function fmtDayKey(key: string): string {
  const m = key.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  return m ? `${m[3]}/${m[2]}` : key
}

/** Date d'il y a `n` jours à Paris, au format accepté par l'API (`JJ/MM/AAAA`). */
export function parisDaysAgo(n: number, now: Date = new Date()): string {
  const d = new Date(now.getTime() - n * 86400000)
  const p = parts(d)
  return `${p.day}/${p.month}/${p.year}`
}

/** Nombre compact pour les axes : `1 234` → `1,2 k`, `38 434` → `38 k`, `−850` → `−850`. */
export function fmtCompact(x: number): string {
  const a = Math.abs(x)
  if (a >= 10000) return `${fmtNum(x / 1000, 0)}${NBSP}k`
  if (a >= 1000) return `${fmtNum(x / 1000, 1)}${NBSP}k`
  return fmtNum(x, a < 10 && !Number.isInteger(x) ? 1 : 0)
}

// ----------------------------------------------------------------------------- statistiques d'affichage

/** Intervalle de Wilson à 95 % d'une proportion, en points de pourcentage arrondis. */
export function wilson(p: number, n: number, z = 1.96): [number, number] {
  if (n <= 0) return [0, 100]
  const z2 = z * z
  const denom = 1 + z2 / n
  const centre = (p + z2 / (2 * n)) / denom
  const half = (z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n))) / denom
  return [Math.max(0, Math.round((centre - half) * 100)), Math.min(100, Math.round((centre + half) * 100))]
}

export type Reliability = 'peu fiable' | 'tendance' | 'fiable'

/** Fiabilité d'un effectif : < 30 peu fiable, 30–100 tendance, ≥ 100 fiable. */
export function reliability(n: number): Reliability {
  if (n < 30) return 'peu fiable'
  if (n < 100) return 'tendance'
  return 'fiable'
}

export { NBSP, MINUS }
