import { useEffect, useMemo, useRef } from 'react'
import type { TrainerAnswer } from '../../api'
import type { TrainerItemT } from '../../apiTable'
import { fmtNum, fmtStake, NBSP } from '../../format'
import { POSITION_FR } from '../../trainerText'

/** Phrase de la question d'un drill population, construite depuis les champs structurés (gabarit, pas de génération). */
export function populationQuestion(q: TrainerItemT['question']): { setup: string; ask: string; what: string } {
  const metric = String(q.metric ?? 'fold_to_bet')
  const [base, size] = metric.split('@') as [string, string | undefined]
  const players = q.players ?? null
  const pos = q.position ? (POSITION_FR[q.position] ?? q.position) : null
  const street = q.street && q.street !== 'preflop' ? ({ flop: 'au flop', turn: 'au turn', river: 'à la river' } as Record<string, string>)[q.street] ?? q.street : 'préflop'
  const where = [pos ? `en ${pos.replace('bouton', 'position de bouton')}` : null, players === 2 ? 'en tête-à-tête' : players === 3 ? 'à 3 joueurs' : null].filter(Boolean).join(', ')
  const sizeFr = size === '<45' ? 'petit (moins de 45 % du pot)' : size === '45–80' ? 'moyen (45 à 80 % du pot)' : size === '80–120' || size === '>80' ? 'gros (plus de 80 % du pot)' : size === '>120' ? 'plus que le pot' : ''
  const who = players === 3 ? 'les adversaires' : "l'adversaire"
  switch (base) {
    case 'fold_to_minraise':
      return { setup: `Tu relances à 2 BB ${where}.`, ask: `Sur 100 fois, combien de fois tout le monde se couche ?`, what: 'ta relance ramasse les blindes' }
    case 'fold_to_open_raise':
      return { setup: `Tu ouvres par une relance ${where}.`, ask: `Sur 100 fois, combien de fois tout le monde se couche ?`, what: 'ta relance ramasse les blindes' }
    case 'fold_to_shove':
      return { setup: `Tu fais tapis ${where}.`, ask: `Sur 100 fois, combien de fois personne ne paie ?`, what: 'ton tapis passe sans être payé' }
    case 'call_shove_rate':
      return { setup: `Tu fais tapis ${where}.`, ask: `Sur 100 fois, combien de fois on te paie ?`, what: 'ton tapis est payé' }
    case 'fold_to_shove_over_limp':
      return { setup: `Un adversaire limpe, tu fais tapis par-dessus (${where}).`, ask: `Sur 100 fois, combien de fois le limpeur se couche ?`, what: 'le limpeur abandonne son limp' }
    case 'fold_to_iso':
      return { setup: `Un adversaire limpe, tu iso-relances (${where}).`, ask: `Sur 100 fois, combien de fois le limpeur se couche ?`, what: "le limpeur abandonne face à l'iso" }
    case 'fold_to_cbet':
      return { setup: `Tu as relancé préflop et tu mises ${street}${sizeFr ? `, ${sizeFr}` : ''} (c-bet).`, ask: `Sur 100 fois, combien de fois ${who} se couche${players === 3 ? 'nt' : ''} ?`, what: 'ton c-bet prend le pot' }
    case 'fold_to_raise':
      return { setup: `Face à une mise ${street}, tu relances${sizeFr ? ` (${sizeFr})` : ''}.`, ask: `Sur 100 fois, combien de fois ${who} se couche ?`, what: 'ta relance prend le pot' }
    case 'fold_to_bet':
    default:
      return { setup: `Tu mises ${street}${sizeFr ? `, ${sizeFr}` : ''} (${where || 'tête-à-tête'}).`, ask: `Sur 100 fois, combien de fois ${who} se couche${players === 3 ? 'nt' : ''} ?`, what: 'ta mise prend le pot' }
  }
}

export interface PopulationQuizProps {
  item: TrainerItemT
  chosen: string | null
  result: TrainerAnswer | null
  active: boolean
  onChoose: (pct: string) => void
  seconds?: number | null
  left?: number
}

/**
 * Quiz population : une phrase claire, trois pourcentages en gros boutons (touches 1 2 3), puis la valeur mesurée
 * sur une jauge avec son intervalle à 95 % et l'effectif. Pas de table, pas d'EV : c'est une question de connaissance.
 */
export function PopulationQuiz({ item, chosen, result, active, onChoose, seconds, left }: PopulationQuizProps) {
  const q = item.question
  const text = useMemo(() => populationQuestion(q), [q])
  const opts = q.options.map((o) => (typeof o === 'string' ? o : o.id))
  const askedAt = useRef(Date.now())
  useEffect(() => {
    askedAt.current = Date.now()
  }, [item.id])
  useEffect(() => {
    if (!active) return
    function onKey(e: KeyboardEvent) {
      if (e.altKey || e.ctrlKey || e.metaKey) return
      if (/^[1-9]$/.test(e.key)) {
        const o = opts[Number(e.key) - 1]
        if (o) {
          e.preventDefault()
          onChoose(o)
        }
      }
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [active, opts, onChoose])

  const measured = typeof q.measured_pct === 'number' ? q.measured_pct : null
  const ci = q.ci95_pct ?? null
  const vt = ({ all: 'tous types confondus', rec: 'récréatifs', reg: 'regs', unknown: 'inconnus' } as Record<string, string>)[q.villain_type ?? 'all'] ?? q.villain_type
  const ctx = [q.stake ? `cave ${fmtStake(q.stake)}` : null, q.depth_band && q.depth_band !== 'all' ? `tapis ${q.depth_band}${NBSP}BB` : 'tous tapis', vt ? `adversaires ${vt}` : null, typeof q.n === 'number' ? `n${NBSP}=${NBSP}${fmtNum(q.n)}` : null]
    .filter(Boolean)
    .join(' · ')
  const chosenNum = chosen !== null ? Number(chosen) : null
  return (
    <section className="pq" aria-label="quiz population">
      <div className="pq-kicker">
        <span className="pq-pill">Quiz population</span>
        <span>{ctx}</span>
        {seconds && active && typeof left === 'number' ? <span className={`pq-timer${left <= 3 ? ' urgent' : ''}`}>{Math.ceil(left)}{NBSP}s</span> : null}
      </div>
      <p className="pq-setup">{text.setup}</p>
      <h3 className="pq-ask">{text.ask}</h3>
      <div className="pq-choices">
        {opts.map((o, i) => {
          const n = Number(o)
          const isMine = chosen === o
          const isRight = result ? Math.abs(n - (measured ?? n)) <= 5 : false
          return (
            <button key={o} type="button" className={`pq-choice${isMine ? ' mine' : ''}${result && isRight ? ' right' : ''}${result && isMine && !result.correct ? ' wrong' : ''}`} disabled={!active} onClick={() => onChoose(o)}>
              <span className="pq-key">{i + 1}</span>
              {fmtNum(n)}
              {NBSP}%
            </button>
          )
        })}
      </div>
      {result && measured !== null && (
        <div className={`pq-result ${result.correct ? 'good' : 'bad'}`} role="status">
          <p className="pq-verdict">
            <b>{result.correct ? 'Oui' : 'Non'}</b> — mesuré : <b className="pq-measured">{fmtNum(measured)}{NBSP}%</b>
            {ci ? (
              <span className="pq-muted">
                {' '}
                (entre {fmtNum(ci[0])} et {fmtNum(ci[1])}{NBSP}% à 95{NBSP}%, n{NBSP}={NBSP}{fmtNum(q.n ?? 0)})
              </span>
            ) : null}
          </p>
          <div className="pq-gauge" aria-label={`mesuré ${fmtNum(measured)} %`}>
            {ci ? <span className="pq-ci" style={{ left: `${ci[0]}%`, width: `${Math.max(1, ci[1] - ci[0])}%` }} /> : null}
            <span className="pq-mark measured" style={{ left: `${measured}%` }} />
            {chosenNum !== null && !Number.isNaN(chosenNum) ? <span className="pq-mark mine" style={{ left: `${chosenNum}%` }} /> : null}
            <span className="pq-tick" style={{ left: '0%' }}>
              0
            </span>
            <span className="pq-tick" style={{ left: '50%' }}>
              50
            </span>
            <span className="pq-tick" style={{ left: '100%' }}>
              100
            </span>
          </div>
          <p className="pq-why">
            Concrètement : {text.what} <b>{fmtNum(Math.round(measured))} fois sur 100</b> contre ces adversaires. Une réponse à ±5 points est acceptée.
          </p>
        </div>
      )}
    </section>
  )
}
