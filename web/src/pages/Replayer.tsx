import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, ApiError, type Action, type Decisions, type HandDetail, type LuckMethod, type Player, type Spot, type Street } from '../api'
import { useApi } from '../useApi'
import { fmtBB, fmtDateTime, fmtNum, fmtPct, fmtSigned, NBSP } from '../format'
import { BB, ErrorBox, Loading, Section, Signed, Term } from '../components/ui'
import { Board, HandCards } from '../components/Cards'
import { DecisionPanel, type TrainState } from '../components/DecisionPanel'
import { optionFr, STREET_FR as STREET_LC, verdictFr } from '../decisionText'
import { evaluateAnswer, loadPreMode, loadStats, resetStats, savePreMode, saveStats, type AnswerKey, type AnswerResult, type SessionStats } from '../preDecision'

type ViewStreet = Street | 'showdown'
interface Step {
  /** Index de la dernière action appliquée dans `h.actions`. */
  upto: number
  street: ViewStreet
  /** `ord` de l'action volontaire de cette étape (null pour l'étape des blindes et l'abattage). */
  ord: number | null
  hero: boolean
}

const STREET_FR: Record<ViewStreet, string> = { preflop: 'Préflop', flop: 'Flop', turn: 'Turn', river: 'River', showdown: 'Abattage' }
const POS_FR: Record<string, string> = { BTN: 'bouton', SB: 'petite blinde', BB: 'grosse blinde' }
const BOARD_COUNT: Record<ViewStreet, number> = { preflop: 0, flop: 3, turn: 4, river: 5, showdown: 5 }

function isPost(a: Action) {
  return a.type === 'post_sb' || a.type === 'post_bb' || a.type === 'post_ante'
}

/** Une étape par action volontaire ; les blindes forment la première étape ; l'abattage (ou la fin) la dernière. */
function buildSteps(h: HandDetail): Step[] {
  const acts = h.actions
  let lastPost = -1
  acts.forEach((a, i) => {
    if (isPost(a)) lastPost = i
  })
  const steps: Step[] = [{ upto: lastPost, street: 'preflop', ord: null, hero: false }]
  acts.forEach((a, i) => {
    if (!isPost(a)) steps.push({ upto: i, street: a.street, ord: a.ord, hero: a.player === h.hero })
  })
  if (h.went_to_showdown) steps.push({ upto: acts.length - 1, street: 'showdown', ord: null, hero: false })
  return steps
}

function committedBy(actions: Action[], upto: number): Map<string, number> {
  const m = new Map<string, number>()
  actions.forEach((a, i) => {
    if (i > upto) return
    m.set(a.player, (m.get(a.player) ?? 0) + a.amount)
  })
  return m
}

function actionText(a: Action, bb: number): string {
  const amt = (x: number) => fmtBB(x, bb, { decimals: x / bb >= 10 ? 1 : 2 })
  let s: string
  switch (a.type) {
    case 'post_sb':
      s = `mise la petite blinde ${amt(a.amount)}`
      break
    case 'post_bb':
      s = `mise la grosse blinde ${amt(a.amount)}`
      break
    case 'post_ante':
      s = `ante ${amt(a.amount)}`
      break
    case 'fold':
      s = 'se couche'
      break
    case 'check':
      s = 'check'
      break
    case 'call':
      s = `paie ${amt(a.amount)}`
      break
    case 'bet':
      s = `mise ${amt(a.amount)}`
      break
    case 'raise':
      s = `relance à ${amt(a.to_amount)}`
      break
  }
  return a.is_allin ? `${s} — à tapis` : s
}

export function ReplayerPage() {
  const { handId } = useParams()
  const d = useApi(() => api.hand(handId ?? ''), [handId])
  const dec = useApi(() => api.decisions(handId ?? ''), [handId])
  if (d.loading) return <Loading />
  if (d.error) return <ErrorBox error={d.error} retry={d.reload} />
  if (!d.data) return null
  return <Replayer key={d.data.id} h={d.data} decisions={dec.data} decisionsError={dec.error} decisionsLoading={dec.loading} reloadDecisions={dec.reload} />
}

function Replayer({ h, decisions, decisionsError, decisionsLoading, reloadDecisions }: { h: HandDetail; decisions: Decisions | null; decisionsError: ApiError | null; decisionsLoading: boolean; reloadDecisions: () => void }) {
  const steps = useMemo(() => buildSteps(h), [h])
  const spots = useMemo(() => decisions?.spots ?? [], [decisions])
  const spotByOrd = useMemo(() => new Map(spots.map((s) => [s.action_ord, s])), [spots])
  const labels = decisions?.villain_labels ?? {}
  const tour = useApi(() => api.tournament(h.tournament_id), [h.tournament_id])

  const [preMode, setPreMode] = useState<boolean>(() => loadPreMode())
  const [stats, setStats] = useState<SessionStats>(() => loadStats())
  const [cursor, setCursor] = useState(0)
  const [pending, setPending] = useState<Spot | null>(null)
  const [answers, setAnswers] = useState<Record<number, AnswerResult>>({})
  const [flash, setFlash] = useState<string | null>(null)
  const [train, setTrain] = useState<Record<number, TrainState>>({})

  const last = cursor >= steps.length - 1
  const step = steps[Math.min(cursor, steps.length - 1)]!
  const nextStep = steps[cursor + 1]

  // Étape affichée : en attente de réponse, on montre l'état d'avant l'action du héros, sur la rue de cette action.
  const view: Step = pending && nextStep ? { upto: step.upto, street: nextStep.street, ord: null, hero: true } : step

  const spotIndexOf = (s: Spot) => spots.findIndex((x) => x.id === s.id)
  const stepIndexForOrd = useCallback((ord: number) => steps.findIndex((s) => s.ord === ord), [steps])

  const forward = useCallback(() => {
    if (pending) return
    const nxt = steps[cursor + 1]
    if (!nxt) return
    const spot = nxt.ord !== null ? spotByOrd.get(nxt.ord) : undefined
    if (preMode && spot && !answers[spot.id]) {
      setPending(spot)
      return
    }
    setCursor(cursor + 1)
  }, [pending, steps, cursor, spotByOrd, preMode, answers])

  const back = useCallback(() => {
    if (pending) {
      setPending(null)
      return
    }
    setCursor((c) => Math.max(0, c - 1))
  }, [pending])

  const nextDecision = useCallback(() => {
    if (pending) return
    for (let i = cursor + 1; i < steps.length; i++) {
      const s = steps[i]!
      const spot = s.ord !== null ? spotByOrd.get(s.ord) : undefined
      if (spot) {
        if (preMode && !answers[spot.id]) {
          setCursor(i - 1)
          setPending(spot)
        } else setCursor(i)
        return
      }
    }
    setCursor(steps.length - 1)
  }, [pending, cursor, steps, spotByOrd, preMode, answers])

  const answer = useCallback(
    (key: AnswerKey) => {
      if (!pending) return
      const res = evaluateAnswer(pending, key)
      if (!res) {
        setFlash(`Option ${key} indisponible dans ce spot : choisis une autre touche.`)
        return
      }
      setFlash(null)
      setAnswers((a) => ({ ...a, [pending.id]: res }))
      const s: SessionStats = { decisions: stats.decisions + 1, lost_bb: stats.lost_bb + res.lost_bb, best: stats.best + (res.lost_bb < 0.005 ? 1 : 0) }
      setStats(s)
      saveStats(s)
      setPending(null)
      setCursor((c) => c + 1)
    },
    [pending, stats],
  )

  const skip = useCallback(() => {
    if (!pending) return
    setPending(null)
    setCursor((c) => c + 1)
  }, [pending])

  const togglePre = () => {
    const v = !preMode
    setPreMode(v)
    savePreMode(v)
    setPending(null)
    if (v) setCursor(0)
  }

  const jumpToSpot = (s: Spot) => {
    const i = stepIndexForOrd(s.action_ord)
    if (i < 0) return
    if (preMode && !answers[s.id]) {
      setCursor(i - 1)
      setPending(s)
    } else {
      setPending(null)
      setCursor(i)
    }
  }

  const jumpToStreet = (st: ViewStreet) => {
    setPending(null)
    const i = st === 'showdown' ? steps.length - 1 : steps.findIndex((s, k) => k > 0 && s.street === st)
    setCursor(i < 0 ? 0 : i)
  }

  const doTrain = async (spot: Spot, kind: 'manual' | 'borderline') => {
    setTrain((t) => ({ ...t, [spot.id]: { kind, status: 'busy', msg: 'Envoi…' } }))
    try {
      const r = await api.trainerFromSpot(spot.id, kind)
      setTrain((t) => ({ ...t, [spot.id]: { kind, status: 'ok', msg: `Spot ajouté à l'entraînement${r.item_id ? ` (item n° ${r.item_id})` : ''}${kind === 'borderline' ? ' comme cas limite' : ''}.` } }))
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, String(e))
      setTrain((t) => ({ ...t, [spot.id]: { kind, status: 'err', msg: err.status === 404 ? "Bientôt disponible : l'entraîneur arrive au prochain jalon." : `Impossible : ${err.message}` } }))
    }
  }

  // Clavier : ← → étapes ; F/C/R/A répondent en pré-décision ; Échap passe ; N = prochaine décision.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement | null
      if (t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA')) return
      const k = e.key
      if (k === 'ArrowRight') {
        e.preventDefault()
        forward()
      } else if (k === 'ArrowLeft') {
        e.preventDefault()
        back()
      } else if (k === 'Home') {
        setPending(null)
        setCursor(0)
      } else if (k === 'End') {
        setPending(null)
        setCursor(steps.length - 1)
      } else if (k === 'Escape') {
        skip()
      } else if (k === 'n' || k === 'N') {
        nextDecision()
      } else if (['f', 'c', 'r', 'a'].includes(k.toLowerCase())) {
        if (pending) {
          e.preventDefault()
          answer(k.toUpperCase() as AnswerKey)
        }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [forward, back, skip, answer, nextDecision, pending, steps.length])

  // Décision affichée : celle de l'étape courante, sinon la dernière décision du héros déjà passée.
  const shownSpot: Spot | null = useMemo(() => {
    if (pending) return pending
    for (let i = cursor; i >= 0; i--) {
      const s = steps[i]!
      if (s.ord !== null) {
        const sp = spotByOrd.get(s.ord)
        if (sp) return sp
      }
    }
    return null
  }, [pending, cursor, steps, spotByOrd])
  const shownAnswer = shownSpot ? answers[shownSpot.id] ?? null : null
  const panelMode: 'reveal' | 'ask' | 'answered' = pending ? 'ask' : shownAnswer ? 'answered' : 'reveal'

  const committed = committedBy(h.actions, view.upto)
  const finalStep = !pending && last
  const pot = finalStep ? h.total_pot : [...committed.values()].reduce((a, b) => a + b, 0)
  const streetActions = view.street === 'showdown' ? [] : h.actions.filter((a, i) => a.street === view.street && i <= view.upto)
  const hero = h.players.find((p) => p.is_hero)
  const luck = h.luck?.hero_called
  const luckAlt = h.luck?.last_action
  const luckDiffers = luck && luckAlt && (luck.street !== luckAlt.street || Math.abs(luck.expected - luckAlt.expected) > 0.5)
  const streetsPresent: ViewStreet[] = (['preflop', 'flop', 'turn', 'river'] as Street[]).filter((st) => h.actions.some((a) => a.street === st) || (st !== 'preflop' && h.board.length >= BOARD_COUNT[st]))
  if (h.went_to_showdown) streetsPresent.push('showdown')

  const hands = tour.data?.hands ?? []
  const pos = hands.findIndex((x) => x.id === h.id)
  const prev = pos > 0 ? hands[pos - 1] : undefined
  const next = pos >= 0 && pos < hands.length - 1 ? hands[pos + 1] : undefined
  const voluntary = steps.length - 1 - (h.went_to_showdown ? 1 : 0)
  const actingName = pending ? h.hero : view.upto >= 0 && !isPost(h.actions[view.upto]!) && cursor > 0 ? h.actions[view.upto]!.player : null

  return (
    <div className="page">
      <div className="crumbs">
        <Link to="/parties">Parties</Link> › <Link to={`/parties/${h.tournament_id}`}>partie {tour.data ? fmtDateTime(tour.data.tournament.started_at) : h.tournament_id}</Link> › main {h.idx}
      </div>
      <h1>
        Main {h.idx}
        {hands.length ? ` / ${hands.length}` : ''} · {fmtDateTime(h.played_at)}
      </h1>
      <p className="lead">
        Niveau {h.level} ({fmtNum(h.sb)}/{fmtNum(h.bb)}
        {h.ante ? `, ante ${fmtNum(h.ante)}` : ''}) · {h.players.length} joueurs · héros {hero?.position ? POS_FR[hero.position] ?? hero.position : '—'} avec{' '}
        {fmtBB(hero?.stack_start, h.bb, { decimals: 1 })}
        {h.zone ? ` · zone ${h.zone}` : ''}
        {spots.length ? ` · ${spots.length} décision${spots.length > 1 ? 's' : ''} du héros` : ''}
      </p>

      <div className="streets" role="toolbar" aria-label="Navigation dans la main">
        <button type="button" className="btn btn-small" onClick={back} disabled={cursor === 0 && !pending} title="Étape précédente (←)">
          ← Précédent
        </button>
        {streetsPresent.map((st) => (
          <button key={st} type="button" className={`street-btn${view.street === st ? ' active' : ''}`} onClick={() => jumpToStreet(st)}>
            {STREET_FR[st]}
          </button>
        ))}
        <button type="button" className="btn btn-small" onClick={forward} disabled={last || !!pending} title="Étape suivante (→)">
          Suivant →
        </button>
        <button type="button" className="btn btn-small" onClick={nextDecision} disabled={!!pending || last || spots.length === 0} title="Aller à la prochaine décision du héros (N)">
          Prochaine décision ⇥
        </button>
        <span className="small muted">
          étape {pending ? `${cursor + 1}½` : cursor} / {voluntary}
          {h.went_to_showdown ? ' + abattage' : ''} · <span className="kbd">←</span> <span className="kbd">→</span> · <span className="kbd">N</span> décision suivante · <span className="kbd">F</span>{' '}
          <span className="kbd">C</span> <span className="kbd">R</span> <span className="kbd">A</span> en pré-décision
        </span>
      </div>

      {preMode && <PreDecisionBar stats={stats} onReset={() => setStats(resetStats())} />}

      <div className="replayer">
        <div>
          <Table h={h} view={view} committed={committed} pot={pot} showResults={finalStep} actingName={actingName} />
          <div className="btn-row" style={{ marginTop: '0.7rem', justifyContent: 'space-between' }}>
            {prev ? (
              <Link className="btn btn-small" to={`/main/${prev.id}`}>
                ← Main {prev.idx}
              </Link>
            ) : (
              <span />
            )}
            {next ? (
              <Link className="btn btn-small" to={`/main/${next.id}`}>
                Main {next.idx} →
              </Link>
            ) : (
              <span />
            )}
          </div>
          <Section title={`${STREET_FR[view.street]} — journal des actions`} aside="montants en BB, jetons entre parenthèses">
            <div className="panel">
              {view.street === 'showdown' ? (
                <Showdown h={h} />
              ) : streetActions.length === 0 && !pending ? (
                <p className="muted">
                  {view.upto >= 0 && h.actions.slice(0, view.upto + 1).some((a) => a.is_allin) ? 'Aucune action : les joueurs sont déjà à tapis, les cartes tombent.' : 'Aucune action pour l’instant sur cette rue.'}
                </p>
              ) : (
                <ol className="journal">
                  {streetActions.map((a, i) => {
                    const sp = a.player === h.hero ? spotByOrd.get(a.ord) : undefined
                    const vf = sp?.verdict ? verdictFr(sp.verdict.verdict) : null
                    const isCurrent = !pending && i === streetActions.length - 1 && cursor > 0
                    return (
                      <li key={a.ord} className={isCurrent ? 'current' : ''}>
                        <span className={`who${a.player === h.hero ? ' hero' : ''}`}>{a.player}</span>
                        <span className="what">
                          {actionText(a, h.bb)}
                          {vf && (
                            <button type="button" className={`${vf.cls} badge-btn`} onClick={() => sp && jumpToSpot(sp)} title="voir cette décision">
                              {vf.label}
                            </button>
                          )}
                        </span>
                        <span className="after">pot {fmtBB(a.pot_before + a.amount, h.bb, { decimals: 1 })}</span>
                      </li>
                    )
                  })}
                  {pending && (
                    <li className="current pending">
                      <span className="who hero">{h.hero}</span>
                      <span className="what">à toi de jouer…</span>
                      <span className="after" />
                    </li>
                  )}
                </ol>
              )}
            </div>
          </Section>
          {flash && (
            <p className="notice notice-warn small" role="alert">
              {flash}
            </p>
          )}
        </div>

        <div>
          {decisionsLoading && <p className="muted small">Chargement des décisions…</p>}
          {decisionsError && (
            <ErrorBox
              error={`Décisions indisponibles (${decisionsError.status || 'réseau'}) : ${decisionsError.message}. Si le recalcul des spots tourne encore, réessaie dans quelques minutes.`}
              retry={reloadDecisions}
            />
          )}
          <DecisionPanel
            spot={shownSpot}
            label={shownSpot?.villain ? labels[shownSpot.villain] ?? null : null}
            index={shownSpot ? { k: spotIndexOf(shownSpot) + 1, n: spots.length } : undefined}
            mode={panelMode}
            answer={shownAnswer}
            onAnswer={answer}
            onSkip={skip}
            preMode={preMode}
            onTogglePre={togglePre}
            onTrain={shownSpot ? (kind) => doTrain(shownSpot, kind) : undefined}
            trainState={shownSpot ? train[shownSpot.id] ?? null : null}
            note={decisions && spots.length === 0 ? 'Aucune décision évaluée pour cette main (le héros n’a pas eu d’action volontaire, ou le recalcul n’est pas passé).' : undefined}
          />
          <div style={{ height: '0.8rem' }} />
          {luck?.allin ? (
            <LuckPanel luck={luck} alt={luckDiffers ? luckAlt : undefined} bb={h.bb} />
          ) : (
            <div className="panel">
              <h3>
                Chance des <Term k="tapis" />
              </h3>
              <p className="muted small">Pas de tapis avec cartes à venir dans cette main : rien à corriger.</p>
            </div>
          )}
          <div style={{ height: '0.8rem' }} />
          <div className="panel">
            <h3>Décisions de la main</h3>
            {spots.length === 0 ? (
              <p className="muted small">Aucune.</p>
            ) : (
              <ol className="spotlist">
                {spots.map((s, k) => {
                  const vf = verdictFr(s.verdict?.verdict)
                  const a = answers[s.id]
                  return (
                    <li key={s.id}>
                      <button type="button" className={`spot-btn${shownSpot?.id === s.id ? ' active' : ''}`} onClick={() => jumpToSpot(s)}>
                        <span className="muted">{k + 1}.</span> {STREET_LC[s.street] ?? s.street}, {optionFr(s.action_taken)}
                        {preMode && !a ? <span className="badge badge-weak"> à jouer</span> : <span className={vf.cls}>{vf.label}</span>}
                        {s.verdict && s.verdict.delta_ev_bb >= 0.05 && ['mistake', 'missed_value', 'borderline'].includes(s.verdict.verdict) && (!preMode || a) && <span className="loss small"> −{fmtNum(s.verdict.delta_ev_bb, 1)} BB</span>}
                        {a && <span className="muted small"> · ta réponse : {optionFr(a.option)} ({fmtNum(a.lost_bb, 2)} BB perdue)</span>}
                      </button>
                    </li>
                  )
                })}
              </ol>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

function PreDecisionBar({ stats, onReset }: { stats: SessionStats; onReset: () => void }) {
  return (
    <div className="predecision-bar" role="status">
      <strong>Mode pré-décision</strong> — la main s'arrête avant chaque décision de Hero. Séance : {fmtNum(stats.decisions)} décision{stats.decisions > 1 ? 's' : ''} ·{' '}
      EV perdue cumulée <strong>{fmtNum(stats.lost_bb, 2)}{NBSP}BB</strong>
      {stats.decisions > 0 ? ` · meilleure option choisie ${fmtNum(stats.best)} fois sur ${fmtNum(stats.decisions)}` : ''}
      <button type="button" className="btn btn-small" style={{ marginLeft: '0.6rem' }} onClick={onReset}>
        Remettre à zéro
      </button>
    </div>
  )
}

function seatPositions(n: number, heroIndex: number): { left: number; top: number }[] {
  const out: { left: number; top: number }[] = []
  for (let k = 0; k < n; k++) {
    const rel = (k - heroIndex + n) % n
    if (n <= 3) {
      const fixed3 = [
        { left: 50, top: 84 },
        { left: 20, top: 26 },
        { left: 80, top: 26 },
      ]
      const fixed2 = [
        { left: 50, top: 84 },
        { left: 50, top: 18 },
      ]
      out.push((n === 2 ? fixed2 : fixed3)[rel]!)
    } else {
      const angle = Math.PI / 2 + (2 * Math.PI * rel) / n
      out.push({ left: 50 + 40 * Math.cos(angle), top: 50 + 36 * Math.sin(angle) })
    }
  }
  return out
}

function Table({ h, view, committed, pot, showResults, actingName }: { h: HandDetail; view: Step; committed: Map<string, number>; pot: number; showResults: boolean; actingName: string | null }) {
  const players = [...h.players].sort((a, b) => a.seat - b.seat)
  const heroIndex = Math.max(0, players.findIndex((p) => p.is_hero))
  const coords = seatPositions(players.length, heroIndex)
  const foldIdx = new Map<string, number>()
  h.actions.forEach((a, i) => {
    if (a.type === 'fold') foldIdx.set(a.player, i)
  })
  return (
    <div className="felt" aria-label="table">
      {players.map((p, k) => (
        <Seat
          key={p.name}
          p={p}
          h={h}
          view={view}
          committed={committed.get(p.name) ?? 0}
          folded={(foldIdx.get(p.name) ?? Infinity) <= view.upto}
          coords={coords[k]!}
          showResult={showResults}
          acting={p.name === actingName}
        />
      ))}
      <div className="felt-center">
        <Board cards={h.board} shown={Math.min(BOARD_COUNT[view.street], h.board.length)} size="md" />
        <div className="pot">pot {fmtBB(pot, h.bb, { decimals: 1 })}</div>
      </div>
    </div>
  )
}

function Seat({ p, h, view, committed, folded, coords, showResult, acting }: { p: Player; h: HandDetail; view: Step; committed: number; folded: boolean; coords: { left: number; top: number }; showResult: boolean; acting: boolean }) {
  const stackNow = Math.max(0, p.stack_start - committed)
  const showCards = p.is_hero || (view.street === 'showdown' && !!p.cards)
  const allinNow = p.is_allin && stackNow === 0 && !folded
  return (
    <div className={`seat${p.is_hero ? ' hero' : ''}${folded ? ' folded' : ''}${acting ? ' acting' : ''}`} style={{ left: `${coords.left}%`, top: `${coords.top}%` }}>
      <div className="seat-name">
        {p.seat === h.button_seat && (
          <span className="dealer" title="bouton">
            D
          </span>
        )}
        <span>{p.name}</span>
        <span className="seat-pos">{p.position}</span>
      </div>
      <div className="seat-stack" title="tapis restant après les actions affichées">
        {fmtBB(stackNow, h.bb, { decimals: 1 })}
      </div>
      <div className="seat-cards">
        <HandCards cards={p.cards} size="md" hidden={!showCards || folded} />
      </div>
      {folded ? (
        <div className="seat-state">couché{p.folded_street ? ` ${STREET_FR[p.folded_street].toLowerCase()}` : ''}</div>
      ) : allinNow ? (
        <div className="seat-state allin">à tapis</div>
      ) : committed > 0 ? (
        <div className="seat-state">engagé {fmtBB(committed, h.bb, { decimals: 1 })}</div>
      ) : null}
      {showResult && (
        <div className="seat-result">
          <Signed value={p.result}>{fmtBB(p.result, h.bb, { signed: true, decimals: 1 })}</Signed>
        </div>
      )}
    </div>
  )
}

function Showdown({ h }: { h: HandDetail }) {
  const shown = h.players.filter((p) => p.cards && !p.folded_street)
  return (
    <ol className="journal">
      {shown.map((p) => (
        <li key={p.name}>
          <span className={`who${p.is_hero ? ' hero' : ''}`}>{p.name}</span>
          <span className="what">
            montre <HandCards cards={p.cards} size="sm" />
          </span>
          <span className="after">
            <Signed value={p.result}>{fmtBB(p.result, h.bb, { signed: true, decimals: 1 })}</Signed>
          </span>
        </li>
      ))}
      {h.players
        .filter((p) => !p.folded_street && !p.cards)
        .map((p) => (
          <li key={p.name}>
            <span className="who">{p.name}</span>
            <span className="what muted">ne montre pas</span>
            <span className="after">
              <Signed value={p.result}>{fmtBB(p.result, h.bb, { signed: true, decimals: 1 })}</Signed>
            </span>
          </li>
        ))}
    </ol>
  )
}

function LuckPanel({ luck, alt, bb }: { luck: LuckMethod; alt?: LuckMethod; bb: number }) {
  const delta = luck.actual - luck.expected
  const street = luck.street ? STREET_FR[luck.street].toLowerCase() : '—'
  return (
    <div className="panel">
      <h3>
        Chance des <Term k="tapis" />
      </h3>
      <dl className="kv">
        <dt>Rue du tapis</dt>
        <dd>{street}</dd>
        <dt>
          <Term k="équité" /> du héros
        </dt>
        <dd>{luck.equity !== null ? fmtPct(luck.equity, 1) : '—'}</dd>
        <dt>Attendu</dt>
        <dd>
          <BB chips={luck.expected} bb={bb} decimals={1} />
        </dd>
        <dt>Réel</dt>
        <dd>
          <BB chips={luck.actual} bb={bb} decimals={1} />
        </dd>
        <dt>Chance</dt>
        <dd>
          <Signed value={delta}>
            <strong>{fmtBB(delta, bb, { signed: true, decimals: 1 })}</strong>
          </Signed>{' '}
          <span className="muted small">{luck.won === null ? '' : luck.won >= 1 ? 'tapis gagné' : luck.won > 0 ? 'pot partagé' : 'tapis perdu'}</span>
        </dd>
      </dl>
      {luck.layers.length > 1 && (
        <table className="table table-compact" style={{ marginTop: '0.5rem' }}>
          <thead>
            <tr>
              <th>Couche</th>
              <th>Joueurs</th>
              <th className="num">Équité</th>
              <th className="num">Ramassé</th>
            </tr>
          </thead>
          <tbody>
            {luck.layers.map((l, k) => (
              <tr key={k}>
                <td>{fmtBB(l.amount, bb, { decimals: 1 })}</td>
                <td>{l.eligible.join(', ')}</td>
                <td className="num">{fmtPct(l.equity, 1)}</td>
                <td className="num">{fmtNum(l.collected)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {luck.note && <p className="small muted">{luck.note}</p>}
      {alt && (
        <p className="small muted">
          Méthode last_action : rue {alt.street ? STREET_FR[alt.street].toLowerCase() : '—'}, attendu {fmtBB(alt.expected, bb, { decimals: 1 })}, chance{' '}
          {fmtSigned((alt.actual - alt.expected) / bb, 1)}
          {NBSP}BB.
        </p>
      )}
      <p className="small muted">Méthode hero_called : équité calculée à la dernière action volontaire du héros, contre les cartes adverses montrées.</p>
    </div>
  )
}
