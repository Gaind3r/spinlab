import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError, type AfterQuestion, type Curriculum, type PressureBatch, type TrainerAnswer, type TrainerItem, type TrainerSession, type TrainerStats, type TrainerUnlock } from '../api'
import { useApi } from '../useApi'
import { fmtDate, fmtNum, fmtPct, fmtSigned, NBSP } from '../format'
import { Badge, ErrorBox, Loading, Notice, Pct, Progress, Section, Term, Tile, Tiles } from '../components/ui'
import { Board, HandCards } from '../components/Cards'
import { nodeKeyFr } from '../decisionText'
import { savePreMode } from '../preDecision'
import {
  CATEGORY_FR,
  KIND_FR,
  MODE_FR,
  POSITION_FR,
  SOURCE_FR,
  VILLAIN_FR,
  currentStreak,
  heroCards,
  optionForKey,
  optionViews,
  rngInfo,
  summarize,
  type Attempt,
  type OptionView,
  type SessionSummary,
} from '../trainerText'

type Tab = 'seance' | 'cursus' | 'transfert'
type Mode = 'normal' | 'pressure'
type Phase = { kind: 'setup' } | { kind: 'running'; session: TrainerSession; mode: Mode } | { kind: 'done'; attempts: Attempt[]; mode: Mode }

const N_CHOICES = [10, 20, 30, 50]

function errMsg(e: unknown): string {
  return e instanceof ApiError ? e.message : String(e)
}

function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null
  return !!t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA' || t.isContentEditable)
}

export function EntraineurPage() {
  const [sp, setSp] = useSearchParams()
  const tab = (sp.get('tab') as Tab | null) ?? 'seance'
  const setTab = (t: Tab) => {
    const next = new URLSearchParams(sp)
    if (t === 'seance') next.delete('tab')
    else next.set('tab', t)
    setSp(next, { replace: true })
  }
  return (
    <div className="page">
      <h1>Entraîneur</h1>
      <p className="lead">
        Drills préflop (grilles Nash, bouton à 3, calls, iso, transitions), tes propres erreurs en pré-décision, fréquences de la population. Score en <strong>EV perdue</strong>,
        jamais en « bonnes réponses » seules. Révision espacée (SM-2) et entrelacement des nœuds.
      </p>
      <div className="tabs" role="tablist">
        {(
          [
            ['seance', 'Séance'],
            ['cursus', 'Cursus'],
            ['transfert', 'Transfert'],
          ] as [Tab, string][]
        ).map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} className={`tab${tab === k ? ' active' : ''}`} onClick={() => setTab(k)}>
            {label}
          </button>
        ))}
      </div>
      {tab === 'seance' && <SessionTab />}
      {tab === 'cursus' && <CursusTab />}
      {tab === 'transfert' && <TransferTab />}
    </div>
  )
}

// ============================================================================= séance

function SessionTab() {
  const [sp] = useSearchParams()
  const nParam = Number(sp.get('n'))
  const [phase, setPhase] = useState<Phase>({ kind: 'setup' })
  const stats = useApi(() => api.trainerStats(), [phase.kind])

  if (phase.kind === 'running') {
    return phase.mode === 'pressure' ? (
      <PressureRunner key="p" session={phase.session} onDone={(attempts) => setPhase({ kind: 'done', attempts, mode: 'pressure' })} onAbort={() => setPhase({ kind: 'setup' })} />
    ) : (
      <Runner key="n" session={phase.session} onDone={(attempts) => setPhase({ kind: 'done', attempts, mode: 'normal' })} onAbort={() => setPhase({ kind: 'setup' })} />
    )
  }
  if (phase.kind === 'done') {
    return <Summary attempts={phase.attempts} mode={phase.mode} stats={stats.data} onRestart={() => setPhase({ kind: 'setup' })} />
  }
  return <Setup defaultN={N_CHOICES.includes(nParam) ? nParam : nParam > 0 ? Math.min(100, nParam) : 30} fromWarmup={nParam > 0} stats={stats.data} statsError={stats.error} onStart={(session, mode) => setPhase({ kind: 'running', session, mode })} />
}

function Setup({ defaultN, fromWarmup, stats, statsError, onStart }: { defaultN: number; fromWarmup: boolean; stats: TrainerStats | null; statsError: ApiError | null; onStart: (s: TrainerSession, mode: Mode) => void }) {
  const navigate = useNavigate()
  const [mode, setMode] = useState<Mode>('normal')
  const [n, setN] = useState(defaultN)
  const [category, setCategory] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [empty, setEmpty] = useState(false)
  const curriculum = useApi(() => api.trainerCurriculum(), [])
  const theme = useApi(() => api.theme(), [])

  async function start() {
    setBusy(true)
    setError(null)
    setEmpty(false)
    try {
      const s = await api.trainerSession({ n, mode: mode === 'pressure' ? 'pressure' : 'normal', category: category || undefined })
      if (s.items.length === 0) setEmpty(true)
      else onStart(s, mode)
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setBusy(false)
    }
  }

  function goPreDecision() {
    savePreMode(true)
    const ex = theme.data?.examples?.[0]
    navigate(ex ? `/main/${ex.hand_id}` : '/parties')
  }

  const d = stats?.daily
  return (
    <>
      {fromWarmup && (
        <Notice>
          <strong>Rappel d'échauffement</strong> : {fmtNum(defaultN)} questions, puis retour à la <Link to="/seance">séance</Link>.
        </Notice>
      )}
      <Section title="Aujourd'hui">
        {statsError && <ErrorBox error={statsError} />}
        {d && (
          <Tiles>
            <Tile label="Questions aujourd'hui" value={fmtNum(d.today_items)} sub={`objectif ${d.target_min}–${d.target_max} par jour ; ${fmtNum(d.days_on_target)} jour(s) à l'objectif sur ${fmtNum(d.period_days)}`} tone={d.today_items >= d.target_min ? 'gain' : 'muted'} />
            <Tile
              label={`EV perdue moyenne (${fmtNum(d.period_days)} jours)`}
              value={d.ev_lost_mean === null ? '—' : `${fmtNum(d.ev_lost_mean, 2)}${NBSP}BB`}
              sub={d.total_items ? `sur ${fmtNum(d.total_items)} questions` : 'aucune question répondue'}
              tone={d.ev_lost_mean === null ? 'muted' : d.ev_lost_mean < 0.2 ? 'gain' : 'loss'}
            />
            {stats?.recent_grade && <Tile label="Note récente (200 dernières)" value={stats.recent_grade.grade ?? '—'} sub={stats.recent_grade.label_fr} tone="accent" />}
            <Tile
              label="Items disponibles"
              value={fmtNum(stats?.counts.active ?? 0)}
              sub={Object.entries(stats?.counts.by_source ?? {})
                .map(([k, v]) => `${SOURCE_FR[k as keyof typeof SOURCE_FR] ?? k} ${fmtNum(v)}`)
                .join(' · ')}
              tone="muted"
            />
          </Tiles>
        )}
        {d && <p className="small muted">{d.advice_fr}</p>}
      </Section>

      <Section title="Choisir le mode" aside="séance de 15 min ≈ 30 décisions ; nœuds entrelacés">
        <div className="mode-grid">
          <button type="button" className={`mode-card${mode === 'normal' ? ' active' : ''}`} onClick={() => setMode('normal')}>
            <strong>Normal</strong>
            <span className="small">Un spot à la fois, réponse puis table d'EV, source et explication. Révisions dues d'abord, ≈ 40 % sur le thème.</span>
          </button>
          <button type="button" className={`mode-card${mode === 'pressure' ? ' active' : ''}`} onClick={() => setMode('pressure')}>
            <strong>Pression</strong>
            <span className="small">Lots de 2–4 spots, 8 s par spot, enjeu affiché (EV en jeu), série perdue à la première erreur. Correction après chaque lot.</span>
          </button>
          <button type="button" className="mode-card" onClick={goPreDecision}>
            <strong>Pré-décision (replayer) →</strong>
            <span className="small">
              Tes vraies mains s'arrêtent avant chaque décision ; tu réponds au clavier F / C / R / A, puis tu vois.{' '}
              {theme.data?.label ? `Ouvre un exemple du thème « ${theme.data.label} ».` : 'Ouvre la liste des parties.'}
            </span>
          </button>
        </div>
        <form
          className="filters"
          onSubmit={(e) => {
            e.preventDefault()
            void start()
          }}
        >
          <label className="field">
            Nombre de questions
            <select value={n} onChange={(e) => setN(Number(e.target.value))}>
              {[...new Set([...N_CHOICES, n])]
                .sort((a, b) => a - b)
                .map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
            </select>
          </label>
          <label className="field">
            Niveau du cursus
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">tous (entrelacés, thème en priorité)</option>
              {(curriculum.data?.levels ?? []).map((l) => (
                <option key={l.key} value={l.key}>
                  {l.level}. {l.name}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Préparation…' : mode === 'pressure' ? 'Commencer en pression' : 'Commencer'}
          </button>
        </form>
        {error && <ErrorBox error={error} />}
        {empty && <Notice tone="warn">Aucun item disponible pour ce choix : élargis le niveau ou lance un import (les items se régénèrent à chaque import).</Notice>}
        <p className="small muted">
          Clavier pendant la séance : <span className="kbd">F</span> jeter · <span className="kbd">C</span> checker / payer · <span className="kbd">R</span> relancer / miser · <span className="kbd">A</span> tapis ·{' '}
          <span className="kbd">L</span> limper · <span className="kbd">1</span>…<span className="kbd">9</span> n-ième option (drills population : les pourcentages) · <span className="kbd">Entrée</span> suivant ·{' '}
          <span className="kbd">Échap</span> passer.
        </p>
      </Section>
    </>
  )
}

// ----------------------------------------------------------------------------- séance normale

interface Current {
  answer: string
  result: TrainerAnswer | null
  error: string | null
  busy: boolean
}

function Runner({ session, onDone, onAbort }: { session: TrainerSession; onDone: (a: Attempt[]) => void; onAbort: () => void }) {
  const items = session.items
  const [idx, setIdx] = useState(0)
  const [attempts, setAttempts] = useState<Attempt[]>([])
  const [current, setCurrent] = useState<Current | null>(null)
  const askedAt = useRef(Date.now())
  const item = items[idx]
  const views = useMemo(() => (item ? optionViews(item) : []), [item])

  useEffect(() => {
    askedAt.current = Date.now()
    window.scrollTo({ top: 0 })
  }, [idx])

  const answer = useCallback(
    async (v: OptionView) => {
      if (!item || current) return
      const ms = Date.now() - askedAt.current
      setCurrent({ answer: v.id, result: null, error: null, busy: true })
      try {
        const r = await api.trainerAnswer({
          item_id: item.id,
          answer: v.id,
          response_ms: ms,
          mode: 'normal',
          ...(item.question.mode === 'rng' ? { rng_draw: item.question.rng ?? null } : {}),
        })
        setCurrent({ answer: v.id, result: r, error: null, busy: false })
        setAttempts((a) => [...a, { item, answer: v.id, result: r, response_ms: ms }])
      } catch (e) {
        setCurrent({ answer: v.id, result: null, error: errMsg(e), busy: false })
      }
    },
    [item, current],
  )

  const next = useCallback(() => {
    if (current?.busy) return
    if (idx + 1 >= items.length) onDone(attempts)
    else {
      setIdx(idx + 1)
      setCurrent(null)
    }
  }, [current, idx, items.length, attempts, onDone])

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (isTyping(e)) return
      if (e.key === 'Enter' || e.key === ' ') {
        if (current && !current.busy) {
          e.preventDefault()
          next()
        }
        return
      }
      if (e.key === 'Escape') {
        if (!current) {
          e.preventDefault()
          next()
        }
        return
      }
      if (current) return
      const v = optionForKey(views, e.key)
      if (v) {
        e.preventDefault()
        void answer(v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [views, current, answer, next])

  if (!item) return null
  const sum = summarize(attempts)
  return (
    <>
      <div className="predecision-bar" role="status">
        <strong>Séance</strong> — question {fmtNum(idx + 1)} / {fmtNum(items.length)} · EV perdue cumulée <strong>{fmtNum(sum.ev_lost_total, 2)}{NBSP}BB</strong>
        {sum.n > 0 ? ` (moyenne ${fmtNum(sum.ev_lost_mean, 2)}${NBSP}BB) · série ${fmtNum(currentStreak(attempts))}` : ''}
        {session.theme ? ` · thème : ${session.theme}` : ''} · {fmtNum(session.due)} à réviser, {fmtNum(session.new)} nouveaux
        <button type="button" className="btn btn-small" style={{ marginLeft: 'auto' }} onClick={onAbort}>
          Arrêter
        </button>
      </div>
      <div className="trainer">
        <QuestionCard item={item} views={views} answered={current?.answer ?? null} onAnswer={(v) => void answer(v)} onSkip={next} />
        <div>
          {current?.busy && <Loading text="Correction…" />}
          {current?.error && <ErrorBox error={current.error} retry={() => setCurrent(null)} />}
          {current?.result && (
            <Reveal item={item} answer={current.answer} result={current.result}>
              <button type="button" className="btn btn-primary" onClick={next} autoFocus>
                {idx + 1 >= items.length ? 'Terminer la séance' : 'Question suivante'} (Entrée)
              </button>
            </Reveal>
          )}
          {!current && (
            <div className="panel muted small">
              Réponds d'abord : la correction (EV perdue, table d'EV, source de la réponse) apparaît ici.
            </div>
          )}
        </div>
      </div>
    </>
  )
}

// ----------------------------------------------------------------------------- question

function QuestionCard({ item, views, answered, onAnswer, onSkip, compact = false, timer }: { item: TrainerItem; views: OptionView[]; answered: string | null; onAnswer: (v: OptionView) => void; onSkip?: () => void; compact?: boolean; timer?: ReactNode }) {
  const q = item.question
  const rng = rngInfo(item)
  const cards = heroCards(q)
  const stacks = q.stacks_bb ? Object.entries(q.stacks_bb) : []
  const vt = q.villain_type ? VILLAIN_FR[q.villain_type] ?? q.villain_type : null
  return (
    <div className={`panel question${compact ? ' compact' : ''}`}>
      <div className="question-head">
        <span className="badge badge-accent">{SOURCE_FR[item.source] ?? item.source}</span>
        <span className="badge badge-weak">{CATEGORY_FR[item.category] ?? item.category}</span>
        {q.kind && KIND_FR[q.kind] && <span className="badge badge-weak">{KIND_FR[q.kind]}</span>}
        {q.mode !== 'normal' && <span className={`badge ${q.mode === 'rng' ? 'badge-warn' : 'badge-weak'}`}>{MODE_FR[q.mode] ?? q.mode}</span>}
        {q.series && (
          <span className="badge badge-accent">
            transition {q.series.step}/{q.series.of}
          </span>
        )}
        {item.sm2_reps > 0 && <span className="small muted">révision n° {item.sm2_reps + 1}</span>}
        {timer}
      </div>
      <p className="question-text">{q.text}</p>
      {(cards || q.board) && (
        <div className="question-cards">
          {cards && (
            <div>
              <div className="small muted">Ta main</div>
              <HandCards cards={cards} size={compact ? 'md' : 'lg'} />
            </div>
          )}
          {q.board && q.street !== 'preflop' && (
            <div>
              <div className="small muted">Tableau</div>
              <Board cards={q.board} size={compact ? 'md' : 'lg'} placeholders={false} />
            </div>
          )}
        </div>
      )}
      <dl className="kv question-kv">
        {stacks.length > 0 && (
          <>
            <dt>Tapis</dt>
            <dd>
              {stacks.map(([pos, bb]) => `${pos === q.position ? `toi (${POSITION_FR[pos] ?? pos})` : POSITION_FR[pos] ?? pos} ${fmtNum(bb, 1)}${NBSP}BB`).join(' · ')}
              {q.eff_stack_bb !== null && q.eff_stack_bb !== undefined ? (
                <>
                  {' '}
                  · <Term k="tapis effectif" /> {fmtNum(q.eff_stack_bb, 1)}
                  {NBSP}BB{q.depth_band ? ` (bande ${q.depth_band})` : ''}
                </>
              ) : null}
            </dd>
          </>
        )}
        {(q.position || q.players) && (
          <>
            <dt>Position</dt>
            <dd>
              {q.position ? POSITION_FR[q.position] ?? q.position : '—'}
              {q.players ? `, ${q.players === 2 ? 'tête-à-tête' : `${q.players} joueurs`}` : ''}
              {q.street ? ` · ${q.street === 'preflop' ? 'préflop' : q.street}` : ''}
            </dd>
          </>
        )}
        {q.villain_action && (
          <>
            <dt>Action adverse</dt>
            <dd>{q.villain_action}</dd>
          </>
        )}
        {vt && (
          <>
            <dt>Adversaire (hypothèse)</dt>
            <dd>
              {vt}
              {q.hypothesis && !compact ? <span className="muted"> — {q.hypothesis}</span> : null}
            </dd>
          </>
        )}
        {q.guardrail && (
          <>
            <dt>Garde-fou</dt>
            <dd>
              <span className="badge badge-accent">{q.guardrail}</span>
              {q.r3_range ? <span className="small muted"> grille : {q.r3_range}</span> : null}
            </dd>
          </>
        )}
      </dl>
      {rng && (
        <div className="rng">
          <div className="rng-draw" aria-label="tirage RNG">
            {fmtNum(rng.draw)}
          </div>
          <div>
            <strong>Tirage {fmtNum(rng.draw)} sur 100.</strong> Nœud mixte : tirage &lt; {fmtNum(rng.threshold)} → <strong>{q.options_fr?.[rng.action] ?? rng.action}</strong>
            {rng.alt ? (
              <>
                , sinon <strong>{q.options_fr?.[rng.alt] ?? rng.alt}</strong>
              </>
            ) : null}
            {rng.targetFreq !== null ? <span className="muted"> (fréquence cible {fmtPct(rng.targetFreq)})</span> : null}.
          </div>
        </div>
      )}
      <div className={`ask-keys${views.length > 2 ? ' three' : ''}`}>
        {views.map((v) => (
          <button key={v.id} type="button" className={`btn ask-key${answered === v.id ? ' chosen' : ''}`} disabled={answered !== null} onClick={() => onAnswer(v)}>
            <span className="kbd">{v.key}</span> {v.label}
          </button>
        ))}
      </div>
      {onSkip && answered === null && (
        <button type="button" className="btn btn-small" onClick={onSkip}>
          Passer (Échap)
        </button>
      )}
    </div>
  )
}

// ----------------------------------------------------------------------------- correction

function Reveal({ item, answer, result, children, compact = false }: { item: TrainerItem; answer: string; result: TrainerAnswer; children?: ReactNode; compact?: boolean }) {
  const q = item.question
  const rows = result.ev_table ?? item.ev_table
  const evs = rows.filter((r) => r.ev_bb !== null) as { option: string; ev_bb: number }[]
  const best = evs.length ? evs.reduce((a, b) => (b.ev_bb > a.ev_bb ? b : a)) : null
  const label = (o: string) => q.options_fr?.[o] ?? (q.mode === 'population' && /^\d+$/.test(o) ? `${o} %` : o)
  const rng = rngInfo(item)
  const cls = result.correct ? 'answer-good' : result.ev_lost_bb < 0.1 ? 'answer-ok' : 'answer-bad'
  const source = q.source_label ?? q.source
  return (
    <div className="panel reveal">
      <div className={`answer ${cls}`}>
        <div className="reveal-head">
          <strong>{result.correct ? 'Bonne réponse' : answer === 'timeout' ? 'Pas de réponse à temps' : 'Pas la bonne option'}</strong>
          <span className="ev-lost">
            EV perdue : <strong>{fmtNum(result.ev_lost_bb, 2)}{NBSP}BB</strong>
          </span>
        </div>
        <div className="small">
          Ta réponse : <strong>{answer === 'timeout' ? 'aucune (temps écoulé)' : label(answer)}</strong> · bonne option : <strong>{label(result.correct_option)}</strong>
          {rng ? ` (avec le tirage ${fmtNum(rng.draw)} : ${rng.draw < rng.threshold ? '<' : '≥'} ${fmtNum(rng.threshold)})` : ''}
          {q.mode === 'population' && typeof q.measured_pct === 'number' ? (
            <>
              {' '}
              · mesuré : {fmtNum(q.measured_pct)}{NBSP}% (n{NBSP}= {fmtNum(q.n ?? 0)}
              {q.ci95_pct ? `, [${fmtNum(q.ci95_pct[0])}${NBSP}; ${fmtNum(q.ci95_pct[1])}]` : ''}) ; ±5 points acceptés
            </>
          ) : null}
        </div>
      </div>

      {evs.length > 0 && (
        <div className="table-wrap" style={{ boxShadow: 'none' }}>
          <table className="table table-compact table-ev">
            <thead>
              <tr>
                <th>Option</th>
                <th className="num">EV (BB)</th>
                <th className="num">Écart</th>
              </tr>
            </thead>
            <tbody>
              {evs.map((r) => (
                <tr key={r.option} className={r.option === answer ? 'row-taken' : ''}>
                  <td>
                    {label(r.option)}
                    {best && r.option === best.option && (
                      <span className="badge badge-gain" style={{ marginLeft: 6 }}>
                        meilleure
                      </span>
                    )}
                    {r.option === answer && (
                      <span className="badge badge-accent" style={{ marginLeft: 6 }}>
                        ta réponse
                      </span>
                    )}
                  </td>
                  <td className={`num ${r.ev_bb > 0 ? 'gain' : r.ev_bb < 0 ? 'loss' : ''}`}>{fmtSigned(r.ev_bb, 2)}</td>
                  <td className="num muted">{best ? fmtSigned(r.ev_bb - best.ev_bb, 2) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {evs.length === 0 && q.mode === 'population' && <p className="small muted">{typeof q.ev_note === 'string' ? q.ev_note : 'Pas de table d’EV pour un drill population : 0 BB si bonne réponse, sinon 0,1 BB symbolique.'}</p>}

      <dl className="kv small">
        {source && (
          <>
            <dt>Source de la réponse</dt>
            <dd>{source}</dd>
          </>
        )}
        {q.hypothesis && (
          <>
            <dt>Hypothèse</dt>
            <dd>{q.hypothesis}</dd>
          </>
        )}
        {typeof q.ev_note === 'string' && q.ev_note && q.mode !== 'population' && (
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
        <dt>Prochaine révision</dt>
        <dd>
          {result.next_due ? fmtDate(result.next_due) : '—'}
          {result.interval_days !== null ? ` (dans ${fmtNum(result.interval_days)} jour${result.interval_days > 1 ? 's' : ''})` : ''}
        </dd>
        {item.node_key && (
          <>
            <dt>Nœud</dt>
            <dd>{nodeKeyFr(item.node_key)}</dd>
          </>
        )}
      </dl>

      {!compact && q.explanation && (
        <details className="explain" open>
          <summary>Explication de la main (gabarit rempli de chiffres calculés)</summary>
          <p className="explanation">{q.explanation}</p>
        </details>
      )}
      {q.hand_id && (
        <p className="small">
          <Link to={`/main/${q.hand_id}`}>Revoir cette main dans le replayer →</Link>
        </p>
      )}
      {!compact && result.after_question && <AfterBlock a={result.after_question} />}
      {children && <div className="btn-row" style={{ marginTop: '0.7rem' }}>{children}</div>}
    </div>
  )
}

/** Après un drill équilibre : « comment ce type d'adversaire jouerait-il ? » (pas noté, texte de l'API). */
function AfterBlock({ a }: { a: AfterQuestion }) {
  const [choice, setChoice] = useState<string | null>(null)
  return (
    <div className="ask" style={{ marginTop: '0.7rem' }}>
      <p>
        <strong>Et maintenant :</strong> {a.text}
      </p>
      <div className="ask-keys">
        {a.choices.map((c) => (
          <button key={c} type="button" className={`btn ask-key${choice === c ? ' chosen' : ''}`} onClick={() => setChoice(c)}>
            {c}
          </button>
        ))}
      </div>
      {choice && (
        <div className="small">
          <p>
            <strong>Repère :</strong> {a.expected_fr}
          </p>
          <p>{a.hint_fr}</p>
          <p className="muted">Source : {a.source}. Cette question n'est pas notée : elle sert au transfert vers les vraies mains.</p>
        </div>
      )}
    </div>
  )
}

// ----------------------------------------------------------------------------- mode pression

interface BatchState {
  k: number
  answers: Attempt[]
  phase: 'ask' | 'recap'
  left: number
}

function chunk<T>(arr: T[], size: number): T[][] {
  const out: T[][] = []
  for (let i = 0; i < arr.length; i += size) out.push(arr.slice(i, i + size))
  return out
}

function PressureRunner({ session, onDone, onAbort }: { session: TrainerSession; onDone: (a: Attempt[]) => void; onAbort: () => void }) {
  const batches: PressureBatch[] = useMemo(
    () =>
      session.batches && session.batches.length > 0
        ? session.batches
        : chunk(session.items, 3).map((items) => ({ items, seconds_each: 8, seconds_total: 8 * items.length, stake_bb: 0, stake_fr: 'enjeu : —', streak_at_risk: true, rule_fr: 'série à risque : ta série de bonnes réponses est perdue à la première erreur' })),
    [session],
  )
  const [b, setB] = useState(0)
  const [all, setAll] = useState<Attempt[]>([])
  const [st, setSt] = useState<BatchState>({ k: 0, answers: [], phase: 'ask', left: batches[0]?.seconds_each ?? 8 })
  const [busy, setBusy] = useState(false)
  const askedAt = useRef(Date.now())
  const batch = batches[b]
  const item = batch?.items[st.k]
  const views = useMemo(() => (item ? optionViews(item) : []), [item])
  const streak = currentStreak(all) + currentStreak(st.answers)
  const streakLost = st.answers.some((a) => !a.result?.correct)

  useEffect(() => {
    askedAt.current = Date.now()
  }, [b, st.k])

  const record = useCallback(
    async (v: OptionView | null) => {
      if (!item || !batch || busy) return
      setBusy(true)
      const ms = Date.now() - askedAt.current
      const ans = v ? v.id : 'timeout'
      let result: TrainerAnswer | null = null
      try {
        result = await api.trainerAnswer({ item_id: item.id, answer: ans, response_ms: ms, mode: 'pressure', ...(item.question.mode === 'rng' ? { rng_draw: item.question.rng ?? null } : {}) })
      } catch {
        result = null
      }
      const attempt: Attempt = { item, answer: ans, result, response_ms: ms, timeout: !v }
      setSt((s) => {
        const answers = [...s.answers, attempt]
        const nextK = s.k + 1
        return nextK >= batch.items.length ? { k: s.k, answers, phase: 'recap', left: 0 } : { k: nextK, answers, phase: 'ask', left: batch.seconds_each }
      })
      setBusy(false)
    },
    [item, batch, busy],
  )

  // chrono : 8 s par spot ; à zéro, le spot est compté « pas de réponse » (pire cas en EV)
  useEffect(() => {
    if (!batch || st.phase !== 'ask') return
    const t = setInterval(() => {
      setSt((s) => (s.phase === 'ask' ? { ...s, left: Math.max(0, s.left - 0.1) } : s))
    }, 100)
    return () => clearInterval(t)
  }, [batch, st.phase, st.k])

  useEffect(() => {
    if (st.phase === 'ask' && st.left <= 0 && !busy) void record(null)
  }, [st.left, st.phase, busy, record])

  const nextBatch = useCallback(() => {
    if (!batch) return
    const merged = [...all, ...st.answers]
    if (b + 1 >= batches.length) onDone(merged)
    else {
      setAll(merged)
      setB(b + 1)
      setSt({ k: 0, answers: [], phase: 'ask', left: batches[b + 1]?.seconds_each ?? 8 })
    }
  }, [batch, all, st.answers, b, batches, onDone])

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (isTyping(e)) return
      if (st.phase === 'recap') {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          nextBatch()
        }
        return
      }
      const v = optionForKey(views, e.key)
      if (v) {
        e.preventDefault()
        void record(v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [st.phase, views, record, nextBatch])

  if (!batch) return null
  const total = summarize([...all, ...st.answers])
  return (
    <>
      <div className="predecision-bar" role="status">
        <strong>Mode pression</strong> — lot {fmtNum(b + 1)} / {fmtNum(batches.length)} · {batch.stake_fr} · série <strong className={streakLost ? 'loss' : ''}>{fmtNum(streak)}</strong>
        {streakLost ? ' (perdue sur ce lot)' : ''} · EV perdue cumulée <strong>{fmtNum(total.ev_lost_total, 2)}{NBSP}BB</strong>
        <button type="button" className="btn btn-small" style={{ marginLeft: 'auto' }} onClick={onAbort}>
          Arrêter
        </button>
      </div>
      <p className="small muted">{batch.rule_fr} · {fmtNum(batch.seconds_each)} s par spot, {fmtNum(batch.seconds_total)} s pour le lot · enjeu = écart entre la meilleure et la pire option de chaque spot.</p>

      {st.phase === 'ask' && item && (
        <>
          <div className="pressure-strip" aria-label="spots du lot">
            {batch.items.map((it, i) => (
              <span key={it.id} className={`pressure-dot${i === st.k ? ' active' : i < st.k ? ' done' : ''}`}>
                {i + 1}
              </span>
            ))}
            <span className={`chrono${st.left <= 3 ? ' urgent' : ''}`} aria-live="polite">
              {st.left.toFixed(1)} s
            </span>
          </div>
          <div className="chrono-bar">
            <div className={`chrono-fill${st.left <= 3 ? ' urgent' : ''}`} style={{ width: `${(st.left / batch.seconds_each) * 100}%` }} />
          </div>
          <QuestionCard key={item.id} item={item} views={views} answered={null} onAnswer={(v) => void record(v)} compact />
        </>
      )}

      {st.phase === 'recap' && (
        <Section title={`Correction du lot ${fmtNum(b + 1)}`} aside={batch.stake_fr}>
          <div className="recap-grid">
            {st.answers.map((a) => (
              <div key={a.item.id}>
                <p className="small muted" style={{ marginTop: 0 }}>
                  {a.item.question.text}
                </p>
                {a.result ? <Reveal item={a.item} answer={a.answer} result={a.result} compact /> : <ErrorBox error="Réponse non enregistrée (API injoignable)." />}
              </div>
            ))}
          </div>
          <div className="btn-row" style={{ marginTop: '0.7rem' }}>
            <button type="button" className="btn btn-primary" onClick={nextBatch} autoFocus>
              {b + 1 >= batches.length ? 'Terminer la séance' : 'Lot suivant'} (Entrée)
            </button>
            <span className="small muted">
              EV perdue sur ce lot : {fmtNum(st.answers.reduce((s, a) => s + (a.result?.ev_lost_bb ?? 0), 0), 2)}{NBSP}BB pour {fmtNum(batch.stake_bb, 1)}{NBSP}BB en jeu
            </span>
          </div>
        </Section>
      )}
    </>
  )
}

// ----------------------------------------------------------------------------- fin de séance

function Summary({ attempts, mode, stats, onRestart }: { attempts: Attempt[]; mode: Mode; stats: TrainerStats | null; onRestart: () => void }) {
  const s: SessionSummary = summarize(attempts)
  const worst = [...attempts].filter((a) => (a.result?.ev_lost_bb ?? 0) > 0).sort((a, b) => (b.result?.ev_lost_bb ?? 0) - (a.result?.ev_lost_bb ?? 0)).slice(0, 5)
  const tone = s.grade === 'A' || s.grade === 'B' ? 'gain' : s.grade === 'C' ? 'accent' : 'loss'
  return (
    <>
      <Section title={`Séance terminée (${mode === 'pressure' ? 'mode pression' : 'mode normal'})`} aside="le score est l'EV perdue moyenne ; le taux de bonnes réponses est secondaire">
        {s.n === 0 ? (
          <Notice>Aucune question répondue.</Notice>
        ) : (
          <Tiles>
            <Tile label="EV perdue moyenne par question" value={`${fmtNum(s.ev_lost_mean, 2)}${NBSP}BB`} sub={`total ${fmtNum(s.ev_lost_total, 2)} BB sur ${fmtNum(s.n)} questions · seuil du cursus : < 0,20 BB`} tone={tone} />
            <Tile label="Note" value={s.grade ?? '—'} sub="A < 0,10 BB · B < 0,20 · C < 0,40 · D au-delà (mêmes bornes que l'API)" tone={tone} />
            <Tile label="Bonnes réponses (secondaire)" value={<Pct value={s.accuracy ?? 0} n={s.n} />} sub="objectif du cursus : ≥ 90 % sur 200 questions" tone="muted" />
            <Tile label="Meilleure série" value={fmtNum(s.best_streak)} sub={`série en cours : ${fmtNum(s.current_streak)}`} tone="muted" />
            <Tile label="Temps moyen de réponse" value={s.mean_ms === null ? '—' : `${fmtNum(s.mean_ms / 1000, 1)}${NBSP}s`} sub={mode === 'pressure' ? '8 s par spot en pression' : 'sans limite en mode normal'} tone="muted" />
          </Tiles>
        )}
        {worst.length > 0 && (
          <div className="panel" style={{ marginTop: '0.7rem' }}>
            <h3>Ce qui a coûté le plus</h3>
            <ul className="plain-list small">
              {worst.map((a) => (
                <li key={a.item.id}>
                  <span className="loss">−{fmtNum(a.result?.ev_lost_bb ?? 0, 2)}{NBSP}BB</span> · {a.item.question.text}
                  {a.item.question.hand_id ? (
                    <>
                      {' '}
                      <Link to={`/main/${a.item.question.hand_id}`}>revoir la main →</Link>
                    </>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        )}
        {stats && (
          <p className="small muted">
            {stats.daily.advice_fr}
            {stats.recent_grade ? ` · ${stats.recent_grade.label_fr}` : ''}
          </p>
        )}
        <div className="btn-row" style={{ marginTop: '0.7rem' }}>
          <button type="button" className="btn btn-primary" onClick={onRestart}>
            Nouvelle séance
          </button>
          <Link className="btn" to="/entraineur?tab=cursus">
            Voir le cursus
          </Link>
          <Link className="btn" to="/seance">
            Retour à la séance
          </Link>
        </div>
      </Section>
    </>
  )
}

// ============================================================================= cursus

function CursusTab() {
  const cur = useApi(() => api.trainerCurriculum(), [])
  const stats = useApi(() => api.trainerStats(), [])
  if (cur.loading || stats.loading) return <Loading />
  if (cur.error) return <ErrorBox error={cur.error} retry={cur.reload} />
  if (stats.error) return <ErrorBox error={stats.error} retry={stats.reload} />
  if (!cur.data || !stats.data) return null
  const c: Curriculum = cur.data
  const u = stats.data.unlock
  return (
    <>
      <p className="small muted">
        Déblocage d'un niveau : ≥ {fmtPct(c.unlock.min_accuracy)} de bonnes réponses <strong>et</strong> EV perdue moyenne &lt; {fmtNum(c.unlock.max_ev_lost_bb, 2)}{NBSP}BB sur les{' '}
        {fmtNum(c.unlock.window_questions)} dernières questions du niveau. Niveau courant : <strong>{CATEGORY_FR[stats.data.level] ?? stats.data.level}</strong>. {c.label} ({c.date}).
      </p>
      <div className="levels">
        {c.levels.map((l) => (
          <LevelCard key={l.key} level={l} status={u[l.key]} items={stats.data!.counts.by_category[l.key] ?? 0} unlock={c.unlock} />
        ))}
      </div>
      <p className="small muted">Source : {c.source}.</p>
    </>
  )
}

function LevelCard({ level, status, items, unlock }: { level: Curriculum['levels'][number]; status: TrainerUnlock | undefined; items: number; unlock: Curriculum['unlock'] }) {
  const st = status
  const badge = !st ? <span className="badge badge-weak">inconnu</span> : st.passed ? <span className="badge badge-gain">validé</span> : st.unlocked ? <span className="badge badge-accent">en cours</span> : <span className="badge badge-weak">verrouillé</span>
  const acc = st?.accuracy ?? null
  const ev = st?.ev_lost_mean ?? null
  return (
    <div className={`panel level${st && !st.unlocked ? ' locked' : ''}`}>
      <div className="leak-head">
        <strong>
          {level.level}. {level.name}
        </strong>
        {badge}
      </div>
      <p className="small">{level.description}</p>
      {st && (
        <>
          <div className="level-bar">
            <div className="small">
              Bonnes réponses : {acc === null ? '—' : <Pct value={acc} n={st.n} />} <span className="muted">(cible ≥ {fmtPct(unlock.min_accuracy)})</span>
            </div>
            <Progress value={acc ?? 0} target={unlock.min_accuracy} tone={acc !== null && acc >= unlock.min_accuracy ? 'gain' : 'accent'} label="bonnes réponses" />
          </div>
          <div className="level-bar">
            <div className="small">
              EV perdue moyenne : {ev === null ? '—' : `${fmtNum(ev, 2)}${NBSP}BB`} <span className="muted">(cible &lt; {fmtNum(unlock.max_ev_lost_bb, 2)} BB ; barre sur 0,40 BB)</span>
            </div>
            <Progress value={ev === null ? 0 : Math.min(1, ev / 0.4)} target={unlock.max_ev_lost_bb / 0.4} tone={ev !== null && ev < unlock.max_ev_lost_bb ? 'gain' : 'loss'} label="EV perdue moyenne" />
          </div>
          <div className="level-bar">
            <div className="small">
              Questions : {fmtNum(st.n)} / {fmtNum(st.window)} <Badge n={st.n} label="questions" />
            </div>
            <Progress value={st.window ? st.n / st.window : 0} tone="accent" label="questions répondues" />
          </div>
          <p className="small muted">{st.status_fr}</p>
        </>
      )}
      <p className="small muted">
        {fmtNum(items)} items disponibles · sources : {level.item_sources.map((s) => SOURCE_FR[s as keyof typeof SOURCE_FR] ?? s).join(', ')}
        {level.drill_kinds.length ? ` · drills : ${level.drill_kinds.map((k) => KIND_FR[k] ?? k).join(', ')}` : ''}
      </p>
    </div>
  )
}

// ============================================================================= transfert

function TransferTab() {
  const t = useApi(() => api.trainerTransfer(), [])
  const [onlyDrilled, setOnlyDrilled] = useState(false)
  const [showAll, setShowAll] = useState(false)
  if (t.loading) return <Loading />
  if (t.error) return <ErrorBox error={t.error} retry={t.reload} />
  const rows = (t.data?.rows ?? []).filter((r) => !onlyDrilled || r.drill_n > 0)
  const shown = showAll ? rows : rows.slice(0, 40)
  return (
    <>
      <p className="small muted">
        Par nœud : EV perdue moyenne en drill contre écart d'EV moyen de tes vraies mains sur le même nœud. Une fuite est corrigée quand les deux baissent ; « pas de transfert » = drill propre, vraies mains encore coûteuses.
      </p>
      <label className="small" style={{ display: 'inline-flex', gap: '0.4rem', alignItems: 'center', margin: '0.3rem 0 0.6rem' }}>
        <input type="checkbox" checked={onlyDrilled} onChange={(e) => setOnlyDrilled(e.target.checked)} /> seulement les nœuds déjà entraînés
      </label>
      {rows.length === 0 ? (
        <p className="muted">Aucun nœud à afficher.</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Nœud</th>
                <th className="num">Drill : n</th>
                <th className="num">Drill : EV perdue moy.</th>
                <th className="num">Vraies mains : n</th>
                <th className="num">Vraies mains : écart moy.</th>
                <th className="num">Écart</th>
                <th>Lecture</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.node_key} title={r.node_key}>
                  <td style={{ whiteSpace: 'normal' }}>{nodeKeyFr(r.node_key)}</td>
                  <td className="num">
                    {fmtNum(r.drill_n)} {r.drill_n > 0 && <Badge n={r.drill_n} label="questions" />}
                  </td>
                  <td className="num">{r.drill_ev_lost_mean === null ? '—' : `${fmtNum(r.drill_ev_lost_mean, 2)} BB`}</td>
                  <td className="num">
                    {fmtNum(r.real_n)} <Badge n={r.real_n} label="décisions" />
                  </td>
                  <td className="num">{r.real_delta_ev_mean === null ? '—' : `${fmtNum(r.real_delta_ev_mean, 2)} BB`}</td>
                  <td className="num">{r.gap_bb === null ? '—' : `${fmtSigned(r.gap_bb, 2)} BB`}</td>
                  <td style={{ whiteSpace: 'normal' }}>
                    <span className={`badge ${r.verdict_fr.startsWith('transfert') ? 'badge-gain' : r.verdict_fr.startsWith('fuite') ? 'badge-loss' : r.verdict_fr.startsWith('pas') ? 'badge-warn' : 'badge-weak'}`}>{r.verdict_fr}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rows.length > shown.length && (
        <button type="button" className="btn btn-small" style={{ marginTop: '0.5rem' }} onClick={() => setShowAll(true)}>
          Voir les {fmtNum(rows.length - shown.length)} autres nœuds
        </button>
      )}
    </>
  )
}

