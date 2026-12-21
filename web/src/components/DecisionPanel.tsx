import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { EvRow, Spot, VillainLabel } from '../api'
import { fmtNum, fmtPct, fmtSigned, NBSP } from '../format'
import { cleanSublabels, evidenceFr, FACING_FR, handIdx, optionFr, realEvidence, STREET_FR, sublabelFr, verdictFr, VILLAIN_TYPE_FR } from '../decisionText'
import { KEY_LABEL, optionForKey, type AnswerKey, type AnswerResult } from '../preDecision'
import { Badge, Fold, Kpi, Term } from './ui'

export interface TrainState {
  kind: 'manual' | 'borderline'
  status: 'busy' | 'ok' | 'err'
  msg: string
}

interface Props {
  spot: Spot | null
  label?: VillainLabel | null
  index?: { k: number; n: number }
  /** `reveal` : verdict visible ; `ask` : pré-décision, question posée ; `answered` : réponse donnée, verdict révélé. */
  mode: 'reveal' | 'ask' | 'answered'
  answer?: AnswerResult | null
  onAnswer?: (key: AnswerKey) => void
  onSkip?: () => void
  preMode: boolean
  onTogglePre: () => void
  onTrain?: (kind: 'manual' | 'borderline') => void
  trainState?: TrainState | null
  note?: string | null
}

/**
 * Encart « explication à chaque décision ». Tout le texte vient de l'API (gabarits sans IA) ou de tables fixes.
 * Verdict en badge, trois chiffres clés (EV prise, EV meilleure, écart), table d'EV compacte, explication repliée.
 */
export function DecisionPanel({ spot, label, index, mode, answer, onAnswer, onSkip, preMode, onTogglePre, onTrain, trainState, note }: Props) {
  const v = spot?.verdict ?? null
  const vf = verdictFr(v?.verdict)
  return (
    <div className="decision">
      <div className="decision-head">
        <h3>{spot ? `Décision${index ? ` ${index.k}/${index.n}` : ''} · ${STREET_FR[spot.street] ?? spot.street}` : 'Explication de la décision'}</h3>
        {spot && mode !== 'ask' && <span className={vf.cls}>{vf.label}</span>}
        {spot && mode === 'ask' && <span className="badge badge-accent">à toi de jouer</span>}
      </div>

      {!spot && <p className="muted small">{note ?? "Aucune décision du héros à cette étape : avance jusqu'à une action du héros pour voir son verdict."}</p>}

      {spot && <Situation spot={spot} />}

      {spot && mode === 'ask' && <AskBlock spot={spot} onAnswer={onAnswer} onSkip={onSkip} />}

      {spot && mode === 'answered' && answer && (
        <div className={`answer ${answer.lost_bb < 0.05 ? 'answer-good' : answer.lost_bb < 0.5 ? 'answer-ok' : 'answer-bad'}`}>
          <strong>Ta réponse : {optionFr(answer.option)}</strong> (EV {fmtSigned(answer.ev_bb, 2)}
          {NBSP}BB) · meilleure option : {optionFr(answer.best_option)} (EV {fmtSigned(answer.ev_best_bb, 2)}
          {NBSP}BB) ·{' '}
          <strong>
            EV perdue : {fmtNum(answer.lost_bb, 2)}
            {NBSP}BB
          </strong>
        </div>
      )}

      {spot && mode !== 'ask' && (
        <>
          {v ? <VerdictBlock spot={spot} /> : <p className="muted small">Décision non évaluée (pas de verdict pour ce spot).</p>}
          {spot.ev_table.length > 0 && <EvTables spot={spot} />}
          {v?.explanation_text && (
            <Fold summary="Explication complète (gabarit rempli de chiffres calculés)">
              <p className="explanation">{v.explanation_text}</p>
            </Fold>
          )}
        </>
      )}

      {spot && mode !== 'ask' && spot.villain && <VillainBlock name={spot.villain} stackBb={spot.villain_stack_bb} label={label ?? null} shown={spot.villain_shown} />}

      <div className="decision-actions">
        <button type="button" className="btn btn-small" disabled={!spot || !onTrain || trainState?.status === 'busy'} onClick={() => onTrain?.('manual')} title="Créer un item d'entraînement à partir de ce spot">
          Ajouter à l'entraînement
        </button>
        <button type="button" className="btn btn-small" disabled={!spot || !onTrain || trainState?.status === 'busy'} onClick={() => onTrain?.('borderline')} title="Marquer ce spot comme cas limite (item d'entraînement « borderline »)">
          Cas limite
        </button>
        <button type="button" className={`btn btn-small${preMode ? ' btn-primary' : ''}`} onClick={onTogglePre} title="La main s'arrête avant chaque décision du joueur ; réponse au clavier F / C / R / A">
          {preMode ? 'Mode pré-décision : activé' : 'Mode pré-décision'}
        </button>
      </div>
      {trainState && (
        <p className={`small ${trainState.status === 'err' ? 'loss' : trainState.status === 'ok' ? 'gain' : 'muted'}`} role="status">
          {trainState.msg}
        </p>
      )}
    </div>
  )
}

function Situation({ spot }: { spot: Spot }) {
  const facing = FACING_FR[spot.facing] ?? spot.facing
  return (
    <p className="decision-situation">
      {spot.hero_position} {spot.heads_up ? 'en tête-à-tête' : 'à 3'}, {facing}
      {spot.facing_size_band ? ` (${spot.facing_size_band === 'all-in' ? 'à tapis' : `${spot.facing_size_band} % du pot`})` : ''} · pot {fmtNum(spot.pot_bb, 1)}
      {NBSP}BB
      {spot.to_call_bb > 0 ? ` · à payer ${fmtNum(spot.to_call_bb, 1)}${NBSP}BB` : ''} · <Term k="tapis effectif" /> {fmtNum(spot.eff_stack_bb, 1)}
      {NBSP}BB ({spot.depth_band}) · main : {spot.hero_hand_class}
      {spot.spr !== null && spot.spr !== undefined ? (
        <>
          {' '}
          · <Term k="SPR" /> {fmtNum(spot.spr, 1)}
        </>
      ) : null}
    </p>
  )
}

function VerdictBlock({ spot }: { spot: Spot }) {
  const v = spot.verdict!
  const taken = v.slots.taken ?? spot.action_taken
  const evTaken = v.slots.ev_taken_bb
  const evBest = v.slots.ev_best_bb
  const rules = (v.rule_ids ?? '').split(',').map((r) => r.trim()).filter(Boolean)
  const isBest = taken === v.best_option || Math.abs(v.delta_ev_bb) < 0.005
  const ev = (x: number | null | undefined) => (x === undefined || x === null ? '—' : `${fmtSigned(x, 2)}${NBSP}BB`)
  return (
    <div className="verdict">
      <div className="decision-keys">
        <div className="decision-key">
          <Kpi label="Tu as joué" value={optionFr(taken)} sub={`EV ${ev(evTaken)}`} />
        </div>
        <div className="decision-key">
          <Kpi label={isBest ? "C'était la meilleure option" : 'Meilleure option'} value={optionFr(v.best_option)} sub={`EV ${ev(evBest)}`} tone={isBest ? 'gain' : undefined} />
        </div>
        <div className="decision-key">
          <Kpi
            label="Écart"
            value={isBest ? '0' : `−${fmtNum(v.delta_ev_bb, 2)}`}
            sub={v.cost_vs_actual_chips !== null && v.cost_vs_actual_chips !== undefined ? `BB · vraie main adverse : ${fmtSigned(v.cost_vs_actual_chips, 1)} BB` : 'BB'}
            tone={isBest ? 'gain' : v.delta_ev_bb > 0.5 ? 'loss' : 'muted'}
          />
        </div>
      </div>
      <div className="verdict-meta small">
        <span>
          Hypothèse : adversaire <strong>{VILLAIN_TYPE_FR[v.villain_type_used ?? 'unknown'] ?? v.villain_type_used}</strong>
        </span>
        <span>· confiance {v.confidence}</span>
        {typeof v.slots.n_pop === 'number' && (
          <span>
            · n{NBSP}= {fmtNum(v.slots.n_pop)} <Badge n={v.slots.n_pop} label="occasions de population" />
          </span>
        )}
        {v.alt_best_equilibrium && (
          <span>
            · sous l'équilibre : {optionFr(v.alt_best_equilibrium)}
            {v.alt_ev_equilibrium_bb !== null ? ` (${fmtSigned(v.alt_ev_equilibrium_bb, 2)}${NBSP}BB)` : ''}
          </span>
        )}
        {rules.map((r) => (
          <span key={r} className="badge badge-accent" title="règle du joueur concernée (3.5)">
            {r}
          </span>
        ))}
      </div>
      {v.slots.guardrail && (
        <div className="notice notice-warn small">
          <strong>Garde-fou {v.slots.guardrail}</strong>
          {v.slots.guardrail_text ? ` : ${v.slots.guardrail_text}` : ''} — s'applique quand les données manquent (n &lt; 30) ou que l'adversaire est inconnu.
        </div>
      )}
      {v.slots.notes && v.slots.notes.length > 0 && (
        <Fold plain summary={<span className="tiny">{fmtNum(v.slots.notes.length)} note(s)</span>}>
          <ul className="plain-list small muted">
            {v.slots.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </Fold>
      )}
    </div>
  )
}

function EvTables({ spot }: { spot: Spot }) {
  const [tab, setTab] = useState<'population' | 'equilibrium'>('population')
  const rows = tab === 'population' ? spot.ev_table : spot.ev_table_equilibrium
  const taken = spot.verdict?.slots.taken ?? spot.action_taken
  const vt = spot.verdict?.villain_type_used ?? 'unknown'
  return (
    <div className="evtables">
      <div className="tabs" role="tablist">
        <button type="button" role="tab" aria-selected={tab === 'population'} className={`tab${tab === 'population' ? ' active' : ''}`} onClick={() => setTab('population')}>
          Contre la population ({VILLAIN_TYPE_FR[vt]?.split(' ')[0] ?? vt})
        </button>
        <button type="button" role="tab" aria-selected={tab === 'equilibrium'} className={`tab${tab === 'equilibrium' ? ' active' : ''}`} onClick={() => setTab('equilibrium')} disabled={spot.ev_table_equilibrium.length === 0}>
          Sous l'équilibre
        </button>
      </div>
      {rows.length === 0 ? <p className="muted small">Pas d'évaluation sous cette hypothèse.</p> : <EvTable rows={rows} taken={taken} />}
      <p className="tiny muted">
        EV en BB ; <Term k="équité" /> si payé ; folds obtenus (<Term k="fold equity" />) observés / nécessaires ; n = <Term k="occasion">occasions</Term> de population ; prior = poids de la connaissance a priori.
      </p>
    </div>
  )
}

function EvTable({ rows, taken }: { rows: EvRow[]; taken: string }) {
  const best = rows.reduce((a, b) => (b.ev_bb > a.ev_bb ? b : a))
  return (
    <div className="table-wrap">
      <table className="table table-compact table-ev">
        <thead>
          <tr>
            <th>Option</th>
            <th className="num">EV (BB)</th>
            <th className="num">Équité</th>
            <th className="num" title="folds obtenus (observés) / folds nécessaires">
              Folds obt. / néc.
            </th>
            <th className="num">n</th>
            <th className="num">Prior</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const isTaken = r.option === taken
            const src = typeof r.detail.source === 'string' ? r.detail.source : ''
            const size = typeof r.detail.size_bb === 'number' ? ` ${fmtNum(r.detail.size_bb, 1)} BB` : ''
            return (
              <tr key={r.option} className={isTaken ? 'row-taken' : ''} title={src || undefined}>
                <td>
                  {optionFr(r.option)}
                  {size && <span className="muted small">{size}</span>}
                  {r === best && (
                    <span className="badge badge-gain" style={{ marginLeft: 6 }}>
                      meilleure
                    </span>
                  )}
                  {isTaken && (
                    <span className="badge badge-accent" style={{ marginLeft: 6 }}>
                      jouée
                    </span>
                  )}
                </td>
                <td className={`num ${r.ev_bb > 0 ? 'gain' : r.ev_bb < 0 ? 'loss' : ''}`}>{fmtSigned(r.ev_bb, 2)}</td>
                <td className="num">{r.equity !== null ? fmtPct(r.equity) : '—'}</td>
                <td className="num">
                  {r.fold_equity_observed !== null || r.fold_equity_needed !== null
                    ? `${r.fold_equity_observed !== null ? fmtPct(r.fold_equity_observed) : '—'} / ${r.fold_equity_needed !== null ? fmtPct(r.fold_equity_needed) : '—'}`
                    : '—'}
                </td>
                <td className="num">{r.n_pop !== null ? fmtNum(r.n_pop) : '—'}</td>
                <td className="num">{r.prior_weight !== null ? fmtPct(r.prior_weight) : '—'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function VillainBlock({ name, stackBb, label, shown }: { name: string; stackBb: number | null; label: VillainLabel | null; shown: string | null }) {
  const subs = label ? cleanSublabels(label.sublabels) : []
  const ev = realEvidence(label?.evidence).slice(0, 3)
  return (
    <div className="villain">
      <h4>
        Adversaire : {name}
        {stackBb !== null ? ` (${fmtNum(stackBb, 1)}${NBSP}BB)` : ''}
        {shown ? <span className="muted small"> · a montré {shown}</span> : null}
      </h4>
      {!label ? (
        <p className="muted small">Pas d'étiquette pour ce joueur dans cette partie : traité comme inconnu (récréatif sous 10 €).</p>
      ) : (
        <>
          <p className="small">
            <span className={`badge ${label.label === 'reg' ? 'badge-accent' : label.label === 'rec' ? 'badge-gain' : 'badge-weak'}`}>{VILLAIN_TYPE_FR[label.label] ?? label.label}</span>{' '}
            {subs.length > 0 && <span>{subs.map(sublabelFr).join(' · ')}</span>}
            <span className="muted"> · confiance du classement {fmtPct(label.confidence)}</span>
          </p>
          {ev.length > 0 && (
            <Fold plain summary={<span className="tiny">{fmtNum(ev.length)} preuve(s) de typage</span>}>
              <ul className="plain-list small">
                {ev.map((e, i) => (
                  <li key={i}>
                    {evidenceFr(e)}{' '}
                    {e.hand_id && (
                      <Link to={`/main/${e.hand_id}`} className="muted">
                        (main {handIdx(e.hand_id)}
                        {e.street ? `, ${STREET_FR[e.street] ?? e.street}` : ''})
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </Fold>
          )}
        </>
      )}
    </div>
  )
}

function AskBlock({ spot, onAnswer, onSkip }: { spot: Spot; onAnswer?: (k: AnswerKey) => void; onSkip?: () => void }) {
  const keys: AnswerKey[] = ['F', 'C', 'R', 'A']
  return (
    <div className="ask">
      <p>
        <strong>Que fais-tu ?</strong> Au clavier ou avec les boutons ; le verdict et l'EV perdue s'affichent ensuite.
      </p>
      <div className="ask-keys">
        {keys.map((k) => {
          const row = optionForKey(spot, k)
          return (
            <button key={k} type="button" className="btn ask-key" disabled={!row} onClick={() => onAnswer?.(k)} title={row ? optionFr(row.option) : 'option indisponible dans ce spot'}>
              <span className="kbd">{k}</span> {row ? optionFr(row.option) : `${KEY_LABEL[k]} (indisponible)`}
            </button>
          )
        })}
      </div>
      <button type="button" className="btn btn-small" onClick={onSkip}>
        Passer cette décision (Échap)
      </button>
    </div>
  )
}
