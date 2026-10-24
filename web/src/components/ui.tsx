import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { LEXIQUE, type TermKey } from '../lexique'
import { fmtBB, fmtNum, fmtPct, reliability, wilson, type Reliability, NBSP } from '../format'
import type { ApiError } from '../api'

// ----------------------------------------------------------------------------- jargon au survol

/** Mot de jargon souligné en pointillé ; la définition (annexe B) apparaît au survol ou au focus. */
export function Term({ k, children }: { k: TermKey; children?: ReactNode }) {
  const e = LEXIQUE[k]
  return (
    <span className="term" tabIndex={0}>
      {children ?? e.label}
      <span className="tip" role="tooltip">
        {e.def}
      </span>
    </span>
  )
}

/** Même rendu que `Term`, mais avec un texte de définition venu de l'API (définitions du HUD Winamax, par exemple). */
export function Hint({ text, children }: { text: string; children: ReactNode }) {
  return (
    <span className="term" tabIndex={0}>
      {children}
      <span className="tip" role="tooltip">
        {text}
      </span>
    </span>
  )
}

/** Barre de progression simple (0–1), avec un repère optionnel (`target`, 0–1) et une teinte. */
export function Progress({ value, target, tone = 'accent', label }: { value: number; target?: number; tone?: 'accent' | 'gain' | 'loss' | 'warn'; label?: string }) {
  const v = Math.max(0, Math.min(1, value))
  return (
    <div className="progress" role="progressbar" aria-valuenow={Math.round(v * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={label} title={label}>
      <div className={`progress-fill ${tone}`} style={{ width: `${v * 100}%` }} />
      {target !== undefined && <div className="progress-target" style={{ left: `${Math.max(0, Math.min(1, target)) * 100}%` }} />}
    </div>
  )
}

// ----------------------------------------------------------------------------- fiabilité

const RELIABILITY_CLASS: Record<Reliability, string> = {
  'peu fiable': 'badge badge-weak',
  tendance: 'badge badge-trend',
  fiable: 'badge badge-solid',
}

/** Badge « peu fiable » (< 30), « tendance » (30–100), « fiable » (≥ 100), avec l'effectif. */
export function Badge({ n, label }: { n: number; label?: string }) {
  const r = reliability(n)
  return (
    <span className={RELIABILITY_CLASS[r]} title={`${label ?? 'effectif'} : n = ${fmtNum(n)}`}>
      {r}
    </span>
  )
}

// ----------------------------------------------------------------------------- nombres composés

/**
 * Pourcentage toujours accompagné de son effectif et de son intervalle : `61 % (n = 18, [38 ; 80])`.
 * `value` est une proportion 0–1 ; sans `ci`, l'intervalle de Wilson à 95 % est calculé.
 */
export function Pct({ value, n, ci, decimals = 0 }: { value: number; n: number; ci?: [number, number]; decimals?: number }) {
  const [lo, hi] = ci ?? wilson(value, n)
  return (
    <span className="pct">
      {fmtPct(value, decimals)}
      <span className="pct-n">
        {' '}
        (n{NBSP}= {fmtNum(n)}, [{fmtNum(lo)}{NBSP}; {fmtNum(hi)}])
      </span>
    </span>
  )
}

/** Montant en BB avec les jetons entre parenthèses : « 6,4 BB (128) ». */
export function BB({ chips, bb, signed = false, decimals }: { chips: number | null | undefined; bb: number | null | undefined; signed?: boolean; decimals?: number }) {
  const cls = signed && chips ? (chips > 0 ? 'gain' : chips < 0 ? 'loss' : '') : ''
  return <span className={`bb ${cls}`.trim()}>{fmtBB(chips, bb, { signed, decimals })}</span>
}

// ----------------------------------------------------------------------------- tuiles et sections

export function Tile({ label, value, sub, tone, wide }: { label: ReactNode; value: ReactNode; sub?: ReactNode; tone?: 'gain' | 'loss' | 'muted' | 'accent'; wide?: boolean }) {
  return (
    <div className={`tile${wide ? ' tile-wide' : ''}`}>
      <div className="tile-label">{label}</div>
      <div className={`tile-value${tone ? ` ${tone}` : ''}`}>{value}</div>
      {sub !== undefined && sub !== null && <div className="tile-sub">{sub}</div>}
    </div>
  )
}

export function Tiles({ children }: { children: ReactNode }) {
  return <div className="tiles">{children}</div>
}

export function Section({ title, children, aside, id }: { title: ReactNode; children?: ReactNode; aside?: ReactNode; id?: string }) {
  return (
    <section className="section" id={id}>
      <header className="section-head">
        <h2>{title}</h2>
        {aside && <div className="section-aside">{aside}</div>}
      </header>
      {children}
    </section>
  )
}

/** Section réservée : titre présent, contenu « au prochain jalon ». */
export function Reserved({ title, text }: { title: ReactNode; text?: string }) {
  return (
    <Section title={title}>
      <div className="reserved">
        <span className="badge badge-weak">prochain jalon</span> {text ?? 'Cette section se remplira quand le moteur correspondant sera livré.'}
      </div>
    </Section>
  )
}

/** Gabarit d'écran non encore servi par l'API. */
export function Placeholder({ title, what, items }: { title: string; what: string; items?: string[] }) {
  return (
    <div className="page">
      <h1>{title}</h1>
      <div className="notice">
        <strong>Disponible au prochain jalon.</strong> {what}
      </div>
      {items && items.length > 0 && (
        <ul className="plain-list">
          {items.map((it) => (
            <li key={it}>{it}</li>
          ))}
        </ul>
      )}
      <p className="muted">
        En attendant : <Link to="/bilan">bilan</Link>, <Link to="/parties">parties</Link>, <Link to="/">tableau de bord</Link>.
      </p>
    </div>
  )
}

// ----------------------------------------------------------------------------- états

export function Loading({ text = 'Chargement…' }: { text?: string }) {
  return (
    <div className="loading" role="status">
      {text}
    </div>
  )
}

export function ErrorBox({ error, retry }: { error: ApiError | Error | string; retry?: () => void }) {
  const msg = typeof error === 'string' ? error : error.message
  return (
    <div className="error" role="alert">
      <strong>Erreur.</strong> {msg}
      {retry && (
        <>
          {' '}
          <button type="button" className="btn btn-small" onClick={retry}>
            Réessayer
          </button>
        </>
      )}
    </div>
  )
}

export function Notice({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'warn' }) {
  return <div className={`notice${tone === 'warn' ? ' notice-warn' : ''}`}>{children}</div>
}

/** Valeur signée colorée (vert gain, rouge perte). */
export function Signed({ value, children }: { value: number | null | undefined; children: ReactNode }) {
  const cls = value === null || value === undefined || value === 0 ? '' : value > 0 ? 'gain' : 'loss'
  return <span className={cls}>{children}</span>
}
