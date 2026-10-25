import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { AfterQuestion, TrainerAnswer } from '../../api'
import type { TrainerItemT } from '../../apiTable'
import { fmtDate, fmtNum, NBSP } from '../../format'
import type { FreeAction, TableOption } from '../../tableTypes'
import { nodeKeyFr } from '../../decisionText'
import { EvidenceBadge, VILLAIN_FR, labelOf as labelOfItem, rngInfo } from '../../trainerText'
import { freeActionLabel } from './actions'
import { EvBars } from './EvBars'

export interface RevealProps {
  item: TrainerItemT
  /** Ce que le joueur a fait à la table (null : temps écoulé). */
  action: FreeAction | null
  result: TrainerAnswer
  options: TableOption[]
  onNext?: () => void
  nextLabel?: string
  compact?: boolean
  children?: ReactNode
}

/** Lignes « faits » de l'explication : fréquences mesurées (avec leur n) et alternative équilibre ; le reste va dans le détail. */
export function keyFacts(explanation: string | null | undefined): { facts: string[]; rest: string[] } {
  const lines = (explanation ?? '').split('\n').map((l) => l.trim()).filter(Boolean)
  const facts: string[] = []
  const rest: string[] = []
  for (const l of lines) {
    const isFact = (/\d\s?%/.test(l) && /\(n\s?=|n\s?=/.test(l) && !/^EV de chaque/.test(l)) || /^Sous l[’']équilibre/.test(l) || /^Garde-fou|^Règle R\d/.test(l)
    if (isFact && facts.length < 3) facts.push(l)
    else rest.push(l)
  }
  return { facts, rest }
}

/**
 * Après la réponse : verdict en grand, EV perdue, ta décision contre la meilleure, EV de chaque option en barres,
 * les deux ou trois faits qui expliquent, le détail replié, et « Suivant ». Large, sous la table.
 */
export function Reveal({ item, action, result, options, onNext, nextLabel, compact, children }: RevealProps) {
  const q = item.question
  const rows = result.ev_table ?? item.ev_table
  const label = (id: string) => labelOfItem(item, options, id)
  const rng = rngInfo(item)
  const timeout = action === null
  const borderline = !result.correct && !timeout && result.ev_lost_bb < 0.1
  const tone = result.correct ? 'good' : borderline ? 'mid' : 'bad'
  const title = result.correct ? 'Bonne décision' : timeout ? 'Pas de réponse à temps' : borderline ? 'Cas limite' : 'Pas la meilleure option'
  const mineId = timeout ? null : (result.answer ?? result.matched?.option ?? null)
  const mineLabel = timeout ? 'aucune (temps écoulé)' : action ? freeActionLabel(action) : mineId ? label(mineId) : '—'
  const bestLabel = label(result.correct_option)
  const note = result.matched?.note
  const excludedNotes = useMemo(() => rows.filter((r) => r.excluded).map((r) => String(r.excluded)), [rows])
  const { facts, rest } = useMemo(() => {
    const k = keyFacts(q.explanation ?? null)
    // la raison d'une option écartée est déjà affichée sous les barres : pas deux fois
    return { facts: k.facts.filter((f) => !excludedNotes.some((n) => f.startsWith(n.slice(0, 40)))), rest: k.rest }
  }, [q.explanation, excludedNotes])
  const source = q.source_label ?? q.source
  const vt = q.villain_type ? (VILLAIN_FR[q.villain_type] ?? q.villain_type) : null
  const isReal = !!q.hand_id
  return (
    <section className={`rev ${tone}${compact ? ' compact' : ''}`} role="status" aria-live="polite">
      <header className="rev-head">
        <div className="rev-verdict">
          <span className="rev-mark" aria-hidden="true">
            {result.correct ? '✓' : borderline ? '≈' : timeout ? '⏱' : '✗'}
          </span>
          <span className="rev-title">{title}</span>
          <span className="rev-lost" title="EV perdue par rapport à la meilleure option">
            {result.ev_lost_bb > 0 ? `−${fmtNum(result.ev_lost_bb, 2)}` : '0,00'}
            {NBSP}BB
          </span>
          {item.evidence ? (
            <span className="rev-evidence">
              <EvidenceBadge level={item.evidence.level} label={item.evidence.label_fr} />
            </span>
          ) : null}
        </div>
        <div className="rev-you">
          <span>
            Toi : <b className="mine">{mineLabel}</b>
          </span>
          {!result.correct && (
            <span>
              Meilleure : <b className="best">{bestLabel}</b>
            </span>
          )}
          {rng ? (
            <span className="rev-muted">
              tirage {fmtNum(rng.draw)} {rng.draw < rng.threshold ? '<' : '≥'} {fmtNum(rng.threshold)}
            </span>
          ) : null}
        </div>
        {note ? <p className="rev-note">{note.charAt(0).toUpperCase() + note.slice(1)}.</p> : null}
        {mineId === 'hors_menu' ? <p className="rev-note">Comptée comme la pire option du menu (taille non évaluée).</p> : null}
      </header>

      {rows.length > 0 && <EvBars rows={rows} mine={mineId} best={result.correct_option} labelOf={label} compact={compact} />}
      {result.menu?.note ? <p className="rev-muted">{result.menu.note}</p> : null}
      {rows
        .filter((r) => r.excluded)
        .map((r) => (
          <p key={r.option} className="rev-muted">
            <b>{label(r.option)}</b> — non retenue : {r.excluded}.
          </p>
        ))}

      {(facts.length > 0 || (!isReal && q.hypothesis)) && (
        <ul className="rev-facts">
          {facts.map((f) => (
            <li key={f}>{f}</li>
          ))}
          {!isReal && q.hypothesis ? <li>Hypothèse : {q.hypothesis}.</li> : null}
          {!isReal && typeof q.guardrail === 'string' && q.guardrail ? (
            <li>
              Garde-fou <b>{q.guardrail}</b>
              {typeof q.r3_range === 'string' ? ` — grille : ${q.r3_range}` : ''}
            </li>
          ) : null}
        </ul>
      )}

      {!compact && (
        <details className="rev-more">
          <summary>Le détail</summary>
          <dl className="rev-kv">
            {source && (
              <>
                <dt>Source</dt>
                <dd>{source}</dd>
              </>
            )}
            {(vt || q.hypothesis) && isReal && (
              <>
                <dt>Adversaire</dt>
                <dd>
                  {vt}
                  {vt && q.hypothesis ? ' — ' : ''}
                  {q.hypothesis}
                </dd>
              </>
            )}
            {typeof q.ev_note === 'string' && q.ev_note && (
              <>
                <dt>Note EV</dt>
                <dd>{q.ev_note}</dd>
              </>
            )}
            {typeof q.open_range === 'string' && (
              <>
                <dt>Liste d'ouverture</dt>
                <dd className="mono">{q.open_range}</dd>
              </>
            )}
            {typeof q.attribution === 'string' && (
              <>
                <dt>Attribution</dt>
                <dd>{q.attribution}</dd>
              </>
            )}
            {item.node_key && (
              <>
                <dt>Nœud</dt>
                <dd>{nodeKeyFr(item.node_key)}</dd>
              </>
            )}
            <dt>Prochaine révision</dt>
            <dd>
              {result.next_due ? fmtDate(result.next_due) : '—'}
              {result.interval_days !== null && result.interval_days !== undefined ? ` (dans ${fmtNum(result.interval_days)} jour${result.interval_days > 1 ? 's' : ''})` : ''}
            </dd>
          </dl>
          {rest.length > 0 && <p className="rev-text">{rest.join('\n')}</p>}
        </details>
      )}
      {!compact && result.after_question && <AfterBlock a={result.after_question} />}

      <footer className="rev-actions">
        {q.hand_id && (
          <Link className="rev-link" to={`/main/${q.hand_id}`}>
            Revoir la main dans le replayer →
          </Link>
        )}
        {children}
        <span className="spacer" />
        {onNext && (
          <button type="button" className="rev-next" onClick={onNext} autoFocus>
            {nextLabel ?? 'Suivant'} <span className="kbd">Entrée</span>
          </button>
        )}
      </footer>
    </section>
  )
}

/** Après un drill équilibre : « comment ce type d'adversaire jouerait-il ? » (pas noté, texte de l'API). */
function AfterBlock({ a }: { a: AfterQuestion }) {
  const [choice, setChoice] = useState<string | null>(null)
  return (
    <details className="rev-more rev-after">
      <summary>Et face à un récréatif ?</summary>
      <p>{a.text}</p>
      <div className="choices">
        {a.choices.map((c) => (
          <button key={c} type="button" className={choice === c ? 'chosen' : ''} onClick={() => setChoice(c)}>
            {c}
          </button>
        ))}
      </div>
      {choice && (
        <>
          <p>
            <strong>Repère :</strong> {a.expected_fr}
          </p>
          <p>{a.hint_fr}</p>
          <p className="rev-muted">Source : {a.source}. Pas noté : sert au transfert vers les vraies mains.</p>
        </>
      )}
    </details>
  )
}
