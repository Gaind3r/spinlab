import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, ApiError, type Decisions, type HandDetail, type LuckMethod, type Spot } from '../api'
import { apiTable } from '../apiTable'
import { useApi } from '../useApi'
import { fmtBB, fmtDateTime, fmtNum, fmtPct, NBSP } from '../format'
import { ErrorBox, Loading } from '../components/ui'
import { optionFr, verdictFr } from '../decisionText'
import { loadPreMode, loadStats, resetStats, savePreMode, saveStats, type SessionStats } from '../preDecision'
import type { FreeAction, TableState, TableStreet } from '../tableTypes'
import { PokerTable } from '../components/table/PokerTable'
import { ActionBar } from '../components/table/ActionBar'
import { freeActionLabel, matchAction } from '../components/table/actions'
import { HandHistory, type HistoryBadge } from '../components/table/HandHistory'
import { DecisionCard, type LocalAnswer, type TrainState } from '../components/table/DecisionCard'
import { useTimeline } from '../components/table/useTimeline'
import { STREET_LABEL, bbChips, firstVoluntary, framesFromHand, optionLabelFr, optionsFromEv, streetsOf, withTags } from '../components/table/replay'

const POS_FR: Record<string, string> = { BTN: 'bouton', SB: 'petite blinde', BB: 'grosse blinde' }
const VERDICT_TONE: Record<string, string> = { mistake: 'bad', missed_value: 'warn', borderline: 'warn', good: 'good', strong: 'good' }

function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null
  return !!t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA' || t.isContentEditable)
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
  const frames = useMemo(() => withTags(framesFromHand(h), decisions?.villain_labels), [h, decisions])
  const start = useMemo(() => firstVoluntary(frames), [frames])
  const spots = useMemo(() => decisions?.spots ?? [], [decisions])
  const spotByOrd = useMemo(() => new Map(spots.map((s) => [s.action_ord, s])), [spots])
  const labels = decisions?.villain_labels ?? {}
  const tour = useApi(() => api.tournament(h.tournament_id), [h.tournament_id])

  // options « comme en partie » de chaque décision (libellés avec montants), via /api/hands/{id}/state?ord=
  const [states, setStates] = useState<Record<number, TableState>>({})
  useEffect(() => {
    let alive = true
    Promise.all(spots.map((s) => apiTable.handState(h.id, s.action_ord).then((st) => [s.action_ord, st] as const).catch(() => null))).then((rs) => {
      if (!alive) return
      const m: Record<number, TableState> = {}
      for (const r of rs) if (r) m[r[0]] = r[1]
      setStates(m)
    })
    return () => {
      alive = false
    }
  }, [h.id, spots])

  const [preMode, setPreMode] = useState<boolean>(() => loadPreMode())
  const [stats, setStats] = useState<SessionStats>(() => loadStats())
  const [answers, setAnswers] = useState<Record<number, LocalAnswer>>({})
  const [skipped, setSkipped] = useState<Set<number>>(() => new Set())
  const [flash, setFlash] = useState<string | null>(null)
  const [train, setTrain] = useState<Record<number, TrainState>>({})

  /** Vrai si l'image `i` est une décision du héros encore à jouer (pré-décision). */
  const isOpenDecision = useCallback(
    (i: number) => {
      const s = spotByOrd.get(i)
      return !!s && preMode && !answers[s.id] && !skipped.has(s.id)
    },
    [spotByOrd, preMode, answers, skipped],
  )
  const tl = useTimeline(frames, { start, stopAt: isOpenDecision })
  const { index, frame } = tl
  const pending: Spot | null = isOpenDecision(index) ? (spotByOrd.get(index) ?? null) : null

  // décision affichée : la dernière action du héros déjà jouée (image après l'action)
  const shownSpot: Spot | null = useMemo(() => {
    if (pending) return null
    for (let k = index - 1; k >= 0; k--) {
      const s = spotByOrd.get(k)
      if (s) return s
    }
    return null
  }, [pending, index, spotByOrd])
  /** Pré-décision : une décision sautée par un saut de rue n'est pas révélée tant qu'elle n'est pas jouée ou passée. */
  const shownOpen = !!shownSpot && preMode && !answers[shownSpot.id] && !skipped.has(shownSpot.id)
  const spotIndexOf = (s: Spot) => spots.findIndex((x) => x.id === s.id)

  const forward = useCallback(() => {
    if (pending) return
    tl.setPlaying(false)
    tl.next()
  }, [pending, tl])
  const back = useCallback(() => {
    tl.setPlaying(false)
    tl.prev()
  }, [tl])
  const jumpToSpot = useCallback(
    (s: Spot) => {
      tl.setPlaying(false)
      const i = s.action_ord
      if (isOpenDecision(i)) tl.setIndex(i)
      else tl.setIndex(Math.min(tl.end, i + 1))
    },
    [tl, isOpenDecision],
  )
  const nextDecision = useCallback(() => {
    if (pending) return
    // l'image `index` est l'état avant l'action `index` : une décision à cet indice n'est pas encore jouée
    for (let i = index; i < frames.length; i++) {
      const s = spotByOrd.get(i)
      if (s) {
        jumpToSpot(s)
        return
      }
    }
    tl.setIndex(tl.end)
  }, [pending, index, frames.length, spotByOrd, jumpToSpot, tl])
  const jumpToStreet = (st: TableStreet | 'end') => {
    tl.setPlaying(false)
    if (st === 'end') return tl.setIndex(tl.end)
    if (st === 'preflop') return tl.setIndex(start)
    const i = frames.findIndex((f) => f.street === st && !f.reveal)
    tl.setIndex(i < 0 ? start : i)
  }

  const answer = useCallback(
    (a: FreeAction) => {
      if (!pending) return
      const rows = pending.ev_table
      const opts = states[pending.action_ord]?.options ?? optionsFromEv(rows, frame)
      const m = matchAction(a, opts, frame)
      let row: { option: string; ev_bb: number } | undefined = rows.find((r) => r.option === m.option)
      if (m.option === 'fold' && !row && frame.to_call_bb > 0) row = { option: 'fold', ev_bb: 0 }
      if (!row || rows.length === 0) {
        setFlash(m.option === 'hors_menu' ? `${m.note.charAt(0).toUpperCase()}${m.note.slice(1)}. Choisis une autre taille.` : `Option « ${optionFr(m.option)} » absente de l'évaluation de ce spot : choisis une autre action.`)
        return
      }
      const best = rows.reduce((x, y) => (y.ev_bb > x.ev_bb ? y : x))
      const res: LocalAnswer = { option: row.option, ev_bb: row.ev_bb, best_option: best.option, ev_best_bb: best.ev_bb, lost_bb: Math.max(0, best.ev_bb - row.ev_bb), note: m.note || undefined, played: freeActionLabel(a) }
      setFlash(null)
      setAnswers((a) => ({ ...a, [pending.id]: res }))
      const s: SessionStats = { decisions: stats.decisions + 1, lost_bb: stats.lost_bb + res.lost_bb, best: stats.best + (res.lost_bb < 0.005 ? 1 : 0) }
      setStats(s)
      saveStats(s)
      tl.setIndex(index + 1)
    },
    [pending, stats, tl, index, states, frame],
  )
  const skip = useCallback(() => {
    if (!pending) return
    setSkipped((s) => new Set(s).add(pending.id))
    tl.setIndex(index + 1)
  }, [pending, tl, index])

  const togglePre = () => {
    const v = !preMode
    setPreMode(v)
    savePreMode(v)
    tl.setPlaying(false)
    if (v) tl.setIndex(start)
  }

  const doTrain = async (spot: Spot, kind: 'manual' | 'borderline') => {
    setTrain((t) => ({ ...t, [spot.id]: { kind, status: 'busy', msg: 'Envoi…' } }))
    try {
      const r = await api.trainerFromSpot(spot.id, kind)
      setTrain((t) => ({ ...t, [spot.id]: { kind, status: 'ok', msg: `Spot ajouté à l'entraînement${r.item_id ? ` (item n° ${r.item_id})` : ''}${kind === 'borderline' ? ' comme cas limite' : ''}.` } }))
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, String(e))
      setTrain((t) => ({ ...t, [spot.id]: { kind, status: 'err', msg: `Impossible : ${err.message}` } }))
    }
  }

  // Clavier : ← → images ; Espace lecture ; N prochaine décision ; Échap passe la décision ; F/C/R/A via la barre d'action.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (isTyping(e) || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return
      const k = e.key
      if (k === 'ArrowRight') {
        e.preventDefault()
        forward()
      } else if (k === 'ArrowLeft') {
        e.preventDefault()
        back()
      } else if (k === 'Home') {
        e.preventDefault()
        jumpToStreet('preflop')
      } else if (k === 'End') {
        e.preventDefault()
        jumpToStreet('end')
      } else if (k === ' ') {
        if (pending) return
        e.preventDefault()
        tl.toggle()
      } else if (k === 'Escape') {
        skip()
      } else if (k === 'n' || k === 'N') {
        nextDecision()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const shownAnswer = shownSpot ? (answers[shownSpot.id] ?? null) : null
  const badges = new Map<number, HistoryBadge>()
  for (const s of spots) {
    if (preMode && !answers[s.id] && !skipped.has(s.id)) continue
    const vf = verdictFr(s.verdict?.verdict)
    badges.set(s.action_ord, { label: vf.label, cls: VERDICT_TONE[s.verdict?.verdict ?? ''] ?? '', onClick: () => jumpToSpot(s) })
  }

  const hero = h.players.find((p) => p.is_hero)
  const luck = h.luck?.hero_called
  const luckAlt = h.luck?.last_action
  const luckDiffers = luck && luckAlt && (luck.street !== luckAlt.street || Math.abs(luck.expected - luckAlt.expected) > 0.5)
  const streets = streetsOf(frames)
  const hands = tour.data?.hands ?? []
  const pos = hands.findIndex((x) => x.id === h.id)
  const prev = pos > 0 ? hands[pos - 1] : undefined
  const next = pos >= 0 && pos < hands.length - 1 ? hands[pos + 1] : undefined
  const endLabel = h.went_to_showdown ? 'Abattage' : 'Fin'

  return (
    <div className="page">
      <div className="crumbs">
        <Link to="/parties">Parties</Link> › <Link to={`/parties/${h.tournament_id}`}>partie {tour.data ? fmtDateTime(tour.data.tournament.started_at) : h.tournament_id}</Link> › main {h.idx}
      </div>
      <div className="ts-head">
        <span className="ts-title">
          Main {h.idx}
          {hands.length ? ` / ${hands.length}` : ''}
        </span>
        <span className="rv-muted">
          {fmtDateTime(h.played_at)} · niveau {h.level} ({fmtNum(h.sb)}/{fmtNum(h.bb)}
          {h.ante ? `, ante ${fmtNum(h.ante)}` : ''}) · {h.players.length} joueurs · toi en {hero?.position ? POS_FR[hero.position] ?? hero.position : '—'} avec {fmtBB(hero?.stack_start, h.bb, { decimals: 1 })}
          {h.zone ? ` · zone ${h.zone}` : ''}
          {spots.length ? ` · ${spots.length} décision${spots.length > 1 ? 's' : ''}` : ''}
        </span>
        <span className="spacer" />
        {prev ? (
          <Link className="rp-btn" to={`/main/${prev.id}`}>
            ← Main {prev.idx}
          </Link>
        ) : null}
        {next ? (
          <Link className="rp-btn" to={`/main/${next.id}`}>
            Main {next.idx} →
          </Link>
        ) : null}
      </div>

      {preMode && (
        <div className="ts-head" role="status">
          <span className="ts-title">Mode pré-décision</span>
          <span className="rv-muted">la main s'arrête avant chaque décision de {h.hero}</span>
          <span className="ts-stat">
            <small>décisions</small>
            <b>{fmtNum(stats.decisions)}</b>
          </span>
          <span className="ts-stat">
            <small>EV perdue cumulée</small>
            <b>
              {fmtNum(stats.lost_bb, 2)}
              {NBSP}BB
            </b>
          </span>
          {stats.decisions > 0 && (
            <span className="ts-stat">
              <small>meilleure option</small>
              <b>
                {fmtNum(stats.best)} / {fmtNum(stats.decisions)}
              </b>
            </span>
          )}
          <span className="spacer" />
          <button type="button" className="rv-small-btn" onClick={() => setStats(resetStats())}>
            Remettre à zéro
          </button>
          <button type="button" className="rv-small-btn" onClick={togglePre}>
            Quitter
          </button>
        </div>
      )}

      <div className="ts-layout">
        <div className="ts-main">
          <PokerTable frame={frame} />
          <div className="rp-nav" role="toolbar" aria-label="Navigation dans la main">
            <button type="button" className="rp-btn" onClick={back} disabled={index <= 0} title="Image précédente (←)">
              ←
            </button>
            <button type="button" className={`rp-btn play${tl.playing ? ' active' : ''}`} onClick={() => !pending && tl.toggle()} disabled={!!pending || tl.atEnd} title="Lecture automatique (Espace)">
              {tl.playing ? '❚❚' : '▶'}
            </button>
            <button type="button" className="rp-btn" onClick={forward} disabled={tl.atEnd || !!pending} title="Image suivante (→)">
              →
            </button>
            <button type="button" className="rp-btn" onClick={nextDecision} disabled={!!pending || tl.atEnd || spots.length === 0} title="Prochaine décision du héros (N)">
              Décision suivante <span className="kbd">N</span>
            </button>
            <span className="rp-streets">
              {streets.map((st) => (
                <button key={st} type="button" className={`rp-btn${frame.street === st && !frame.reveal ? ' active' : ''}`} onClick={() => jumpToStreet(st)}>
                  {STREET_LABEL[st]}
                </button>
              ))}
              <button type="button" className={`rp-btn${frame.reveal ? ' active' : ''}`} onClick={() => jumpToStreet('end')}>
                {endLabel}
              </button>
            </span>
            <span className="rp-pos">
              action {fmtNum(Math.max(0, index - start))} / {fmtNum(Math.max(0, tl.end - start))}
            </span>
          </div>
          {pending && (
            <ActionBar state={frame} active onAct={answer} bb={h.bb} extra={<span className="ts-pill accent">À toi de jouer</span>} />
          )}
          {pending && (
            <p className="rv-muted" style={{ textAlign: 'center', margin: '6px 0 0' }}>
              Passer cette décision (non comptée) : <span className="kbd">Échap</span>
            </p>
          )}
          {flash && (
            <p className="rp-flash" role="alert">
              {flash}
            </p>
          )}
          {!decisions && !decisionsLoading && !decisionsError && null}
        </div>

        <div className="ts-side">
          <HandHistory frame={frame} pending={pending ? h.hero : null} badges={badges} currentOrd={frame.last?.ord ?? null} />
          {decisionsLoading && <p className="rv-muted">Chargement des décisions…</p>}
          {decisionsError && <ErrorBox error={`Décisions indisponibles (${decisionsError.status || 'réseau'}) : ${decisionsError.message}. Si le recalcul des spots tourne encore, réessaie dans quelques minutes.`} retry={reloadDecisions} />}
          {pending ? (
            <div className="rv">
              <strong>À toi de jouer.</strong> <span className="rv-muted">Le verdict et l'EV de chaque option s'affichent après ta réponse.</span>
            </div>
          ) : shownSpot && shownOpen ? (
            <div className="rv">
              <strong>Décision non jouée.</strong>{' '}
              <span className="rv-muted">Tu as dépassé une décision de {h.hero} sans répondre : reviens dessus (liste ci-dessous ou ←) pour la jouer, ou quitte le mode pré-décision pour voir le verdict.</span>
              <div className="rv-actions">
                <button type="button" className="rv-small-btn" onClick={() => jumpToSpot(shownSpot)}>
                  Revenir à cette décision
                </button>
                <button type="button" className="rv-small-btn" onClick={togglePre}>
                  Quitter la pré-décision
                </button>
              </div>
            </div>
          ) : shownSpot ? (
            <DecisionCard
              spot={shownSpot}
              label={shownSpot.villain ? (labels[shownSpot.villain] ?? null) : null}
              index={{ k: spotIndexOf(shownSpot) + 1, n: spots.length }}
              answer={shownAnswer}
              options={states[shownSpot.action_ord]?.options}
              onTrain={(kind) => doTrain(shownSpot, kind)}
              trainState={train[shownSpot.id] ?? null}
              preMode={preMode}
              onTogglePre={togglePre}
            />
          ) : (
            <div className="rv">
              <p className="rv-muted" style={{ margin: 0 }}>
                {decisions && spots.length === 0 ? 'Aucune décision évaluée pour cette main (pas d’action volontaire du héros, ou recalcul non passé).' : `Avance jusqu'à une action de ${h.hero} pour voir son verdict.`}
              </p>
              <div className="rv-actions">
                <button type="button" className={`rv-small-btn${preMode ? ' active' : ''}`} onClick={togglePre}>
                  {preMode ? 'Pré-décision : activée' : 'Mode pré-décision'}
                </button>
              </div>
            </div>
          )}
          {luck?.allin ? (
            <LuckCard luck={luck} alt={luckDiffers ? luckAlt : undefined} bb={h.bb} />
          ) : (
            <div className="rv rv-muted">Chance des tapis : pas de tapis avec cartes à venir dans cette main, rien à corriger.</div>
          )}
          {spots.length > 0 && (
            <div className="rv">
              <strong>Décisions de la main</strong>
              <ol className="rp-list" style={{ marginTop: 4 }}>
                {spots.map((s, k) => {
                  const vf = verdictFr(s.verdict?.verdict)
                  const a = answers[s.id]
                  const open = preMode && !a && !skipped.has(s.id)
                  const opt = states[s.action_ord]?.options?.find((o) => o.id === s.action_taken)
                  return (
                    <li key={s.id}>
                      <button type="button" className={shownSpot?.id === s.id || pending?.id === s.id ? 'active' : ''} onClick={() => jumpToSpot(s)}>
                        <span className="rv-muted">{k + 1}.</span>
                        <span>
                          {STREET_LABEL[s.street]}
                          {open ? '' : `, ${opt ? optionLabelFr(opt) : optionFr(s.action_taken)}`}
                        </span>
                        {open ? <span className="ts-pill">à jouer</span> : <span className={`ts-pill ${VERDICT_TONE[s.verdict?.verdict ?? ''] ?? ''}`}>{vf.label}</span>}
                        {!open && s.verdict && s.verdict.delta_ev_bb >= 0.05 && ['mistake', 'missed_value', 'borderline'].includes(s.verdict.verdict) && (
                          <span className="loss">
                            −{fmtNum(s.verdict.delta_ev_bb, 1)}
                            {NBSP}BB
                          </span>
                        )}
                        {a && (
                          <span className="rv-muted">
                            ta réponse : {optionFr(a.option)} ({fmtNum(a.lost_bb, 2)}
                            {NBSP}BB perdue)
                          </span>
                        )}
                      </button>
                    </li>
                  )
                })}
              </ol>
            </div>
          )}
          <p className="rv-muted">
            <span className="kbd">←</span> <span className="kbd">→</span> images · <span className="kbd">Espace</span> lecture · <span className="kbd">N</span> décision suivante · <span className="kbd">F</span> <span className="kbd">C</span>{' '}
            <span className="kbd">R</span> <span className="kbd">A</span> en pré-décision · montants en BB, jetons entre parenthèses.
          </p>
        </div>
      </div>
    </div>
  )
}

function LuckCard({ luck, alt, bb }: { luck: LuckMethod; alt?: LuckMethod; bb: number }) {
  const delta = luck.actual - luck.expected
  const street = luck.street ? STREET_LABEL[luck.street].toLowerCase() : '—'
  return (
    <div className="rv">
      <strong>Chance des tapis</strong> <span className="rv-muted">(méthode hero_called)</span>
      <div className="rp-kv">
        <div>
          <small>Rue du tapis</small>
          <b>{street}</b>
        </div>
        <div>
          <small>Équité du héros</small>
          <b>{luck.equity !== null ? fmtPct(luck.equity, 1) : '—'}</b>
        </div>
        <div>
          <small>Attendu</small>
          <b>{bbChips(luck.expected / bb, bb, 1)}</b>
        </div>
        <div>
          <small>Réel</small>
          <b>{bbChips(luck.actual / bb, bb, 1)}</b>
        </div>
        <div>
          <small>Chance</small>
          <b className={delta > 0 ? 'gain' : delta < 0 ? 'loss' : ''}>
            {delta > 0 ? '+' : delta < 0 ? '−' : ''}
            {bbChips(Math.abs(delta) / bb, bb, 1)}
          </b>
          <small>{luck.won === null ? '' : luck.won >= 1 ? 'tapis gagné' : luck.won > 0 ? 'pot partagé' : 'tapis perdu'}</small>
        </div>
      </div>
      {luck.layers.length > 1 && (
        <table className="ev-rows">
          <thead>
            <tr>
              <th>Couche</th>
              <th>Joueurs</th>
              <th>Équité</th>
              <th>Ramassé</th>
            </tr>
          </thead>
          <tbody>
            {luck.layers.map((l, k) => (
              <tr key={k}>
                <td>{bbChips(l.amount / bb, bb, 1)}</td>
                <td style={{ whiteSpace: 'normal' }}>{l.eligible.join(', ')}</td>
                <td>{fmtPct(l.equity, 1)}</td>
                <td>{fmtNum(l.collected)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {luck.note && <p className="rv-muted">{luck.note}</p>}
      {alt && (
        <p className="rv-muted">
          Méthode last_action : rue {alt.street ? STREET_LABEL[alt.street].toLowerCase() : '—'}, attendu {bbChips(alt.expected / bb, bb, 1)}, chance {alt.actual - alt.expected >= 0 ? '+' : '−'}
          {bbChips(Math.abs(alt.actual - alt.expected) / bb, bb, 1)}.
        </p>
      )}
      <p className="rv-muted">Équité calculée à la dernière action volontaire du héros, contre les cartes adverses montrées.</p>
    </div>
  )
}
