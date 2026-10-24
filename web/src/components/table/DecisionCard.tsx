import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Spot, VillainLabel } from '../../api'
import { fmtNum, fmtPct, fmtSigned, NBSP } from '../../format'
import { cleanSublabels, evidenceFr, FACING_FR, handIdx, optionFr, realEvidence, STREET_FR, sublabelFr, verdictFr, VILLAIN_TYPE_FR } from '../../decisionText'
import type { TableOption } from '../../tableTypes'
import { EvRows } from './EvRows'
import { optionLabelFr } from './replay'

export interface LocalAnswer {
  option: string
  ev_bb: number
  best_option: string
  ev_best_bb: number
  lost_bb: number
  /** Correspondance d'une taille libre vers l'option évaluée (« mise de 50 % classée comme ⅔ pot ») et action jouée. */
  note?: string
  played?: string
}

export interface TrainState {
  kind: 'manual' | 'borderline'
  status: 'busy' | 'ok' | 'err'
  msg: string
}

export interface DecisionCardProps {
  spot: Spot
  label: VillainLabel | null
  index: { k: number; n: number }
  /** Réponse donnée en pré-décision (verdict local, hypothèse population). */
  answer?: LocalAnswer | null
  options?: TableOption[]
  onTrain?: (kind: 'manual' | 'borderline') => void
  trainState?: TrainState | null
  preMode: boolean
  onTogglePre: () => void
}

const VERDICT_TONE: Record<string, string> = { mistake: 'bad', missed_value: 'mid', good: 'good', strong: 'good', borderline: 'mid', neutral: 'none', error: 'none' }

/**
 * Carte de décision du replayer : verdict, action jouée vs meilleure option avec EV, garde-fou, table d'EV compacte,
 * explication dépliable (fermée), étiquette de l'adversaire avec 2–3 preuves, boutons d'entraînement.
 */
export function DecisionCard({ spot, label, index, answer, options, onTrain, trainState, preMode, onTogglePre }: DecisionCardProps) {
  const [hyp, setHyp] = useState<'population' | 'equilibrium'>('population')
  const v = spot.verdict
  const vf = verdictFr(v?.verdict)
  const tone = answer ? (answer.lost_bb < 0.05 ? 'good' : answer.lost_bb < 0.5 ? 'mid' : 'bad') : VERDICT_TONE[v?.verdict ?? 'neutral'] ?? 'none'
  const labelOf = (id: string) => {
    const o = options?.find((x) => x.id === id)
    return o ? optionLabelFr(o) : optionFr(id)
  }
  const taken = v?.slots.taken ?? spot.action_taken
  const evTaken = v?.slots.ev_taken_bb
  const evBest = v?.slots.ev_best_bb
  const isBest = v ? taken === v.best_option || Math.abs(v.delta_ev_bb) < 0.005 : false
  const rules = (v?.rule_ids ?? '').split(',').map((r) => r.trim()).filter(Boolean)
  const rows = hyp === 'population' ? spot.ev_table : spot.ev_table_equilibrium
  const subs = label ? cleanSublabels(label.sublabels) : []
  const proofs = realEvidence(label?.evidence).slice(0, 3)
  const facing = FACING_FR[spot.facing] ?? spot.facing

  return (
    <div className="rv" aria-label="décision du héros">
      <div className={`rv-verdict ${tone}`}>
        <span className="big">
          {answer ? (answer.lost_bb < 0.05 ? 'Bonne décision' : answer.lost_bb < 0.5 ? 'Presque' : 'Erreur') : vf.label.charAt(0).toUpperCase() + vf.label.slice(1)}
        </span>
        {answer ? (
          <span className="ev-lost">
            EV perdue : {fmtNum(answer.lost_bb, 2)}
            {NBSP}BB
          </span>
        ) : v && !isBest ? (
          <span className="ev-lost">
            écart : {fmtNum(v.delta_ev_bb, 2)}
            {NBSP}BB
          </span>
        ) : null}
        <span className="rv-muted">
          décision {index.k}/{index.n} · {STREET_FR[spot.street] ?? spot.street} · {facing}
          {spot.to_call_bb > 0 ? ` · à payer ${fmtNum(spot.to_call_bb, 1)}${NBSP}BB` : ''} · tapis eff. {fmtNum(spot.eff_stack_bb, 1)}
          {NBSP}BB ({spot.depth_band})
        </span>
      </div>

      {answer && (
        <p className="rv-line">
          Ta réponse : <strong className="mine">{answer.played ?? labelOf(answer.option)}</strong>{answer.note ? <span className="rv-muted"> ({answer.note})</span> : null} (EV {fmtSigned(answer.ev_bb, 2)}{NBSP}BB) · meilleure : <strong className="best">{labelOf(answer.best_option)}</strong> (EV{' '}
          {fmtSigned(answer.ev_best_bb, 2)}{NBSP}BB)
        </p>
      )}
      {v ? (
        <p className="rv-line">
          Tu as joué <strong className={isBest ? 'best' : 'mine'}>{labelOf(taken)}</strong>
          {typeof evTaken === 'number' ? ` (EV ${fmtSigned(evTaken, 2)}${NBSP}BB)` : ''}
          {isBest ? (
            ' — c’était la meilleure option.'
          ) : (
            <>
              {' '}
              · meilleure : <strong className="best">{labelOf(v.best_option)}</strong>
              {typeof evBest === 'number' ? ` (EV ${fmtSigned(evBest, 2)}${NBSP}BB)` : ''}
            </>
          )}
          {v.cost_vs_actual_chips !== null && v.cost_vs_actual_chips !== undefined ? <span className="rv-muted"> · contre la vraie main adverse : {fmtSigned(v.cost_vs_actual_chips, 1)}{NBSP}BB</span> : null}
        </p>
      ) : (
        <p className="rv-muted">Décision non évaluée (pas de verdict pour ce spot).</p>
      )}
      {v && (
        <p className="rv-line rv-muted">
          Hypothèse : adversaire <strong>{VILLAIN_TYPE_FR[v.villain_type_used ?? 'unknown'] ?? v.villain_type_used}</strong> · confiance {v.confidence}
          {typeof v.slots.n_pop === 'number' ? ` · n${NBSP}= ${fmtNum(v.slots.n_pop)}${v.slots.n_pop < 30 ? ' (peu fiable)' : v.slots.n_pop < 100 ? ' (tendance)' : ' (fiable)'}` : ''}
          {v.alt_best_equilibrium ? ` · sous l'équilibre : ${labelOf(v.alt_best_equilibrium)}${v.alt_ev_equilibrium_bb !== null ? ` (${fmtSigned(v.alt_ev_equilibrium_bb, 2)}${NBSP}BB)` : ''}` : ''}
          {rules.map((r) => (
            <span key={r} className="rv-badge accent" title="règle du joueur concernée (3.5)">
              {r}
            </span>
          ))}
        </p>
      )}
      {v?.slots.guardrail && (
        <div className="rv-guard">
          <strong>Garde-fou {v.slots.guardrail}</strong>
          {v.slots.guardrail_text ? ` : ${v.slots.guardrail_text}` : ''} — s'applique quand les données manquent (n &lt; 30) ou que l'adversaire est inconnu.
        </div>
      )}

      {spot.ev_table.length > 0 && (
        <>
          <div className="rv-actions" style={{ marginTop: 4, gap: 4 }}>
            <button type="button" className={`rv-small-btn${hyp === 'population' ? ' active' : ''}`} onClick={() => setHyp('population')}>
              Contre la population
            </button>
            <button type="button" className={`rv-small-btn${hyp === 'equilibrium' ? ' active' : ''}`} onClick={() => setHyp('equilibrium')} disabled={spot.ev_table_equilibrium.length === 0}>
              Sous l'équilibre
            </button>
          </div>
          {rows.length ? <EvRows rows={rows} mine={answer ? answer.option : taken} labelOf={labelOf} /> : <p className="rv-muted">Pas d'évaluation sous cette hypothèse.</p>}
        </>
      )}

      {v?.explanation_text && (
        <details className="rv-explain">
          <summary>Voir l'explication complète</summary>
          <p className="rv-text">{v.explanation_text}</p>
        </details>
      )}

      {spot.villain && (
        <div style={{ marginTop: 8 }}>
          <strong>
            Adversaire : {spot.villain}
            {spot.villain_stack_bb !== null ? ` (${fmtNum(spot.villain_stack_bb, 1)}${NBSP}BB)` : ''}
          </strong>
          {spot.villain_shown ? <span className="rv-muted"> · a montré {spot.villain_shown}</span> : null}
          {!label ? (
            <p className="rv-muted" style={{ margin: '2px 0' }}>
              Pas d'étiquette pour ce joueur dans cette partie : traité comme inconnu (récréatif sous 10 €).
            </p>
          ) : (
            <>
              <p style={{ margin: '2px 0', fontSize: '0.82rem' }}>
                <span className={`rv-badge ${label.label === 'reg' ? 'accent' : label.label === 'rec' ? 'good' : ''}`} style={{ marginLeft: 0 }}>
                  {VILLAIN_TYPE_FR[label.label] ?? label.label}
                </span>{' '}
                {subs.length > 0 ? subs.map(sublabelFr).join(' · ') : ''}
                <span className="rv-muted"> · confiance du classement {fmtPct(label.confidence)}</span>
              </p>
              {proofs.length > 0 && (
                <ul className="rv-proofs">
                  {proofs.map((e, i) => (
                    <li key={i}>
                      {evidenceFr(e)}{' '}
                      {e.hand_id && (
                        <Link to={`/main/${e.hand_id}`} className="rv-muted">
                          (main {handIdx(e.hand_id)}
                          {e.street ? `, ${STREET_FR[e.street] ?? e.street}` : ''})
                        </Link>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      )}

      <div className="rv-actions">
        <button type="button" className="rv-small-btn" disabled={!onTrain || trainState?.status === 'busy'} onClick={() => onTrain?.('manual')} title="Créer un item d'entraînement à partir de ce spot">
          Ajouter à l'entraînement
        </button>
        <button type="button" className="rv-small-btn" disabled={!onTrain || trainState?.status === 'busy'} onClick={() => onTrain?.('borderline')} title="Marquer ce spot comme cas limite">
          Cas limite
        </button>
        <button type="button" className={`rv-small-btn${preMode ? ' active' : ''}`} onClick={onTogglePre} title="La main s'arrête avant chaque décision du joueur ; réponse avec la barre d'action">
          {preMode ? 'Pré-décision : activée' : 'Mode pré-décision'}
        </button>
      </div>
      {trainState && (
        <p className={`rv-muted${trainState.status === 'err' ? ' loss' : ''}`} role="status" style={{ marginTop: 4 }}>
          {trainState.msg}
        </p>
      )}
    </div>
  )
}
