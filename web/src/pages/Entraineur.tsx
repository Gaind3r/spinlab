import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError, type Curriculum, type TrainerAnswer, type TrainerStats, type TrainerUnlock } from '../api'
import { apiTable, itemTable, type TrainerItemT, type TrainerSessionT } from '../apiTable'
import { useApi } from '../useApi'
import { fmtNum, fmtPct, fmtSigned, NBSP } from '../format'
import { ErrorBox, Loading, Notice, Pct } from '../components/ui'
import { nodeKeyFr } from '../decisionText'
import { savePreMode } from '../preDecision'
import type { FreeAction, TableState } from '../tableTypes'
import { PokerTable } from '../components/table/PokerTable'
import { ActionBar } from '../components/table/ActionBar'
import { HandHistory } from '../components/table/HandHistory'
import { Reveal } from '../components/table/Reveal'
import { PopulationQuiz } from '../components/table/PopulationQuiz'
import { SPEEDS, useTimeline } from '../components/table/useTimeline'
import { buildFrames, firstVoluntary } from '../components/table/replay'
import { CATEGORY_FR, EvidenceBadge, KIND_FR, SOURCE_FR, currentStreak, optionsOf, rngView, summarize, type Attempt, type SessionSummary } from '../trainerText'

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
  const [focus, setFocus] = useState(false)
  const setTab = (t: Tab) => {
    const next = new URLSearchParams(sp)
    if (t === 'seance') next.delete('tab')
    else next.set('tab', t)
    setSp(next, { replace: true })
  }
  return (
    <div className={`page tr-page${focus ? ' focus' : ''}`}>
      {!focus && (
        <>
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
        </>
      )}
      {tab === 'seance' && <SessionTab onFocus={setFocus} />}
      {tab === 'cursus' && <CursusTab />}
      {tab === 'transfert' && <TransferTab />}
    </div>
  )
}

// ============================================================================= séance

function SessionTab({ onFocus }: { onFocus: (v: boolean) => void }) {
  const [sp] = useSearchParams()
  const nParam = Number(sp.get('n'))
  const [phase, setPhase] = useState<Phase>({ kind: 'setup' })
  const stats = useApi(() => api.trainerStats(), [phase.kind])
  useEffect(() => {
    onFocus(phase.kind === 'running')
    return () => onFocus(false)
  }, [phase.kind, onFocus])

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
  const [includeModel, setIncludeModel] = useState(false)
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
      const s = await apiTable.trainerSession({ n, mode: mode === 'pressure' ? 'pressure' : 'normal', category: category || undefined, solid: includeModel ? 0 : 1 })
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
    <div className="tr-setup">
      {fromWarmup && (
        <Notice>
          <strong>Rappel d'échauffement</strong> : {fmtNum(defaultN)} questions, puis retour à la <Link to="/seance">séance</Link>.
        </Notice>
      )}
      {statsError && <ErrorBox error={statsError} />}

      <div className="tr-modes">
        <button type="button" className={`tr-mode${mode === 'normal' ? ' active' : ''}`} onClick={() => setMode('normal')}>
          <span className="tr-mode-title">Séance normale</span>
          <span className="tr-mode-text">Une main à la fois, à la table. Tu agis comme en partie, puis tu vois l'EV de chaque option.</span>
        </button>
        <button type="button" className={`tr-mode${mode === 'pressure' ? ' active' : ''}`} onClick={() => setMode('pressure')}>
          <span className="tr-mode-title">Pression</span>
          <span className="tr-mode-text">Lots de 3 mains, 8 secondes par décision, série perdue à la première erreur. Correction après chaque lot.</span>
        </button>
        <button type="button" className="tr-mode" onClick={goPreDecision}>
          <span className="tr-mode-title">Pré-décision →</span>
          <span className="tr-mode-text">Tes vraies parties dans le replayer : la main s'arrête avant chacune de tes décisions.</span>
        </button>
      </div>

      <form
        className="tr-start"
        onSubmit={(e) => {
          e.preventDefault()
          void start()
        }}
      >
        <label>
          <span>Questions</span>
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
          <span>Niveau</span>
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">tous les niveaux, thème en priorité</option>
            {(curriculum.data?.levels ?? []).map((l) => (
              <option key={l.key} value={l.key}>
                {l.level}. {l.name}
              </option>
            ))}
          </select>
        </label>
        <label className="tr-check" title="Les décisions « modélisées » reposent sur une EV approchée sans effectif de population : elles ne sont pas servies par défaut.">
          <input type="checkbox" checked={includeModel} onChange={(e) => setIncludeModel(e.target.checked)} />
          <span>inclure les décisions modélisées</span>
        </label>
        <button type="submit" className="tr-go" disabled={busy}>
          {busy ? 'Préparation…' : mode === 'pressure' ? 'Commencer en pression' : 'Commencer'}
        </button>
      </form>
      {stats?.evidence_counts && (
        <p className="tr-muted tr-evidence-line">
          Niveau de preuve des questions disponibles :{' '}
          {(['calcule', 'mesure', 'tendance', 'regle', 'modele'] as const)
            .filter((k) => (stats.evidence_counts?.[k] ?? 0) > 0)
            .map((k, i) => (
              <span key={k}>
                {i > 0 ? ' · ' : ''}
                <EvidenceBadge level={k} /> {fmtNum(stats.evidence_counts?.[k] ?? 0)}
              </span>
            ))}
          {(stats.evidence_counts?.drill ?? 0) > 0 ? ` · grilles ${fmtNum(stats.evidence_counts?.drill ?? 0)}` : ''}
          . Par défaut, seules les décisions calculées, mesurées ou tirées d'une règle de la spec sont servies.
        </p>
      )}
      {error && <ErrorBox error={error} />}
      {empty && <Notice tone="warn">Aucune question disponible pour ce choix : élargis le niveau ou lance un import.</Notice>}

      {d && (
        <div className="tr-today">
          <span>
            <b>{fmtNum(d.today_items)}</b> questions aujourd'hui <span className="tr-muted">(objectif {d.target_min}–{d.target_max})</span>
          </span>
          <span>
            EV perdue moyenne sur {fmtNum(d.period_days)} jours : <b className={d.ev_lost_mean !== null && d.ev_lost_mean < 0.2 ? 'gain' : ''}>{d.ev_lost_mean === null ? '—' : `${fmtNum(d.ev_lost_mean, 2)}${NBSP}BB`}</b>
          </span>
          {stats?.recent_grade?.grade ? (
            <span>
              Note récente : <b>{stats.recent_grade.grade}</b>
            </span>
          ) : null}
          {theme.data?.label ? (
            <span>
              Thème de la semaine : <b>{theme.data.label}</b>
            </span>
          ) : null}
        </div>
      )}
      <p className="tr-muted tr-keys">
        À la table : <span className="kbd">F</span> se coucher · <span className="kbd">C</span> parole / suivre · <span className="kbd">R</span> miser / relancer au montant choisi · <span className="kbd">A</span> tapis · <span className="kbd">1</span>…<span className="kbd">5</span> crans de taille ·{' '}
        <span className="kbd">←</span> <span className="kbd">→</span> ajuster · <span className="kbd">Espace</span> passer l'animation · <span className="kbd">Entrée</span> suivant · <span className="kbd">Échap</span> passer la question.
      </p>
    </div>
  )
}

// ----------------------------------------------------------------------------- en-tête de séance

function SessionHead({ title, mode, themeLabel, k, n, sum, streak, streakLost, extra, onAbort }: { title: string; mode: Mode; themeLabel: string | null; k: number; n: number; sum: SessionSummary; streak: number; streakLost?: boolean; extra?: ReactNode; onAbort: () => void }) {
  return (
    <div className="tr-head" role="status">
      <span className="tr-head-title">
        {title}
        {mode === 'pressure' ? <span className="tr-pill bad">pression</span> : null}
      </span>
      <span className="tr-head-count">
        <b>{fmtNum(k)}</b>
        <span> / {fmtNum(n)}</span>
      </span>
      <span className="tr-head-stat">
        <small>EV perdue</small>
        <b>
          {fmtNum(sum.ev_lost_total, 2)}
          {NBSP}BB
        </b>
      </span>
      <span className="tr-head-stat">
        <small>série</small>
        <b className={streakLost ? 'loss' : ''}>{fmtNum(streak)}</b>
      </span>
      {extra}
      <span className="spacer" />
      {themeLabel && (
        <span className="tr-muted tr-head-theme" title="thème de la semaine">
          thème : {themeLabel}
        </span>
      )}
      <button type="button" className="tr-stop" onClick={onAbort}>
        Arrêter
      </button>
    </div>
  )
}

// ----------------------------------------------------------------------------- un item à la table

interface Current {
  action: FreeAction | null
  answer: string | null
  result: TrainerAnswer | null
  error: string | null
  busy: boolean
}

interface SceneProps {
  item: TrainerItemT
  current: Current | null
  /** Action à la table (mains et drills) ou pourcentage (quiz population) ; `null` = temps écoulé. */
  onAct: (a: FreeAction | null, pct: string | null, ms: number) => void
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

/** Ligne de contexte au-dessus de la table : d'où vient la main, tapis effectif, garde-fou, série, révision. */
function ContextLine({ item }: { item: TrainerItemT }) {
  const q = item.question
  const parts: ReactNode[] = []
  if (item.source === 'mistake' || item.source === 'manual') parts.push(<span key="src" className="tr-chip accent">{q.source && /^ta main/i.test(q.source) ? q.source.charAt(0).toUpperCase() + q.source.slice(1) : 'Une de tes mains'}</span>)
  else if (item.source === 'preflop') parts.push(<span key="src" className="tr-chip accent">{q.kind && KIND_FR[q.kind] ? `Grille : ${KIND_FR[q.kind]}` : 'Grille préflop'}</span>)
  else parts.push(<span key="src" className="tr-chip">{SOURCE_FR[item.source] ?? item.source}</span>)
  if (q.eff_stack_bb !== null && q.eff_stack_bb !== undefined) parts.push(<span key="eff" className="tr-chip">tapis effectif {fmtNum(q.eff_stack_bb, 1)}{NBSP}BB</span>)
  if (q.mode === 'rng') parts.push(<span key="rng" className="tr-chip warn">nœud mixte</span>)
  if (typeof q.guardrail === 'string' && q.guardrail) parts.push(<span key="g" className="tr-chip warn">garde-fou {q.guardrail}</span>)
  if (q.series) parts.push(<span key="s" className="tr-chip">transition {q.series.step}/{q.series.of}</span>)
  if (item.sm2_reps > 0) parts.push(<span key="r" className="tr-chip">révision n° {item.sm2_reps + 1}</span>)
  parts.push(<span key="cat" className="tr-muted">{CATEGORY_FR[item.category] ?? item.category}</span>)
  if (item.evidence) parts.push(<span key="ev" className="tr-ctx-right"><EvidenceBadge level={item.evidence.level} label={item.evidence.label_fr} /></span>)
  return <div className="tr-ctx">{parts}</div>
}

function TableScene({ item, table, current, onAct, onSkip, onNext, nextLabel, seconds, fast }: SceneProps & { table: TableState }) {
  const frames = useMemo(() => buildFrames(table), [table])
  const tl = useTimeline(frames, { start: firstVoluntary(frames), autoplay: true, speedBoost: fast ? 2.5 : 1 })
  const options = useMemo(() => optionsOf(item), [item])
  const ready = tl.atEnd
  const askedAt = useRef<number | null>(null)
  const revealRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (ready && askedAt.current === null) askedAt.current = Date.now()
  }, [ready])
  const onZero = useCallback(() => onAct(null, null, (seconds ?? 0) * 1000), [onAct, seconds])
  const left = useCountdown(seconds, ready && !current, onZero)
  const act = useCallback(
    (a: FreeAction) => {
      if (current) return
      onAct(a, null, askedAt.current ? Date.now() - askedAt.current : 0)
    },
    [current, onAct],
  )
  useEffect(() => {
    if (current?.result) revealRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [current?.result])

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
      if (e.key === ' ') e.preventDefault() // jamais de défilement de page pendant une question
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
  return (
    <div className="tr-layout">
      <div className="tr-main">
        <ContextLine item={item} />
        <PokerTable
          frame={tl.frame}
          timer={seconds && ready && !current ? { left, total: seconds } : null}
          overlay={
            !ready ? (
              <>
                <span>La main se rejoue…</span>
                <button type="button" onClick={tl.skipToEnd}>
                  Passer <span className="kbd">Espace</span>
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
        {!current?.result && (
          <ActionBar state={tl.frame} active={ready && !current} onAct={act} chosen={current?.action ?? null} bb={table.level.bb} rng={rngView(item, options)} waitText={ready ? undefined : 'La main se rejoue jusqu’à ta décision.'} />
        )}
        {ready && !current && onSkip && (
          <p className="tr-muted tr-skip">
            Passer cette question (non comptée) : <span className="kbd">Échap</span>
          </p>
        )}
        {current?.busy && <Loading text="Correction…" />}
        {current?.error && <ErrorBox error={current.error} />}
        {current?.result && (
          <div ref={revealRef}>
            <Reveal item={item} action={current.action} result={current.result} options={options} onNext={onNext} nextLabel={nextLabel} />
          </div>
        )}
      </div>
      <aside className="tr-side">
        <HandHistory frame={tl.frame} pending={ready && !current ? (hero?.name ?? table.hero) : null} openAll={!!current?.result} title="Historique" />
      </aside>
    </div>
  )
}

/** Quiz population (pas de table) : phrase claire, trois pourcentages, jauge après réponse. */
function PopulationScene({ item, current, onAct, onSkip, onNext, nextLabel, seconds }: SceneProps) {
  const askedAt = useRef(Date.now())
  const onZero = useCallback(() => onAct(null, null, (seconds ?? 0) * 1000), [onAct, seconds])
  const left = useCountdown(seconds, !current, onZero)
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
  return (
    <div className="tr-pop">
      <PopulationQuiz item={item} chosen={current?.answer ?? null} result={current?.result ?? null} active={!current} onChoose={(pct) => onAct(null, pct, Date.now() - askedAt.current)} seconds={seconds} left={left} />
      {current?.busy && <Loading text="Correction…" />}
      {current?.error && <ErrorBox error={current.error} />}
      {!current && onSkip && (
        <p className="tr-muted tr-skip">
          Touches <span className="kbd">1</span> <span className="kbd">2</span> <span className="kbd">3</span> · passer : <span className="kbd">Échap</span>
        </p>
      )}
      {current?.result && onNext && (
        <div className="rev-actions">
          <span className="spacer" />
          <button type="button" className="rev-next" onClick={onNext} autoFocus>
            {nextLabel ?? 'Suivant'} <span className="kbd">Entrée</span>
          </button>
        </div>
      )}
    </div>
  )
}

/** Corps de la requête de réponse : action libre (table), pourcentage (population) ou temps écoulé. */
function answerBody(item: TrainerItemT, a: FreeAction | null, pct: string | null, ms: number, mode: Mode) {
  const base = { item_id: item.id, response_ms: ms, mode, ...(item.question.mode === 'rng' ? { rng_draw: item.question.rng ?? null } : {}) }
  if (a) return { ...base, action: a.kind, amount_bb: a.amount_bb ?? null }
  return { ...base, answer: pct ?? 'timeout' }
}

// ----------------------------------------------------------------------------- séance normale

function Runner({ session, themeLabel, onDone, onAbort }: { session: TrainerSessionT; themeLabel: string | null; onDone: (a: Attempt[]) => void; onAbort: () => void }) {
  const items = session.items
  const [idx, setIdx] = useState(0)
  const [attempts, setAttempts] = useState<Attempt[]>([])
  const [current, setCurrent] = useState<Current | null>(null)
  const item = items[idx]
  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [idx])

  const act = useCallback(
    async (a: FreeAction | null, pct: string | null, ms: number) => {
      if (!item || current) return
      setCurrent({ action: a, answer: pct, result: null, error: null, busy: true })
      try {
        const r = await api.trainerAnswer(answerBody(item, a, pct, ms, 'normal'))
        const answer = r.answer ?? pct ?? 'timeout'
        setCurrent({ action: a, answer, result: r, error: null, busy: false })
        setAttempts((x) => [...x, { item, answer, action: a, result: r, response_ms: ms, timeout: !a && !pct }])
      } catch (e) {
        setCurrent({ action: a, answer: pct, result: null, error: errMsg(e), busy: false })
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
      <SessionHead title="Séance" mode="normal" themeLabel={themeLabel} k={idx + 1} n={items.length} sum={sum} streak={currentStreak(attempts)} onAbort={onAbort} />
      <ItemScene key={item.id} item={item} current={current} onAct={(a, pct, ms) => void act(a, pct, ms)} onSkip={current ? undefined : next} onNext={next} nextLabel={idx + 1 >= items.length ? 'Terminer la séance' : 'Question suivante'} />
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
  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [b, st.k, st.phase])

  const record = useCallback(
    async (a: FreeAction | null, pct: string | null, ms: number) => {
      if (!item || !batch || lock) return
      setLock({ action: a, answer: pct, result: null, error: null, busy: true })
      let result: TrainerAnswer | null = null
      try {
        result = await api.trainerAnswer(answerBody(item, a, pct, ms, 'pressure'))
      } catch {
        result = null
      }
      const attempt: Attempt = { item, answer: result?.answer ?? pct ?? 'timeout', action: a, result, response_ms: ms, timeout: !a && !pct }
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
        title="Pression"
        mode="pressure"
        themeLabel={themeLabel}
        k={Math.min(session.items.length, done + (st.phase === 'ask' ? 1 : 0))}
        n={session.items.length}
        sum={total}
        streak={streak}
        streakLost={streakLost}
        onAbort={onAbort}
        extra={
          <span className="tr-head-stat" title={batch.rule_fr}>
            <small>lot {fmtNum(b + 1)} / {fmtNum(batches.length)}</small>
            <b>{batch.stake_fr.replace(/^enjeu\s*:\s*/i, '')}</b>
          </span>
        }
      />
      {st.phase === 'ask' && item && <ItemScene key={item.id} item={item} current={lock} onAct={(a, pct, ms) => void record(a, pct, ms)} seconds={batch.seconds_each} fast />}

      {st.phase === 'recap' && (
        <div className="tr-recap">
          <h2>
            Correction du lot {fmtNum(b + 1)}
            <span className="tr-muted">
              {' '}
              · EV perdue sur ce lot : {fmtNum(st.answers.reduce((s, a) => s + (a.result?.ev_lost_bb ?? 0), 0), 2)}
              {NBSP}BB
            </span>
          </h2>
          <div className="tr-recap-grid">
            {st.answers.map((a) => (
              <div key={a.item.id} className="tr-recap-item">
                <p className="tr-muted">{a.item.question.text}</p>
                {a.result ? <Reveal item={a.item} action={a.action ?? null} result={a.result} options={optionsOf(a.item)} compact /> : <ErrorBox error="Réponse non enregistrée (API injoignable)." />}
              </div>
            ))}
          </div>
          <div className="rev-actions">
            <span className="spacer" />
            <button type="button" className="rev-next" onClick={nextBatch} autoFocus>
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
    <div className="tr-summary">
      <div className="tr-head">
        <span className="tr-head-title">
          Séance terminée
          {mode === 'pressure' ? <span className="tr-pill bad">pression</span> : null}
        </span>
        <span className="tr-muted">le score est l'EV perdue moyenne ; le taux de bonnes réponses est secondaire</span>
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
              <li key={a.item.id} style={{ padding: '6px 0' }}>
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
        <p className="tr-muted" style={{ marginTop: 8 }}>
          {stats.daily.advice_fr}
          {stats.recent_grade ? ` · ${stats.recent_grade.label_fr}` : ''}
        </p>
      )}
      <div className="rev-actions">
        <button type="button" className="rev-next" onClick={onRestart}>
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
