import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { AfterQuestion, TrainerAnswer } from '../../api'
import type { TrainerItemT } from '../../apiTable'
import { fmtDate, fmtNum, NBSP } from '../../format'
import type { TableOption } from '../../tableTypes'
import { nodeKeyFr } from '../../decisionText'
import { VILLAIN_FR, rngInfo } from '../../trainerText'
import { EvRows } from './EvRows'
import { optionLabelFr } from './replay'

export interface RevealPanelProps {
  item: TrainerItemT
  answer: string
  result: TrainerAnswer
  /** Options de la table (libellés avec montants) ; sinon `options_fr` de la question. */
  options?: TableOption[]
  onNext?: () => void
  nextLabel?: string
  compact?: boolean
  children?: ReactNode
}

/** Libellé d'une option : table (« Suivre 5,2 BB ») → `options_fr` → identifiant. */
export function optionLabelFor(item: TrainerItemT, options: TableOption[] | undefined, id: string): string {
  const o = options?.find((x) => x.id === id)
  if (o) return optionLabelFr(o)
  const fr = item.question.options_fr?.[id]
  if (fr) return fr
  if (item.question.mode === 'population' && /^\d+$/.test(id)) return `${id}${NBSP}%`
  return id
}

/**
 * Après réponse : verdict en grand, EV perdue, meilleure option, table d'EV compacte, source et hypothèse,
 * explication dépliable (fermée par défaut), question d'après-drill, bouton « Suivant ».
 */
export function RevealPanel({ item, answer, result, options, onNext, nextLabel, compact, children }: RevealPanelProps) {
  const q = item.question
  const rows = result.ev_table ?? item.ev_table
  const label = (id: string) => optionLabelFor(item, options, id)
  const rng = rngInfo(item)
  const timeout = answer === 'timeout'
  const borderline = !result.correct && !timeout && result.ev_lost_bb < 0.1
  const tone = result.correct ? 'good' : borderline ? 'mid' : 'bad'
  const title = result.correct ? 'Bonne décision' : timeout ? 'Pas de réponse à temps' : borderline ? 'Cas limite' : 'Pas la bonne option'
  const source = q.source_label ?? q.source
  const vt = q.villain_type ? (VILLAIN_FR[q.villain_type] ?? q.villain_type) : null
  return (
    <div className="rv" role="status">
      <div className={`rv-verdict ${tone}`}>
        <span className="big">{title}</span>
        <span className="ev-lost">
          EV perdue : {fmtNum(result.ev_lost_bb, 2)}
          {NBSP}BB{borderline ? <small> (écart &lt; 0,10 BB)</small> : null}
        </span>
      </div>
      <p className="rv-line">
        Ta réponse : <strong className="mine">{timeout ? 'aucune (temps écoulé)' : label(answer)}</strong> · meilleure option : <strong className="best">{label(result.correct_option)}</strong>
        {rng ? (
          <span className="rv-muted">
            {' '}
            (tirage {fmtNum(rng.draw)} {rng.draw < rng.threshold ? '<' : '≥'} {fmtNum(rng.threshold)})
          </span>
        ) : null}
      </p>
      {q.mode === 'population' && typeof q.measured_pct === 'number' && (
        <p className="rv-line pop-measure">
          Mesuré : <span className="big">{fmtNum(q.measured_pct)}{NBSP}%</span> (n{NBSP}= {fmtNum(q.n ?? 0)}
          {q.ci95_pct ? `, intervalle à 95 % [${fmtNum(q.ci95_pct[0])}${NBSP}; ${fmtNum(q.ci95_pct[1])}]` : ''}) · ±5 points acceptés
        </p>
      )}

      {rows.length > 0 && <EvRows rows={rows} mine={timeout ? null : answer} labelOf={label} />}
      {rows.length === 0 && q.mode === 'population' && <p className="rv-muted">{typeof q.ev_note === 'string' ? q.ev_note : 'Pas de table d’EV pour un drill population.'}</p>}

      <dl className="rv-kv">
        {source && (
          <>
            <dt>Source</dt>
            <dd>{source}</dd>
          </>
        )}
        {(vt || q.hypothesis) && (
          <>
            <dt>Adversaire</dt>
            <dd>
              {vt}
              {vt && q.hypothesis ? ' — ' : ''}
              {q.hypothesis}
            </dd>
          </>
        )}
        {typeof q.ev_note === 'string' && q.ev_note && q.mode !== 'population' && !compact && (
          <>
            <dt>Note EV</dt>
            <dd>{q.ev_note}</dd>
          </>
        )}
        {typeof q.guardrail === 'string' && q.guardrail && (
          <>
            <dt>Garde-fou</dt>
            <dd>
              <span className="rv-badge warn">{q.guardrail}</span>
              {typeof q.r3_range === 'string' ? <span className="rv-muted"> grille : {q.r3_range}</span> : null}
            </dd>
          </>
        )}
        {typeof q.open_range === 'string' && !compact && (
          <>
            <dt>Liste d'ouverture</dt>
            <dd style={{ fontFamily: 'var(--mono, monospace)', fontSize: '0.76rem' }}>{q.open_range}</dd>
          </>
        )}
        {typeof q.attribution === 'string' && (
          <>
            <dt>Attribution</dt>
            <dd>{q.attribution}</dd>
          </>
        )}
        <dt>Prochaine révision</dt>
        <dd>
          {result.next_due ? fmtDate(result.next_due) : '—'}
          {result.interval_days !== null ? ` (dans ${fmtNum(result.interval_days)} jour${result.interval_days > 1 ? 's' : ''})` : ''}
        </dd>
        {item.node_key && !compact && (
          <>
            <dt>Nœud</dt>
            <dd>{nodeKeyFr(item.node_key)}</dd>
          </>
        )}
      </dl>

      {q.explanation && (
        <details className="rv-explain">
          <summary>Voir l'explication complète</summary>
          <p className="rv-text">{q.explanation}</p>
        </details>
      )}
      {q.hand_id && (
        <p className="rv-muted" style={{ marginTop: 6 }}>
          <Link to={`/main/${q.hand_id}`}>Revoir cette main dans le replayer →</Link>
        </p>
      )}
      {!compact && result.after_question && <AfterBlock a={result.after_question} />}
      {(onNext || children) && (
        <div className="rv-actions">
          {onNext && (
            <button type="button" className="rv-next" onClick={onNext} autoFocus>
              {nextLabel ?? 'Suivant'} <span className="kbd">Entrée</span>
            </button>
          )}
          {children}
        </div>
      )}
    </div>
  )
}

/** Après un drill équilibre : « comment ce type d'adversaire jouerait-il ? » (pas noté, texte de l'API). */
function AfterBlock({ a }: { a: AfterQuestion }) {
  const [choice, setChoice] = useState<string | null>(null)
  return (
    <div className="rv-after">
      <strong>Et maintenant :</strong> {a.text}
      <div className="choices">
        {a.choices.map((c) => (
          <button key={c} type="button" className={choice === c ? 'chosen' : ''} onClick={() => setChoice(c)}>
            {c}
          </button>
        ))}
      </div>
      {choice && (
        <div style={{ fontSize: '0.82rem' }}>
          <p style={{ margin: '4px 0' }}>
            <strong>Repère :</strong> {a.expected_fr}
          </p>
          <p style={{ margin: '4px 0' }}>{a.hint_fr}</p>
          <p className="rv-muted" style={{ margin: '4px 0' }}>
            Source : {a.source}. Pas noté : sert au transfert vers les vraies mains{a.villain_type ? ` (adversaire ${VILLAIN_FR[a.villain_type] ?? a.villain_type})` : ''}.
          </p>
        </div>
      )}
    </div>
  )
}

