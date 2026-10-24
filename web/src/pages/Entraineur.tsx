import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError, type Curriculum, type TrainerAnswer, type TrainerStats, type TrainerUnlock } from '../api'
import { apiTable, itemTable, type TrainerItemT, type TrainerSessionT } from '../apiTable'
import { useApi } from '../useApi'
import { fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { ErrorBox, Loading, Notice, Pct } from '../components/ui'
import { nodeKeyFr } from '../decisionText'
import { savePreMode } from '../preDecision'
import type { TableState } from '../tableTypes'
import { PokerTable } from '../components/table/PokerTable'
import { ActionBar } from '../components/table/ActionBar'
import { HandHistory } from '../components/table/HandHistory'
import { RevealPanel } from '../components/table/RevealPanel'
import { SPEEDS, useTimeline } from '../components/table/useTimeline'
import { buildFrames, firstVoluntary } from '../components/table/replay'
import { CATEGORY_FR, KIND_FR, POSITION_FR, SOURCE_FR, VILLAIN_FR, currentStreak, optionsOf, rngView, summarize, type Attempt, type SessionSummary } from '../trainerText'

type Tab = 'seance' | 'cursus' | 'transfert'
type Mode = 'normal' | 'pressure'
type Phase = { kind: 'setup' } | { kind: 'running'; session: TrainerSessionT; mode: Mode; themeLabel: string | null } | { kind: 'done'; attempts: Attempt[]; mode: Mode }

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
      <PressureRunner key="p" session={phase.session} themeLabel={phase.themeLabel} onDone={(attempts) => setPhase({ kind: 'done', attempts, mode: 'pressure' })} onAbort={() => setPhase({ kind: 'setup' })} />
    ) : (
      <Runner key="n" session={phase.session} themeLabel={phase.themeLabel} onDone={(attempts) => setPhase({ kind: 'done', attempts, mode: 'normal' })} onAbort={() => setPhase({ kind: 'setup' })} />
    )
  }
  if (phase.kind === 'done') {
    return <Summary attempts={phase.attempts} mode={phase.mode} stats={stats.data} onRestart={() => setPhase({ kind: 'setup' })} />
  }
  return (
    <Setup
      defaultN={N_CHOICES.includes(nParam) ? nParam : nParam > 0 ? Math.min(100, nParam) : 30}
      fromWarmup={nParam > 0}
      stats={stats.data}
      statsError={stats.error}
      onStart={(session, mode, themeLabel) => setPhase({ kind: 'running', session, mode, themeLabel })}
    />
  )
}

function Setup({ defaultN, fromWarmup, stats, statsError, onStart }: { defaultN: number; fromWarmup: boolean; stats: TrainerStats | null; statsError: ApiError | null; onStart: (s: TrainerSessionT, mode: Mode, themeLabel: string | null) => void }) {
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
      const s = await apiTable.trainerSession({ n, mode: mode === 'pressure' ? 'pressure' : 'normal', category: category || undefined })
      if (s.items.length === 0) setEmpty(true)
      else onStart(s, mode, theme.data?.label ?? null)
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
      {statsError && <ErrorBox error={statsError} />}
      {d && (
        <div className="ts-head" role="status">
          <span className="ts-title">Aujourd'hui</span>
          <span className="ts-stat">
            <small>questions</small>
            <b>
              {fmtNum(d.today_items)} <span className="rv-muted">/ objectif {d.target_min}–{d.target_max}</span>
            </b>
          </span>
          <span className="ts-stat">
            <small>EV perdue moy. ({fmtNum(d.period_days)} j)</small>
            <b className={d.ev_lost_mean !== null && d.ev_lost_mean < 0.2 ? 'gain' : ''}>{d.ev_lost_mean === null ? '—' : `${fmtNum(d.ev_lost_mean, 2)}${NBSP}BB`}</b>
          </span>
          {stats?.recent_grade && (
            <span className="ts-stat">
              <small>note (200 dernières)</small>
              <b>{stats.recent_grade.grade ?? '—'}</b>
            </span>
          )}
          <span className="ts-stat">
            <small>items disponibles</small>
            <b>{fmtNum(stats?.counts.active ?? 0)}</b>
          </span>
          {theme.data?.label && (
            <span className="ts-pill accent" title="thème de la semaine">
              thème : {theme.data.label}
            </span>
          )}
          <span className="spacer" />
          <span className="rv-muted">{d.advice_fr}</span>
        </div>
      )}

      <div className="setup">
        <button type="button" className={`mode-opt${mode === 'normal' ? ' active' : ''}`} onClick={() => setMode('normal')}>
          <strong>Normal</strong>
          <span>Un spot à la fois, à la table : la main se rejoue, tu agis, puis la correction (EV perdue, meilleure option, source).</span>
        </button>
        <button type="button" className={`mode-opt${mode === 'pressure' ? ' active' : ''}`} onClick={() => setMode('pressure')}>
          <strong>Pression</strong>
          <span>Lots de 2–4 spots, 8 s par spot après la relecture éclair, enjeu affiché, série perdue à la première erreur. Correction après chaque lot.</span>
        </button>
        <button type="button" className="mode-opt" onClick={goPreDecision}>
          <strong>Pré-décision (replayer) →</strong>
          <span>Tes vraies mains s'arrêtent avant chaque décision ; tu réponds à la table, puis tu vois. {theme.data?.label ? `Ouvre un exemple du thème « ${theme.data.label} ».` : 'Ouvre la liste des parties.'}</span>
        </button>
      </div>
      <form
        className="setup-row"
        onSubmit={(e) => {
          e.preventDefault()
          void start()
        }}
      >
        <label>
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
        <label>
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
        <button type="submit" className="rv-next" disabled={busy}>
          {busy ? 'Préparation…' : mode === 'pressure' ? 'Commencer en pression' : 'Commencer'}
        </button>
      </form>
      {error && <ErrorBox error={error} />}
      {empty && <Notice tone="warn">Aucun item disponible pour ce choix : élargis le niveau ou lance un import (les items se régénèrent à chaque import).</Notice>}
      <p className="rv-muted">
        À la table : <span className="kbd">F</span> se coucher · <span className="kbd">C</span> parole / suivre · <span className="kbd">R</span> miser / relancer (puis <span className="kbd">1</span>…<span className="kbd">3</span> ou flèches pour la taille) ·{' '}
        <span className="kbd">A</span> tapis · <span className="kbd">Espace</span> passer l'animation · <span className="kbd">Entrée</span> suivant · <span className="kbd">Échap</span> passer la question.
      </p>
    </>
  )
}

// ----------------------------------------------------------------------------- en-tête de séance

function SessionHead({ title, mode, themeLabel, k, n, sum, streak, streakLost, extra, onAbort }: { title: string; mode: Mode; themeLabel: string | null; k: number; n: number; sum: SessionSummary; streak: number; streakLost?: boolean; extra?: ReactNode; onAbort: () => void }) {
  return (
    <div className="ts-head" role="status">
      <span className="ts-title">{title}</span>
      <span className={`ts-pill ${mode === 'pressure' ? 'bad' : 'accent'}`}>{mode === 'pressure' ? 'pression' : 'normal'}</span>
      {themeLabel && (
        <span className="ts-pill" title={`thème de la semaine : ${themeLabel}`}>
          thème : {themeLabel}
        </span>
      )}
      <span className="ts-count" title="question en cours / total">
        {fmtNum(k)} / {fmtNum(n)}
      </span>
      <span className="ts-stat">
        <small>EV perdue cumulée</small>
        <b>
          {fmtNum(sum.ev_lost_total, 2)}
          {NBSP}BB{sum.n > 0 ? <span className="rv-muted"> (moy. {fmtNum(sum.ev_lost_mean, 2)})</span> : null}
        </b>
      </span>
      <span className="ts-stat">
        <small>série</small>
        <b className={streakLost ? 'loss' : ''}>
          {fmtNum(streak)}
          {streakLost ? ' (perdue)' : ''}
        </b>
      </span>
      {extra}
      <span className="spacer" />
      <button type="button" className="rv-small-btn" onClick={onAbort}>
        Arrêter
      </button>
    </div>
  )
}

// ----------------------------------------------------------------------------- un item à la table

interface Current {
  answer: string
  result: TrainerAnswer | null
  error: string | null
  busy: boolean
}

interface SceneProps {
  item: TrainerItemT
  current: Current | null
  onChoose: (optionId: string, ms: number) => void
  onSkip?: () => void
  onNext?: () => void
  nextLabel?: string
  /** Mode pression : chrono (s) qui démarre une fois la main rejouée. */
  seconds?: number
  fast?: boolean
}

function ItemScene(p: SceneProps) {
  const table = itemTable(p.item)
  return table ? <TableScene {...p} table={table} /> : <PopulationScene {...p} />
}

function useCountdown(seconds: number | undefined, armed: boolean, onZero: () => void): number {
  const [left, setLeft] = useState(seconds ?? 0)
  const fired = useRef(false)
  useEffect(() => {
    if (!seconds || !armed) return
    const t = setInterval(() => setLeft((l) => Math.max(0, l - 0.1)), 100)
    return () => clearInterval(t)
  }, [seconds, armed])
  useEffect(() => {
    if (seconds && armed && left <= 0 && !fired.current) {
      fired.current = true
      onZero()
    }
  }, [left, seconds, armed, onZero])
  return left
}

function TableScene({ item, table, current, onChoose, onSkip, onNext, nextLabel, seconds, fast }: SceneProps & { table: TableState }) {
  const frames = useMemo(() => buildFrames(table), [table])
  const tl = useTimeline(frames, { start: firstVoluntary(frames), autoplay: true, speedBoost: fast ? 2.5 : 1 })
  const options = useMemo(() => optionsOf(item), [item])
  const ready = tl.atEnd
  const askedAt = useRef<number | null>(null)
  useEffect(() => {
    if (ready && askedAt.current === null) askedAt.current = Date.now()
  }, [ready])
  const onZero = useCallback(() => onChoose('timeout', (seconds ?? 0) * 1000), [onChoose, seconds])
  const left = useCountdown(seconds, ready && !current, onZero)
  const choose = useCallback(
    (id: string) => {
      if (current) return
      onChoose(id, askedAt.current ? Date.now() - askedAt.current : 0)
    },
    [current, onChoose],
  )

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (isTyping(e) || e.defaultPrevented) return
      if (!ready) {
        if (e.key === ' ' || e.key === 'Enter' || e.key === 'Escape') {
          e.preventDefault()
          tl.skipToEnd()
        }
        return
      }
      if (current?.result && (e.key === 'Enter' || e.key === ' ')) {
        e.preventDefault()
        onNext?.()
        return
      }
      if (!current && e.key === 'Escape' && onSkip) {
        e.preventDefault()
        onSkip()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ready, current, tl, onNext, onSkip])

  const hero = table.seats.find((s) => s.is_hero)
  const q = item.question
  const showText = item.source === 'preflop'
  return (
    <div className="ts-layout">
      <div className="ts-main">
        <PokerTable
          frame={tl.frame}
          timer={seconds && ready && !current ? { left, total: seconds } : null}
          overlay={
            !ready ? (
              <>
                <span>La main se rejoue…</span>
                <button type="button" onClick={tl.skipToEnd}>
                  Passer l'animation
                </button>
                <select value={tl.speed} onChange={(e) => tl.setSpeed(Number(e.target.value))} aria-label="vitesse de l'animation">
                  {SPEEDS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </>
            ) : undefined
          }
        />
        <ActionBar
          options={options}
          active={ready && !current}
          onChoose={choose}
          chosen={current?.answer ?? null}
          toCallBb={table.to_call_bb}
          bb={table.level.bb}
          rng={rngView(item, options)}
          waitText={ready ? undefined : "La main se rejoue — Espace pour passer l'animation."}
        />
        {showText && <p className="rv-muted" style={{ textAlign: 'center', margin: '8px 0 0' }}>{q.text}</p>}
        {ready && !current && onSkip && (
          <p className="rv-muted" style={{ textAlign: 'center', margin: '6px 0 0' }}>
            Passer cette question (non comptée) : <span className="kbd">Échap</span>
          </p>
        )}
      </div>
      <div className="ts-side">
        {current?.busy && <Loading text="Correction…" />}
        {current?.error && <ErrorBox error={current.error} />}
        {current?.result ? <RevealPanel item={item} answer={current.answer} result={current.result} options={options} onNext={onNext} nextLabel={nextLabel} /> : <SituationCard item={item} table={table} />}
        <HandHistory frame={tl.frame} pending={ready && !current ? (hero?.name ?? table.hero) : null} openAll={!!current?.result} />
      </div>
    </div>
  )
}

/** Petite carte « ce que tu dois savoir » pendant la question : source, type de drill, hypothèse d'adversaire, garde-fou. */
function SituationCard({ item, table }: { item: TrainerItemT; table: TableState }) {
  const q = item.question
  const vt = q.villain_type ? (VILLAIN_FR[q.villain_type] ?? q.villain_type) : null
  const note = table.note ?? q.hypothesis
  return (
    <div className="rv">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 6 }}>
        <span className="ts-pill accent">{SOURCE_FR[item.source] ?? item.source}</span>
        <span className="ts-pill">{CATEGORY_FR[item.category] ?? item.category}</span>
        {q.kind && KIND_FR[q.kind] && <span className="ts-pill">{KIND_FR[q.kind]}</span>}
        {q.mode === 'rng' && <span className="ts-pill warn">nœud mixte (RNG)</span>}
        {q.series && (
          <span className="ts-pill accent">
            transition {q.series.step}/{q.series.of}
          </span>
        )}
        {item.sm2_reps > 0 && <span className="ts-pill">révision n° {item.sm2_reps + 1}</span>}
      </div>
      <dl className="rv-kv">
        {(vt || note) && (
          <>
            <dt>Adversaire</dt>
            <dd>
              {vt}
              {vt && note ? ' — ' : ''}
              {note}
            </dd>
          </>
        )}
        {q.eff_stack_bb !== null && q.eff_stack_bb !== undefined && (
          <>
            <dt>Tapis effectif</dt>
            <dd>
              {fmtNum(q.eff_stack_bb, 1)}
              {NBSP}BB{q.depth_band ? ` (bande ${q.depth_band})` : ''}
            </dd>
          </>
        )}
        {q.guardrail && (
          <>
            <dt>Garde-fou</dt>
            <dd>
              <span className="rv-badge warn" style={{ marginLeft: 0 }}>
                {q.guardrail}
              </span>
            </dd>
          </>
        )}
        {table.played_at && (
          <>
            <dt>Main</dt>
            <dd>une de tes mains réelles (adversaires anonymisés)</dd>
          </>
        )}
      </dl>
    </div>
  )
}

/** Drill « population » (pas de table) : question à choix, trois pourcentages en gros boutons, puis la valeur mesurée. */
function PopulationScene({ item, current, onChoose, onSkip, onNext, nextLabel, seconds }: SceneProps) {
  const options = useMemo(() => optionsOf(item), [item])
  const askedAt = useRef(Date.now())
  const onZero = useCallback(() => onChoose('timeout', (seconds ?? 0) * 1000), [onChoose, seconds])
  const left = useCountdown(seconds, !current, onZero)
  const q = item.question
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (isTyping(e) || e.defaultPrevented) return
      if (current?.result && (e.key === 'Enter' || e.key === ' ')) {
        e.preventDefault()
        onNext?.()
      } else if (!current && e.key === 'Escape' && onSkip) {
        e.preventDefault()
        onSkip()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [current, onNext, onSkip])
  const ctx = [
    q.stake ? fmtStake(q.stake) : null,
    q.players ? (q.players === 2 ? 'tête-à-tête' : `${q.players} joueurs`) : null,
    q.position ? POSITION_FR[q.position] ?? q.position : null,
    q.depth_band ? `tapis ${q.depth_band}${NBSP}BB` : null,
    q.villain_type ? `population ${VILLAIN_FR[q.villain_type] ?? q.villain_type}` : null,
  ].filter(Boolean)
  return (
    <div className="pop-layout">
      <div>
        <div className="pop-card">
          <p className="pop-context">
            <span className="ts-pill accent">{SOURCE_FR[item.source] ?? item.source}</span> {ctx.join(' · ')}
          </p>
          <p className="pop-q">{q.text}</p>
          <ActionBar options={options} active={!current} onChoose={(id) => onChoose(id, Date.now() - askedAt.current)} chosen={current?.answer ?? null} toCallBb={0} bb={null} />
          {seconds && !current ? (
            <p className={`rv-muted${left <= 3 ? ' loss' : ''}`} style={{ marginTop: 8 }}>
              {left.toFixed(1)} s
            </p>
          ) : null}
          {!current && onSkip && (
            <p className="rv-muted" style={{ marginTop: 8 }}>
              Touches <span className="kbd">1</span> <span className="kbd">2</span> <span className="kbd">3</span> · passer : <span className="kbd">Échap</span>
            </p>
          )}
        </div>
      </div>
      <div>
        {current?.busy && <Loading text="Correction…" />}
        {current?.error && <ErrorBox error={current.error} />}
        {current?.result && <RevealPanel item={item} answer={current.answer} result={current.result} options={options} onNext={onNext} nextLabel={nextLabel} />}
      </div>
    </div>
  )
}

// ----------------------------------------------------------------------------- séance normale

function Runner({ session, themeLabel, onDone, onAbort }: { session: TrainerSessionT; themeLabel: string | null; onDone: (a: Attempt[]) => void; onAbort: () => void }) {
  const items = session.items
  const [idx, setIdx] = useState(0)
  const [attempts, setAttempts] = useState<Attempt[]>([])
  const [current, setCurrent] = useState<Current | null>(null)
  const item = items[idx]

  const choose = useCallback(
    async (id: string, ms: number) => {
      if (!item || current) return
      setCurrent({ answer: id, result: null, error: null, busy: true })
      try {
        const r = await api.trainerAnswer({ item_id: item.id, answer: id, response_ms: ms, mode: 'normal', ...(item.question.mode === 'rng' ? { rng_draw: item.question.rng ?? null } : {}) })
        setCurrent({ answer: id, result: r, error: null, busy: false })
        setAttempts((a) => [...a, { item, answer: id, result: r, response_ms: ms }])
      } catch (e) {
        setCurrent({ answer: id, result: null, error: errMsg(e), busy: false })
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
      window.scrollTo({ top: 0 })
    }
  }, [current, idx, items.length, attempts, onDone])

  if (!item) return null
  const sum = summarize(attempts)
  return (
    <>
      <SessionHead title="Séance" mode="normal" themeLabel={themeLabel} k={idx + 1} n={items.length} sum={sum} streak={currentStreak(attempts)} onAbort={onAbort} extra={<span className="rv-muted">{fmtNum(session.due)} à réviser · {fmtNum(session.new)} nouveaux</span>} />
      <ItemScene key={item.id} item={item} current={current} onChoose={(id, ms) => void choose(id, ms)} onSkip={current ? undefined : next} onNext={next} nextLabel={idx + 1 >= items.length ? 'Terminer la séance' : 'Question suivante'} />
    </>
  )
}

// ----------------------------------------------------------------------------- mode pression

type BatchT = NonNullable<TrainerSessionT['batches']>[number]

interface BatchState {
  k: number
  answers: Attempt[]
  phase: 'ask' | 'recap'
}

function chunk<T>(arr: T[], size: number): T[][] {
  const out: T[][] = []
  for (let i = 0; i < arr.length; i += size) out.push(arr.slice(i, i + size))
  return out
}

function PressureRunner({ session, themeLabel, onDone, onAbort }: { session: TrainerSessionT; themeLabel: string | null; onDone: (a: Attempt[]) => void; onAbort: () => void }) {
  const batches: BatchT[] = useMemo(
    () =>
      session.batches && session.batches.length > 0
        ? session.batches
        : chunk(session.items, 3).map((items) => ({ items, seconds_each: 8, seconds_total: 8 * items.length, stake_bb: 0, stake_fr: 'enjeu : —', streak_at_risk: true, rule_fr: 'série à risque : ta série de bonnes réponses est perdue à la première erreur' })),
    [session],
  )
  const [b, setB] = useState(0)
  const [all, setAll] = useState<Attempt[]>([])
  const [st, setSt] = useState<BatchState>({ k: 0, answers: [], phase: 'ask' })
  const [lock, setLock] = useState<Current | null>(null)
  const batch = batches[b]
  const item = batch?.items[st.k]
  const streak = currentStreak(all) + currentStreak(st.answers)
  const streakLost = st.answers.some((a) => !a.result?.correct)

  const record = useCallback(
    async (id: string, ms: number) => {
      if (!item || !batch || lock) return
      setLock({ answer: id, result: null, error: null, busy: true })
      let result: TrainerAnswer | null = null
      try {
        result = await api.trainerAnswer({ item_id: item.id, answer: id, response_ms: ms, mode: 'pressure', ...(item.question.mode === 'rng' ? { rng_draw: item.question.rng ?? null } : {}) })
      } catch {
        result = null
      }
      const attempt: Attempt = { item, answer: id, result, response_ms: ms, timeout: id === 'timeout' }
      setSt((s) => {
        const answers = [...s.answers, attempt]
        const nextK = s.k + 1
        return nextK >= batch.items.length ? { k: s.k, answers, phase: 'recap' } : { k: nextK, answers, phase: 'ask' }
      })
      setLock(null)
    },
    [item, batch, lock],
  )

  const nextBatch = useCallback(() => {
    if (!batch) return
    const merged = [...all, ...st.answers]
    if (b + 1 >= batches.length) onDone(merged)
    else {
      setAll(merged)
      setB(b + 1)
      setSt({ k: 0, answers: [], phase: 'ask' })
      window.scrollTo({ top: 0 })
    }
  }, [batch, all, st.answers, b, batches, onDone])

  useEffect(() => {
    if (st.phase !== 'recap') return
    function onKey(e: KeyboardEvent) {
      if (isTyping(e)) return
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        nextBatch()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [st.phase, nextBatch])

  if (!batch) return null
  const total = summarize([...all, ...st.answers])
  const done = all.length + st.answers.length
  return (
    <>
      <SessionHead
        title="Mode pression"
        mode="pressure"
        themeLabel={themeLabel}
        k={Math.min(session.items.length, done + (st.phase === 'ask' ? 1 : 0))}
        n={session.items.length}
        sum={total}
        streak={streak}
        streakLost={streakLost}
        onAbort={onAbort}
        extra={
          <>
            <span className="ts-pill warn" title={batch.rule_fr}>
              lot {fmtNum(b + 1)} / {fmtNum(batches.length)} · {batch.stake_fr}
            </span>
            {st.phase === 'ask' && (
              <span className="rv-muted" aria-label="spots du lot">
                {batch.items.map((it, i) => (
                  <span key={it.id} className={`ts-pill${i === st.k ? ' accent' : ''}`} style={{ marginRight: 3, opacity: i < st.k ? 0.5 : 1 }}>
                    {i + 1}
                  </span>
                ))}
              </span>
            )}
          </>
        }
      />
      {st.phase === 'ask' && item && <ItemScene key={item.id} item={item} current={lock} onChoose={(id, ms) => void record(id, ms)} seconds={batch.seconds_each} fast />}

      {st.phase === 'recap' && (
        <div>
          <h2 style={{ fontSize: '1.05rem', margin: '4px 0 8px' }}>
            Correction du lot {fmtNum(b + 1)} <span className="rv-muted">— {batch.stake_fr} · EV perdue sur ce lot : {fmtNum(st.answers.reduce((s, a) => s + (a.result?.ev_lost_bb ?? 0), 0), 2)}{NBSP}BB</span>
          </h2>
          <div className="cards-grid" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))' }}>
            {st.answers.map((a) => (
              <div key={a.item.id}>
                <p className="rv-muted" style={{ margin: '0 0 4px' }}>
                  {a.item.question.text}
                </p>
                {a.result ? <RevealPanel item={a.item} answer={a.answer} result={a.result} options={optionsOf(a.item)} compact /> : <ErrorBox error="Réponse non enregistrée (API injoignable)." />}
              </div>
            ))}
          </div>
          <div className="rv-actions">
            <button type="button" className="rv-next" onClick={nextBatch} autoFocus>
              {b + 1 >= batches.length ? 'Terminer la séance' : 'Lot suivant'} <span className="kbd">Entrée</span>
            </button>
          </div>
        </div>
      )}
    </>
  )
}

// ----------------------------------------------------------------------------- fin de séance

function Summary({ attempts, mode, stats, onRestart }: { attempts: Attempt[]; mode: Mode; stats: TrainerStats | null; onRestart: () => void }) {
  const s: SessionSummary = summarize(attempts)
  const worst = [...attempts].filter((a) => (a.result?.ev_lost_bb ?? 0) > 0).sort((a, b) => (b.result?.ev_lost_bb ?? 0) - (a.result?.ev_lost_bb ?? 0)).slice(0, 5)
  const tone = s.grade === 'A' || s.grade === 'B' ? 'good' : s.grade === 'C' ? 'warn' : 'bad'
  return (
    <div>
      <div className="ts-head">
        <span className="ts-title">Séance terminée</span>
        <span className={`ts-pill ${mode === 'pressure' ? 'bad' : 'accent'}`}>{mode === 'pressure' ? 'pression' : 'normal'}</span>
        <span className="rv-muted">le score est l'EV perdue moyenne ; le taux de bonnes réponses est secondaire</span>
      </div>
      {s.n === 0 ? (
        <Notice>Aucune question répondue.</Notice>
      ) : (
        <div className="sum-grid">
          <div className="sum-tile hero">
            <small>EV perdue moyenne par question</small>
            <div className={`v ${tone}`}>
              {fmtNum(s.ev_lost_mean, 2)}
              {NBSP}BB
            </div>
            <div className="sub">
              total {fmtNum(s.ev_lost_total, 2)}{NBSP}BB sur {fmtNum(s.n)} questions · seuil du cursus : &lt; 0,20{NBSP}BB
            </div>
          </div>
          <div className="sum-tile">
            <small>Note</small>
            <div className={`v ${tone}`}>{s.grade ?? '—'}</div>
            <div className="sub">A &lt; 0,10 · B &lt; 0,20 · C &lt; 0,40 · D au-delà</div>
          </div>
          <div className="sum-tile">
            <small>Bonnes réponses (secondaire)</small>
            <div className="v" style={{ fontSize: '1.1rem' }}>
              <Pct value={s.accuracy ?? 0} n={s.n} />
            </div>
            <div className="sub">cible du cursus : ≥ 90 % sur 200</div>
          </div>
          <div className="sum-tile">
            <small>Série</small>
            <div className="v">{fmtNum(s.best_streak)}</div>
            <div className="sub">meilleure de la séance · en cours : {fmtNum(s.current_streak)}</div>
          </div>
          <div className="sum-tile">
            <small>Temps moyen de réponse</small>
            <div className="v">{s.mean_ms === null ? '—' : `${fmtNum(s.mean_ms / 1000, 1)}${NBSP}s`}</div>
            <div className="sub">{mode === 'pressure' ? '8 s par spot en pression' : 'compté une fois la main rejouée'}</div>
          </div>
        </div>
      )}
      {worst.length > 0 && (
        <div className="rv">
          <strong>À revoir (ce qui a coûté le plus)</strong>
          <ul className="rp-list" style={{ marginTop: 6 }}>
            {worst.map((a) => (
              <li key={a.item.id} style={{ padding: '5px 0' }}>
                <span className="loss" style={{ fontWeight: 700 }}>
                  −{fmtNum(a.result?.ev_lost_bb ?? 0, 2)}
                  {NBSP}BB
                </span>{' '}
                · {a.item.question.text}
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
        <p className="rv-muted" style={{ marginTop: 8 }}>
          {stats.daily.advice_fr}
          {stats.recent_grade ? ` · ${stats.recent_grade.label_fr}` : ''}
        </p>
      )}
      <div className="rv-actions">
        <button type="button" className="rv-next" onClick={onRestart}>
          Nouvelle séance
        </button>
        <Link className="rv-small-btn" to="/entraineur?tab=cursus">
          Voir le cursus
        </Link>
        <Link className="rv-small-btn" to="/seance">
          Retour à la séance
        </Link>
      </div>
    </div>
  )
}

// ============================================================================= cursus

function MiniBar({ label, value, frac, target, tone }: { label: ReactNode; value: ReactNode; frac: number; target?: number; tone?: 'good' | 'bad' | '' }) {
  const f = Math.max(0, Math.min(1, frac))
  return (
    <div className="mini-bar">
      <div className="lbl">
        <span>{label}</span>
        <span>{value}</span>
      </div>
      <div className="track" role="progressbar" aria-valuenow={Math.round(f * 100)} aria-valuemin={0} aria-valuemax={100}>
        <div className={`fill ${tone ?? ''}`} style={{ width: `${f * 100}%` }} />
        {target !== undefined && <div className="mark" style={{ left: `${Math.max(0, Math.min(1, target)) * 100}%` }} />}
      </div>
    </div>
  )
}

function relText(n: number): string {
  return n < 30 ? 'peu fiable' : n < 100 ? 'tendance' : 'fiable'
}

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
      <p className="rv-muted">
        Déblocage d'un niveau : ≥ {fmtPct(c.unlock.min_accuracy)} de bonnes réponses <strong>et</strong> EV perdue moyenne &lt; {fmtNum(c.unlock.max_ev_lost_bb, 2)}{NBSP}BB sur les{' '}
        {fmtNum(c.unlock.window_questions)} dernières questions du niveau. Niveau courant : <strong>{CATEGORY_FR[stats.data.level] ?? stats.data.level}</strong>. {c.label} ({c.date}).
      </p>
      <div className="cards-grid">
        {c.levels.map((l) => (
          <LevelCard key={l.key} level={l} status={u[l.key]} items={stats.data!.counts.by_category[l.key] ?? 0} unlock={c.unlock} />
        ))}
      </div>
      <p className="rv-muted">Source : {c.source}.</p>
    </>
  )
}

function LevelCard({ level, status, items, unlock }: { level: Curriculum['levels'][number]; status: TrainerUnlock | undefined; items: number; unlock: Curriculum['unlock'] }) {
  const st = status
  const pill = !st ? <span className="ts-pill">inconnu</span> : st.passed ? <span className="ts-pill good">validé</span> : st.unlocked ? <span className="ts-pill accent">en cours</span> : <span className="ts-pill">verrouillé</span>
  const acc = st?.accuracy ?? null
  const ev = st?.ev_lost_mean ?? null
  return (
    <div className={`mini-card${st && !st.unlocked ? ' locked' : ''}`}>
      <h4>
        <span>
          {level.level}. {level.name}
        </span>
        {pill}
      </h4>
      <p className="rv-muted">{level.description}</p>
      {st && (
        <>
          <MiniBar
            label={<>Bonnes réponses (cible ≥ {fmtPct(unlock.min_accuracy)})</>}
            value={acc === null ? '—' : <Pct value={acc} n={st.n} />}
            frac={acc ?? 0}
            target={unlock.min_accuracy}
            tone={acc !== null && acc >= unlock.min_accuracy ? 'good' : ''}
          />
          <MiniBar
            label={<>EV perdue moyenne (cible &lt; {fmtNum(unlock.max_ev_lost_bb, 2)} BB, barre sur 0,40)</>}
            value={ev === null ? '—' : `${fmtNum(ev, 2)}${NBSP}BB`}
            frac={ev === null ? 0 : ev / 0.4}
            target={unlock.max_ev_lost_bb / 0.4}
            tone={ev !== null && ev < unlock.max_ev_lost_bb ? 'good' : 'bad'}
          />
          <MiniBar label="Questions répondues" value={`${fmtNum(st.n)} / ${fmtNum(st.window)} (${relText(st.n)})`} frac={st.window ? st.n / st.window : 0} tone="" />
          <p className="rv-muted">{st.status_fr}</p>
        </>
      )}
      <p className="rv-muted">
        {fmtNum(items)} items · sources : {level.item_sources.map((s) => SOURCE_FR[s as keyof typeof SOURCE_FR] ?? s).join(', ')}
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
  const shown = showAll ? rows : rows.slice(0, 24)
  const verdictTone = (v: string) => (v.startsWith('transfert') ? 'good' : v.startsWith('fuite') ? 'bad' : v.startsWith('pas') ? 'warn' : '')
  return (
    <>
      <p className="rv-muted">
        Par nœud : EV perdue moyenne en drill contre écart d'EV moyen de tes vraies mains sur le même nœud. Une fuite est corrigée quand les deux baissent ; « pas de transfert » = drill propre, vraies mains encore
        coûteuses. Barres sur 1 BB.
      </p>
      <label className="rv-muted" style={{ display: 'inline-flex', gap: 6, alignItems: 'center', margin: '4px 0 10px' }}>
        <input type="checkbox" checked={onlyDrilled} onChange={(e) => setOnlyDrilled(e.target.checked)} /> seulement les nœuds déjà entraînés
      </label>
      {rows.length === 0 ? (
        <p className="rv-muted">Aucun nœud à afficher.</p>
      ) : (
        <div className="cards-grid">
          {shown.map((r) => (
            <div key={r.node_key} className="mini-card" title={r.node_key}>
              <h4>
                <span>{nodeKeyFr(r.node_key)}</span>
                <span className={`ts-pill ${verdictTone(r.verdict_fr)}`}>{r.verdict_fr}</span>
              </h4>
              <MiniBar
                label={<>Drill : EV perdue moy. (n = {fmtNum(r.drill_n)}, {relText(r.drill_n)})</>}
                value={r.drill_ev_lost_mean === null ? '—' : `${fmtNum(r.drill_ev_lost_mean, 2)}${NBSP}BB`}
                frac={(r.drill_ev_lost_mean ?? 0) / 1}
                tone={r.drill_ev_lost_mean !== null && r.drill_ev_lost_mean < 0.2 ? 'good' : r.drill_ev_lost_mean !== null && r.drill_ev_lost_mean >= 0.4 ? 'bad' : ''}
              />
              <MiniBar
                label={<>Vraies mains : écart moy. (n = {fmtNum(r.real_n)}, {relText(r.real_n)})</>}
                value={r.real_delta_ev_mean === null ? '—' : `${fmtNum(r.real_delta_ev_mean, 2)}${NBSP}BB`}
                frac={(r.real_delta_ev_mean ?? 0) / 1}
                tone={r.real_delta_ev_mean !== null && r.real_delta_ev_mean < 0.2 ? 'good' : r.real_delta_ev_mean !== null && r.real_delta_ev_mean >= 0.4 ? 'bad' : ''}
              />
              {r.gap_bb !== null && <p className="rv-muted">écart drill − réel : {fmtSigned(r.gap_bb, 2)}{NBSP}BB</p>}
            </div>
          ))}
        </div>
      )}
      {rows.length > shown.length && (
        <button type="button" className="rv-small-btn" style={{ marginTop: 10 }} onClick={() => setShowAll(true)}>
          Voir les {fmtNum(rows.length - shown.length)} autres nœuds
        </button>
      )}
    </>
  )
}
