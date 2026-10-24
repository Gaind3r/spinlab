import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { LEXIQUE, type TermKey } from '../lexique'
import { fmtBB, fmtNum, fmtPct, fmtSigned, reliability, wilson, type Reliability, NBSP } from '../format'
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
 * `stack` met l'effectif et l'intervalle en petit et gris **sous** le chiffre (pas dans la phrase).
 */
export function Pct({ value, n, ci, decimals = 0, stack = false }: { value: number; n: number; ci?: [number, number]; decimals?: number; stack?: boolean }) {
  const [lo, hi] = ci ?? wilson(value, n)
  return (
    <span className={`pct${stack ? ' stack' : ''}`}>
      {fmtPct(value, decimals)}
      {stack ? (
        <span className="pct-n">
          n{NBSP}= {fmtNum(n)} · [{fmtNum(lo)}{NBSP}; {fmtNum(hi)}]
        </span>
      ) : (
        <span className="pct-n">
          {' '}
          (n{NBSP}= {fmtNum(n)}, [{fmtNum(lo)}{NBSP}; {fmtNum(hi)}])
        </span>
      )}
    </span>
  )
}

/** Montant en BB avec les jetons entre parenthèses : « 6,4 BB (128) ». */
export function BB({ chips, bb, signed = false, decimals }: { chips: number | null | undefined; bb: number | null | undefined; signed?: boolean; decimals?: number }) {
  const cls = signed && chips ? (chips > 0 ? 'gain' : chips < 0 ? 'loss' : '') : ''
  return <span className={`bb ${cls}`.trim()}>{fmtBB(chips, bb, { signed, decimals })}</span>
}

/** Effectif et intervalle en petit et gris sous un chiffre : `n = 332 · [−21 ; +65]`. */
export function StatN({ n, ci, label, children }: { n?: number; ci?: [number, number] | null; label?: string; children?: ReactNode }) {
  const parts: string[] = []
  if (n !== undefined) parts.push(`n${NBSP}= ${fmtNum(n)}`)
  if (ci) parts.push(`[${fmtSigned(ci[0])}${NBSP}; ${fmtSigned(ci[1])}] à 95${NBSP}%`)
  if (label) parts.push(label)
  return (
    <span className="stat-n">
      {parts.join(' · ')}
      {children}
    </span>
  )
}

/** Écart avec flèche colorée : ▲ +12 / ▼ −4 / → 0. `goodUp` inverse la polarité si « plus » est mauvais. */
export function Delta({ value, decimals = 0, unit, goodUp = true, threshold = 0 }: { value: number | null | undefined; decimals?: number; unit?: string; goodUp?: boolean; threshold?: number }) {
  if (value === null || value === undefined || Number.isNaN(value)) return <span className="delta flat">—</span>
  const up = value > threshold
  const down = value < -threshold
  const good = (up && goodUp) || (down && !goodUp)
  const cls = up || down ? (good ? 'up' : 'down') : 'flat'
  const arrow = up ? '▲' : down ? '▼' : '→'
  return (
    <span className={`delta ${cls}`}>
      <span className="change-arrow" aria-hidden="true">
        {arrow}
      </span>
      {fmtSigned(value, decimals)}
      {unit ? `${NBSP}${unit}` : ''}
    </span>
  )
}

// ----------------------------------------------------------------------------- tuiles et sections

export function Tile({ label, value, sub, tone, wide, size }: { label: ReactNode; value: ReactNode; sub?: ReactNode; tone?: 'gain' | 'loss' | 'muted' | 'accent'; wide?: boolean; size?: 'hero' | 'sm' }) {
  return (
    <div className={`tile${wide ? ' tile-wide' : ''}${size ? ` ${size}` : ''}`}>
      <div className="tile-label">{label}</div>
      <div className={`tile-value${tone ? ` ${tone}` : ''}`}>{value}</div>
      {sub !== undefined && sub !== null && <div className="tile-sub">{sub}</div>}
    </div>
  )
}

export function Tiles({ children, cols }: { children: ReactNode; cols?: 2 | 4 }) {
  return <div className={`tiles${cols ? ` cols-${cols}` : ''}`}>{children}</div>
}

/** Petit chiffre clé (étiquette, valeur, sous-ligne), sans cadre : à poser en rangée dans une carte. */
export function Kpi({ label, value, sub, tone }: { label: ReactNode; value: ReactNode; sub?: ReactNode; tone?: 'gain' | 'loss' | 'muted' | 'accent' }) {
  return (
    <div className="kpi">
      <div className="kpi-label">{label}</div>
      <div className={`kpi-value${tone ? ` ${tone}` : ''}`}>{value}</div>
      {sub !== undefined && sub !== null && <div className="kpi-sub">{sub}</div>}
    </div>
  )
}

export function Section({ title, children, aside, id, lead }: { title: ReactNode; children?: ReactNode; aside?: ReactNode; id?: string; lead?: ReactNode }) {
  return (
    <section className="section" id={id}>
      <header className="section-head">
        <h2>{title}</h2>
        {aside && <div className="section-aside">{aside}</div>}
      </header>
      {lead && <p className="section-lead">{lead}</p>}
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

/** Bloc repliable : au plus deux phrases visibles, le reste derrière « Voir le détail ». */
export function Fold({ summary, children, open = false, plain = false, className }: { summary: ReactNode; children: ReactNode; open?: boolean; plain?: boolean; className?: string }) {
  return (
    <details className={`fold${plain ? ' plain' : ''}${className ? ` ${className}` : ''}`} open={open}>
      <summary>{summary}</summary>
      <div className="fold-body">{children}</div>
    </details>
  )
}

/** Pagination côté client : `shown` éléments visibles, puis « Voir plus » par paquets de `step`. */
export function usePaged(total: number, initial = 5, step = 10) {
  const [shown, setShown] = useState(initial)
  return {
    shown: Math.min(shown, total),
    hasMore: shown < total,
    more: () => setShown((s) => s + step),
    all: () => setShown(total),
    reset: () => setShown(initial),
  }
}

export function MoreRow({ hidden, onMore, onAll, label = 'éléments', children }: { hidden: number; onMore: () => void; onAll?: () => void; label?: string; children?: ReactNode }) {
  if (hidden <= 0 && !children) return null
  return (
    <div className="more-row">
      {children ?? (
        <span>
          et {fmtNum(hidden)} {label} de plus
        </span>
      )}
      {hidden > 0 && (
        <button type="button" className="btn btn-small" onClick={onMore}>
          Voir plus
        </button>
      )}
      {hidden > 10 && onAll && (
        <button type="button" className="btn btn-small btn-ghost" onClick={onAll}>
          Tout voir
        </button>
      )}
    </div>
  )
}

// ----------------------------------------------------------------------------- statuts, jauges, comparaisons

export type StatusKind = 'good' | 'warn' | 'serious' | 'critical' | 'neutral'
const STATUS_ICON: Record<StatusKind, string> = { good: '✓', warn: '!', serious: '▲', critical: '✕', neutral: '·' }

/** Statut fixe (bon / attention / grave / critique) : toujours icône + libellé, jamais la couleur seule. */
export function Status({ kind, children, title }: { kind: StatusKind; children: ReactNode; title?: string }) {
  return (
    <span className={`status status-${kind}`} title={title}>
      <span className="status-ico" aria-hidden="true">
        {STATUS_ICON[kind]}
      </span>
      {children}
    </span>
  )
}

/** Jauge horizontale à repères (repères d'échantillon : 300 / 500 / 1 000 / 2 000 / 3 000 / 7 000), échelle racine carrée. */
export function Gauge({ value, marks, max, caption, tone = 'accent' }: { value: number; marks: { at: number; label: string }[]; max?: number; caption?: ReactNode; tone?: 'accent' | 'good' | 'bad' | 'blue' }) {
  const top = max ?? Math.max(value, ...marks.map((m) => m.at))
  const pos = (x: number) => `${Math.max(0, Math.min(1, Math.sqrt(x / top))) * 100}%`
  return (
    <div className="gauge" role="img" aria-label={`${fmtNum(value)} ; repères : ${marks.map((m) => `${fmtNum(m.at)} ${m.label}`).join(', ')}`}>
      <div className="gauge-track">
        <div className={`gauge-fill ${tone}`} style={{ width: pos(value) }} />
        {marks.map((m) => (
          <div key={m.at} className={`gauge-tick${m.at <= value ? ' reached' : ''}`} style={{ left: pos(m.at) }} />
        ))}
        <div className="gauge-cursor" style={{ left: pos(value) }} title={fmtNum(value)} />
        {marks.map((m) => (
          <div key={`l${m.at}`} className={`gauge-tick-label${m.at <= value ? ' reached' : ''}`} style={{ left: pos(m.at) }}>
            {fmtNum(m.at)}
            <br />
            <span>{m.label}</span>
          </div>
        ))}
      </div>
      {caption && <div className="gauge-caption">{caption}</div>}
    </div>
  )
}

/** Deux barres côte à côte : réel contre attendu (victoires, tapis gagnés). */
export function Compare({ real, expected, realLabel = 'réel', expectedLabel = 'attendu', fmt = (x: number) => fmtNum(x, 1), max }: { real: number; expected: number; realLabel?: string; expectedLabel?: string; fmt?: (x: number) => string; max?: number }) {
  const top = max ?? Math.max(real, expected, 1)
  const w = (x: number) => `${Math.max(1, (x / top) * 100)}%`
  return (
    <div className="compare" role="img" aria-label={`${realLabel} ${fmt(real)} contre ${expectedLabel} ${fmt(expected)}`}>
      <div className="compare-row">
        <span className="lab">{realLabel}</span>
        <div>
          <div className="compare-bar" style={{ width: w(real) }} />
        </div>
        <span className="val">{fmt(real)}</span>
      </div>
      <div className="compare-row">
        <span className="lab">{expectedLabel}</span>
        <div>
          <div className="compare-bar exp" style={{ width: w(expected) }} />
        </div>
        <span className="val muted">{fmt(expected)}</span>
      </div>
    </div>
  )
}

/** Onglets en segments (Avant / Pendant / Après…). */
export function Seg<T extends string>({ options, value, onChange }: { options: { v: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="seg" role="tablist">
      {options.map((o) => (
        <button key={o.v} type="button" role="tab" aria-selected={value === o.v} className={value === o.v ? 'active' : ''} onClick={() => onChange(o.v)}>
          {o.label}
        </button>
      ))}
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
