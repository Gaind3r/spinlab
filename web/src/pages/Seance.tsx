import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, type CooldownEntry, type CooldownTemplate, type Infraction, type R8, type R8Session, type Tilt, type TiltBucket, type TiltMetric, type TiltVerdict, type Warmup } from '../api'
import { useApi } from '../useApi'
import { fmtClock, fmtDate, fmtDateTime, fmtEur, fmtNum, fmtPct, fmtSigned, todayParis, NBSP } from '../format'
import { Badge, ErrorBox, Fold, Kpi, Loading, MoreRow, Notice, Section, Status, Term, usePaged, type StatusKind } from '../components/ui'

// ----------------------------------------------------------------------------- stockage local (état du chrono, cases cochées)

function readLS<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}
function writeLS(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    /* stockage indisponible : l'état ne survit pas au rechargement, rien d'autre ne change */
  }
}

const GRADE_CLS: Record<string, string> = { A: 'badge badge-gain', B: 'badge badge-warn', C: 'badge badge-loss' }

export function GradeBadge({ g, big = false }: { g: string | null | undefined; big?: boolean }) {
  const style = big ? { fontSize: '1.1rem', padding: '0.15rem 0.8rem' } : undefined
  if (!g) return (
    <span className="badge badge-weak" style={style}>
      —
    </span>
  )
  return (
    <span className={GRADE_CLS[g] ?? 'badge badge-weak'} style={style}>
      note {g}
    </span>
  )
}

const INFRACTION_SHORT: Record<string, string> = { after_midnight: 'après minuit', cooler_pause: 'pause coolers', duration: 'durée', tables: 'tables' }

function InfractionBadges({ list }: { list: Infraction[] }) {
  if (list.length === 0) return <span className="muted small">aucune</span>
  return (
    <span className="row" style={{ gap: '0.25rem' }}>
      {list.map((i, k) => (
        <span key={`${i.rule}-${k}`} className="badge badge-loss" title={i.text}>
          {INFRACTION_SHORT[i.rule] ?? i.rule}
        </span>
      ))}
    </span>
  )
}

export function SeancePage() {
  const warm = useApi(() => api.coachWarmup(), [])
  const r8 = useApi(() => api.coachR8(), [])
  const tilt = useApi(() => api.coachTilt(), [])
  const cool = useApi(() => api.coachCooldown(), [])
  const trainer = useApi(() => api.trainerStats(), [])
  const cooldownRef = useRef<HTMLDivElement>(null)
  const [tiltFlash, setTiltFlash] = useState(false)

  const onTilt = useCallback(() => {
    setTiltFlash(true)
    cooldownRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [])

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Coach de séance</h1>
          <p className="lead">
            Avant : échauffement et carte de logique. Pendant : un chrono de bloc et un bouton Tilt, rien d'autre. Après : cool-down et note A/B/C. Les règles de séance sont <strong>personnelles, pas de la science</strong>.
          </p>
        </div>
      </div>

      <div className="phases">
        <section className="phase">
          <div className="phase-head">
            <span className="phase-num">1</span>
            <h2>Avant</h2>
          </div>
          <Objectives warm={warm.data} r8={r8.data} advice={trainer.data?.daily.advice_fr ?? null} />
          <h4 className="mt-2">Échauffement {warm.data ? <span className="muted small">· {warm.data.warmup.duration_min} min</span> : null}</h4>
          {warm.loading && <Loading />}
          {warm.error && <ErrorBox error={warm.error} retry={warm.reload} />}
          {warm.data && <WarmupList w={warm.data} />}
          <h4 className="mt-2">Carte « injection de logique »</h4>
          {warm.data && <LogicCardBlock initial={warm.data.logic_card} />}
        </section>

        <section className="phase now">
          <div className="phase-head">
            <span className="phase-num">2</span>
            <h2>Pendant</h2>
          </div>
          <BlockTimer onTilt={onTilt} />
        </section>

        <section className="phase" ref={cooldownRef}>
          <div className="phase-head">
            <span className="phase-num">3</span>
            <h2>Après</h2>
          </div>
          {tiltFlash && (
            <Notice tone="warn">
              <strong>Tilt déclaré.</strong> Pause de 10 min lancée : remplis le cool-down pendant la pause.
            </Notice>
          )}
          {cool.loading && <Loading />}
          {cool.error && <ErrorBox error={cool.error} retry={cool.reload} />}
          {cool.data && <CooldownForm template={cool.data.template} recent={cool.data.recent} onSaved={cool.reload} />}
        </section>
      </div>

      <Section title="Séances passées" aside="règles personnelles R8 : la note juge les règles tenues, pas le résultat">
        {r8.loading && <Loading />}
        {r8.error && <ErrorBox error={r8.error} retry={r8.reload} />}
        {r8.data && <SessionsTable r={r8.data} />}
      </Section>

      <Section title="Détecteurs de tilt" aside="littérature, à part des règles personnelles ; « écart réel » seulement hors intervalle et n ≥ 100">
        {tilt.loading && <Loading />}
        {tilt.error && <ErrorBox error={tilt.error} retry={tilt.reload} />}
        {tilt.data && <TiltBlock t={tilt.data} />}
      </Section>
    </div>
  )
}

// ----------------------------------------------------------------------------- objectifs

const RULE_FR: Record<string, (v: number | string) => string> = {
  tables_max: (v) => `${v} tables max`,
  duration_max_min: (v) => `${v} min max`,
  no_play_after: (v) => `rien après ${v}`,
  daily_loss_cap_eur: (v) => `−${v} € max par jour`,
  pause_after_two_cooler_bustouts_min: (v) => `pause ${v} min après deux coolers`,
  cooler_window_min: (v) => `(coolers comptés s'ils tombent en moins de ${v} min)`,
}

function rulesFr(rules: Record<string, number | string>): string[] {
  return Object.entries(rules).map(([k, v]) => (RULE_FR[k] ? RULE_FR[k]!(v) : `${k} : ${v}`))
}

function Objectives({ warm, r8, advice }: { warm: Warmup | null; r8: R8 | null; advice: string | null }) {
  const theme = warm?.warmup.theme
  const last = r8?.sessions.length ? r8.sessions[r8.sessions.length - 1] : null
  return (
    <ul className="plain-list objectives small">
      <li>
        <strong>Règles :</strong> {r8 ? rulesFr(r8.config.rules).filter((s) => !s.startsWith('(')).join(' · ') : '…'}.
      </li>
      <li>
        <strong>Dernière séance :</strong> {last ? <GradeBadge g={last.grade} /> : '—'} {last && last.infractions.length ? <InfractionBadges list={last.infractions} /> : null}
      </li>
      <li>
        <strong>Thème :</strong>{' '}
        {theme?.label ? (
          <>
            <Link to="/fuites">{theme.label}</Link>
            {theme.chips_per_100 !== undefined ? ` (${fmtSigned(theme.chips_per_100)}/100` : ''}
            {theme.n !== undefined ? `, n = ${fmtNum(theme.n)})` : theme.chips_per_100 !== undefined ? ')' : ''}
          </>
        ) : (
          'pas de thème choisi.'
        )}
      </li>
      <li>
        <strong>Entraînement :</strong> {advice ?? '50–100 questions par jour.'} <Link to="/entraineur">Ouvrir →</Link>
      </li>
    </ul>
  )
}

// ----------------------------------------------------------------------------- échauffement

/** Une étape = une consigne courte ; le détail (listes de nœuds, chiffres) reste derrière « détail ». */
function StepText({ text }: { text: string }) {
  const MAX = 110
  if (text.length <= MAX) return <>{text}</>
  const colon = text.indexOf(' : ')
  const cut = colon > 20 && colon < MAX ? colon : Math.max(text.lastIndexOf(' ', MAX), 40)
  return (
    <>
      {text.slice(0, cut)}
      <Fold plain summary={<span className="tiny">détail</span>}>
        <span className="small muted">{text}</span>
      </Fold>
    </>
  )
}

function WarmupList({ w }: { w: Warmup }) {
  const key = `spinlab.seance.warmup.${todayParis()}`
  const [done, setDone] = useState<string[]>(() => readLS<string[]>(key, []))
  const toggle = (k: string) => {
    const next = done.includes(k) ? done.filter((x) => x !== k) : [...done, k]
    setDone(next)
    writeLS(key, next)
  }
  const steps = w.warmup.steps
  const n = steps.filter((s) => done.includes(s.key)).length
  return (
    <>
      <p className="small muted">
        {fmtNum(n)} / {fmtNum(steps.length)} étapes faites aujourd'hui.{' '}
        {n > 0 && (
          <button
            type="button"
            className="btn btn-small"
            onClick={() => {
              setDone([])
              writeLS(key, [])
            }}
          >
            Tout décocher
          </button>
        )}
      </p>
      <ol className="warmup">
        {steps.map((s) => (
          <li key={s.key} className={done.includes(s.key) ? 'done' : ''}>
            <label>
              <input type="checkbox" checked={done.includes(s.key)} onChange={() => toggle(s.key)} />
              <span className="warmup-sec">{fmtNum(s.seconds)} s</span>
              <span className="warmup-text">
                <StepText text={s.text} />
                {s.key === 'recall' && (
                  <>
                    {' '}
                    <Link to="/entraineur?n=10" className="btn btn-small">
                      Lancer →
                    </Link>
                  </>
                )}
              </span>
            </label>
          </li>
        ))}
      </ol>
      <Fold plain summary={<span className="tiny">Sources de la routine ({w.warmup.label}, {w.warmup.date})</span>}>
        <ul className="plain-list tiny muted">
          {w.warmup.sources.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </Fold>
    </>
  )
}

// ----------------------------------------------------------------------------- carte de logique

function LogicCardBlock({ initial }: { initial: Warmup['logic_card'] }) {
  const [card, setCard] = useState(initial)
  const [editing, setEditing] = useState(false)
  const [big, setBig] = useState(false)
  const [text, setText] = useState(initial.text)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const c = await api.coachLogicCard(text)
      setCard(c)
      setEditing(false)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className={`logic-card${big ? ' big' : ''}`} role="note">
        {card.lines.map((l, i) => (
          <p key={i}>{l}</p>
        ))}
      </div>
      <div className="btn-row mt-1">
        <button type="button" className="btn btn-small" onClick={() => setBig((b) => !b)}>
          {big ? 'Taille normale' : 'Afficher en grand'}
        </button>
        <button type="button" className="btn btn-small" onClick={() => setEditing((e) => !e)}>
          {editing ? 'Annuler' : 'Modifier'}
        </button>
        <span className="tiny muted">
          {card.label}
          {card.updated_at ? ` · modifiée le ${fmtDateTime(card.updated_at)}` : ''}
        </span>
      </div>
      {editing && (
        <form onSubmit={save} style={{ marginTop: '0.5rem' }}>
          <textarea className="textarea" rows={5} value={text} onChange={(e) => setText(e.target.value)} aria-label="Texte de la carte" />
          <div className="btn-row" style={{ marginTop: '0.4rem' }}>
            <button type="submit" className="btn btn-primary btn-small" disabled={busy || !text.trim()}>
              {busy ? 'Enregistrement…' : 'Enregistrer'}
            </button>
            <span className="small muted">Avec tes mots : une phrase par ligne.</span>
          </div>
          {error && <ErrorBox error={error} />}
        </form>
      )}
    </>
  )
}

// ----------------------------------------------------------------------------- chrono de bloc

interface Chrono {
  phase: 'idle' | 'bloc' | 'pause'
  startedAt: number
  blockMin: number
  pauseMin: number
  blocks: number
  tilt: boolean
  lastEnded: 'bloc' | 'pause' | 'tilt' | null
}

const CHRONO_KEY = 'spinlab.seance.chrono'
const CHRONO_DEFAULT: Chrono = { phase: 'idle', startedAt: 0, blockMin: 75, pauseMin: 10, blocks: 0, tilt: false, lastEnded: null }

function BlockTimer({ onTilt }: { onTilt: () => void }) {
  const [c, setC] = useState<Chrono>(() => ({ ...CHRONO_DEFAULT, ...readLS<Partial<Chrono>>(CHRONO_KEY, {}) }))
  const [now, setNow] = useState(Date.now())
  const update = useCallback((patch: Partial<Chrono>) => {
    setC((prev) => {
      const next = { ...prev, ...patch }
      writeLS(CHRONO_KEY, next)
      return next
    })
  }, [])

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [])

  const elapsed = c.phase === 'idle' ? 0 : (now - c.startedAt) / 1000
  const total = c.phase === 'bloc' ? c.blockMin * 60 : c.phase === 'pause' ? c.pauseMin * 60 : 0
  const left = total - elapsed

  // transitions automatiques : fin de bloc → pause forcée ; fin de pause → repos
  useEffect(() => {
    if (c.phase === 'bloc' && left <= 0) update({ phase: 'pause', startedAt: Date.now(), blocks: c.blocks + 1, tilt: false, lastEnded: 'bloc' })
    else if (c.phase === 'pause' && left <= 0) update({ phase: 'idle', startedAt: 0, lastEnded: c.tilt ? 'tilt' : 'pause', tilt: false })
  }, [c.phase, left, c.blocks, c.tilt, update])

  const startBlock = () => update({ phase: 'bloc', startedAt: Date.now(), tilt: false, lastEnded: null })
  const stop = () => update({ phase: 'idle', startedAt: 0, tilt: false, lastEnded: c.phase === 'bloc' ? 'bloc' : null })
  const tilt = () => {
    update({ phase: 'pause', startedAt: Date.now(), tilt: true, blocks: c.phase === 'bloc' ? c.blocks + 1 : c.blocks, lastEnded: null })
    onTilt()
  }

  return (
    <div className={`chrono-panel${c.phase === 'pause' ? ' pause' : ''}${c.tilt ? ' tilt' : ''}`}>
      <div className="chrono-main">
        <div className="small muted">{c.phase === 'bloc' ? `Bloc ${fmtNum(c.blocks + 1)} en cours` : c.phase === 'pause' ? (c.tilt ? 'Pause tilt : 10 min loin des tables' : 'Pause forcée : 10 min loin des tables') : 'Aucun bloc en cours'}</div>
        <div className="chrono-big" aria-live="off">
          {c.phase === 'idle' ? fmtClock(c.blockMin * 60) : fmtClock(left)}
        </div>
        {c.phase !== 'idle' && (
          <div className="chrono-bar" style={{ width: '100%', maxWidth: 320 }}>
            <div className={`chrono-fill${left <= 60 ? ' urgent' : ''}`} style={{ width: `${Math.max(0, Math.min(100, (left / total) * 100))}%` }} />
          </div>
        )}
        <div className="chrono-actions">
          {c.phase === 'idle' && (
            <>
              <label className="field">
                Durée du bloc
                <select value={c.blockMin} onChange={(e) => update({ blockMin: Number(e.target.value) })}>
                  {[60, 75, 90].map((m) => (
                    <option key={m} value={m}>
                      {m} min
                    </option>
                  ))}
                </select>
              </label>
              <button type="button" className="btn btn-primary" onClick={startBlock}>
                Démarrer un bloc
              </button>
            </>
          )}
          {c.phase === 'bloc' && (
            <button type="button" className="btn" onClick={stop}>
              Terminer le bloc
            </button>
          )}
          {c.phase === 'pause' && (
            <button type="button" className="btn" onClick={stop} title="Fin de pause anticipée : à éviter">
              Fin de pause anticipée
            </button>
          )}
        </div>
        <button type="button" className="btn btn-tilt" onClick={tilt} disabled={c.phase === 'pause' && c.tilt}>
          Tilt
        </button>
      </div>
      <p className="tiny muted mt-1 mb-0">
        {c.blocks > 0 ? `${fmtNum(c.blocks)} bloc(s) terminé(s). ` : ''}
        {c.lastEnded === 'bloc' && c.phase === 'pause' ? 'Fin de bloc : la pause de 10 min est obligatoire. ' : ''}
        {c.lastEnded === 'pause' && c.phase === 'idle' ? 'Pause terminée : nouveau bloc, ou arrêt de la séance. ' : ''}
        {c.lastEnded === 'tilt' && c.phase === 'idle' ? 'Pause tilt terminée : reprends seulement si le cool-down est rempli. ' : ''}
        « Tilt » arrête le bloc, lance 10 min de pause et t'invite au cool-down. SpinLab ne lit ni l'écran ni les fichiers pendant la séance.
      </p>
    </div>
  )
}

// ----------------------------------------------------------------------------- cool-down

function CooldownForm({ template, recent, onSaved }: { template: CooldownTemplate; recent: CooldownEntry[]; onSaved: () => void }) {
  const [date, setDate] = useState(todayParis())
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [grade, setGrade] = useState<string>('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!grade) {
      setMsg({ ok: false, text: 'Choisis une note A, B ou C.' })
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      const r = await api.coachCooldownSave({ session_date: date, answers, grade })
      setMsg({ ok: true, text: `Enregistré pour le ${fmtDate(r.saved.session_date)} (note ${r.saved.grade}${r.saved.created ? ', séance créée en attendant l’import' : ''}).` })
      setAnswers({})
      setGrade('')
      onSaved()
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError ? err.message : String(err) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <form onSubmit={submit}>
        <h4>{template.title}</h4>
        <label className="field" style={{ maxWidth: 200 }}>
          Date de la séance
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        </label>
        {template.fields.map((f) => (
          <label key={f.key} className="field" style={{ marginTop: '0.5rem' }}>
            <span>
              <strong>{f.label}</strong> <span className="muted">— {f.prompt}</span>
            </span>
            <textarea className="textarea" rows={2} value={answers[f.key] ?? ''} onChange={(e) => setAnswers({ ...answers, [f.key]: e.target.value })} />
          </label>
        ))}
        <fieldset className="grades">
          <legend className="small">Note (processus, pas résultat)</legend>
          {Object.entries(template.grades).map(([g, desc]) => (
            <label key={g} className={`grade-opt${grade === g ? ' active' : ''}`}>
              <input type="radio" name="grade" value={g} checked={grade === g} onChange={() => setGrade(g)} />
              <span className={GRADE_CLS[g] ?? 'badge'}>{g}</span> <span className="small">{desc}</span>
            </label>
          ))}
        </fieldset>
        <div className="btn-row">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Enregistrement…' : 'Enregistrer le cool-down'}
          </button>
          {msg && <span className={`small ${msg.ok ? 'gain' : 'loss'}`}>{msg.text}</span>}
        </div>
        <p className="tiny muted">{template.note}</p>
      </form>
      <Fold plain summary={`Derniers cool-downs (${fmtNum(recent.length)})`}>
        <p className="tiny muted">{template.inchworm}</p>
        {recent.length === 0 ? (
          <p className="muted small">Aucun cool-down enregistré pour l'instant.</p>
        ) : (
          <ul className="plain-list small">
            {recent.map((r) => (
              <li key={`${r.session_id}-${r.saved_at}`}>
                <strong>{fmtDate(r.session_date)}</strong> <GradeBadge g={r.grade} />
                {r.r8_grade && r.r8_grade !== r.grade ? <span className="muted"> (R8 : {r.r8_grade})</span> : null}
                {Object.entries(r.answers)
                  .filter(([, v]) => v)
                  .map(([k, v]) => (
                    <div key={k} className="muted">
                      {template.fields.find((f) => f.key === k)?.label ?? k} : {v}
                    </div>
                  ))}
              </li>
            ))}
          </ul>
        )}
      </Fold>
    </>
  )
}

// ----------------------------------------------------------------------------- séances R8

function SessionsTable({ r }: { r: R8 }) {
  const sessions = [...r.sessions].reverse()
  const pg = usePaged(sessions.length, 10, 15)
  const counts = { A: 0, B: 0, C: 0 } as Record<string, number>
  for (const s of r.sessions) counts[s.grade] = (counts[s.grade] ?? 0) + 1
  const n = r.sessions.length
  return (
    <div className="panel">
      <div className="kpis">
        <Kpi label="Séances détectées" value={fmtNum(n)} sub={`sur ${fmtNum(r.scope.games)} parties · séparées de moins de 30 min`} tone="muted" />
        {(['A', 'B', 'C'] as const).map((g) => (
          <Kpi key={g} label={<GradeBadge g={g} />} value={n ? fmtPct((counts[g] ?? 0) / n) : '—'} sub={`${fmtNum(counts[g] ?? 0)} séance(s) · n = ${fmtNum(n)}`} />
        ))}
      </div>
      <p className="tiny muted">
        {rulesFr(r.config.rules).filter((s) => !s.startsWith('(')).join(' · ')} · {r.config.source} (v{r.config.version}, {r.config.date}).
      </p>
      <div className="table-wrap">
        <table className="table table-compact table-mid">
          <thead>
            <tr>
              <th>Quand (Paris)</th>
              <th className="num">Durée</th>
              <th className="num">Tables</th>
              <th className="num">Parties</th>
              <th className="num">Résultat</th>
              <th>Note</th>
              <th>Infractions</th>
            </tr>
          </thead>
          <tbody>
            {sessions.slice(0, pg.shown).map((s: R8Session) => (
              <tr key={s.index}>
                <td className="nowrap">
                  {s.start_paris} → {s.end_paris.split(' ')[1] ?? s.end_paris}
                </td>
                <td className="num">{fmtNum(s.duration_min)} min</td>
                <td className="num">{fmtNum(s.tables_max)}</td>
                <td className="num">{fmtNum(s.games)}</td>
                <td className={`num ${s.result_eur > 0 ? 'gain' : s.result_eur < 0 ? 'loss' : ''}`}>{fmtEur(s.result_eur, { signed: true })}</td>
                <td>
                  <GradeBadge g={s.grade} />
                </td>
                <td>
                  <InfractionBadges list={s.infractions} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <MoreRow hidden={sessions.length - pg.shown} onMore={pg.more} onAll={pg.all} label="séances plus anciennes" />
      <p className="tiny muted mb-0">
        Le CEV d'une séance n'est pas affiché : avec <Term k="σ" /> ≈ 430, ±270 à 10 parties, il ne prouve rien. La note juge les règles tenues.
      </p>
    </div>
  )
}

// ----------------------------------------------------------------------------- détecteurs de tilt

/** Premier nombre d'un texte de gabarit (le chiffre existe déjà dans la phrase ; on le met en grand). */
function firstMatch(text: string, re: RegExp, unit: string): string | null {
  const m = text.match(re)
  return m && m[1] ? `${m[1].trim()}${NBSP}${unit}` : null
}

function verdictKind(v: TiltVerdict | undefined | null): { kind: StatusKind; label: string } {
  if (!v) return { kind: 'neutral', label: 'pas de verdict' }
  if (v.status === 'réel') return { kind: 'critical', label: 'écart réel' }
  if (v.status.startsWith('pas de verdict')) return { kind: 'neutral', label: 'pas de verdict' }
  return { kind: 'good', label: v.status }
}

function Detector({ label, value, sub, verdict, n, title }: { label: string; value: string; sub: string; verdict: TiltVerdict | null | undefined; n?: number; title?: string }) {
  const vk = verdictKind(verdict)
  return (
    <div className="panel detector" title={title}>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      <div className="kpi-sub">{sub}</div>
      <div className="row" style={{ marginTop: '0.3rem' }}>
        <Status kind={vk.kind}>{vk.label}</Status>
        {n !== undefined && <Badge n={n} label="occasions" />}
      </div>
    </div>
  )
}

function MetricDetector({ m }: { m: TiltMetric }) {
  return <Detector label={m.label} value={fmtPct(m.window.p)} sub={`dans la fenêtre (n = ${fmtNum(m.window.n)}) contre ${fmtPct(m.base.p)} hors fenêtre · ${fmtSigned(m.diff_points, 1)} pts, z = ${fmtNum(m.z, 2)}`} verdict={m.verdict} n={m.window.n} title={m.verdict.text} />
}

function Buckets({ title, rows }: { title: string; rows: TiltBucket[] }) {
  return (
    <div>
      <h4>{title}</h4>
      <ul className="clean small">
        {rows.map((b) => (
          <li key={b.bucket} className="row spread" style={{ padding: '0.2rem 0', borderTop: '1px solid var(--border)' }} title={b.text}>
            <span className="muted">{b.bucket}</span>
            <span className="row">
              <span className={b.mean >= 0 ? 'gain' : 'loss'}>{fmtSigned(b.mean)}</span>
              <span className="muted tiny">±{fmtNum(b.half)} · n = {fmtNum(b.n)}</span>
              {b.real ? <Status kind="critical">réel</Status> : null}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function TiltBlock({ t }: { t: Tilt }) {
  const plw = t.post_loss_window
  const ss = t.session_state
  const r9 = t.r9
  return (
    <div className="tilt">
      <p className="small muted">
        {fmtNum(t.scope.games)} parties, {fmtNum(t.scope.hands)} mains, {fmtNum(t.scope.sessions)} séances · verdict seulement à ≥ {fmtNum(t.min_pooled)} occasions · {t.sigma_note}
      </p>
      <div className="grid-3">
        {Object.entries(plw.metrics).map(([k, m]) => (
          <MetricDetector key={k} m={m} />
        ))}
        <Detector label="Erreurs après une main perdue" value={firstMatch(t.post_loss_decision.verdict.text, /(\d+)\s%\s*d'erreurs/, '%') ?? (verdictKind(t.post_loss_decision.verdict).kind === 'critical' ? 'écart' : 'stable')} sub={t.post_loss_decision.verdict.text} verdict={t.post_loss_decision.verdict} title={t.post_loss_decision.source} />
        <Detector label="CEV en perte contre en gain (séance)" value={firstMatch(ss.verdict.text, /écart\s([+−-]\s?[\d\s,]+)\s*jetons/, 'jetons/partie') ?? (verdictKind(ss.verdict).kind === 'critical' ? 'écart' : 'stable')} sub={ss.verdict.text} verdict={ss.verdict} title={ss.source} />
        <Detector label="Tapis d'ouverture hors liste (R9)" value={`${fmtNum(r9.overall.rate_per_100, 2)} / 100`} sub={`${fmtNum(r9.overall.n_shoves)} sur ${fmtNum(r9.overall.n_hands)} mains · normal ${fmtNum(r9.normal_rate_per_100, 2)}, tilt ${fmtNum(r9.tilt_rate_per_100, 1)}`} verdict={{ status: r9.overall.status === 'normal' ? 'normal' : 'réel', text: r9.texts.join(' ; ') }} n={r9.overall.n_hands} title={r9.texts.join(' ; ')} />
      </div>
      <Fold summary={t.proxies.label}>
        <p className="tiny muted">
          {t.proxies.source} · CEV moyen {fmtSigned(t.proxies.overall.mean)} ±{fmtNum(t.proxies.overall.half)} (n = {fmtNum(t.proxies.overall.n)}) ; seuls les écarts hors intervalle sont marqués « réel ».
        </p>
        <div className="three-col">
          <Buckets title="Par minute de séance" rows={t.proxies.session_minute} />
          <Buckets title="Par nombre de tables" rows={t.proxies.tables} />
          <Buckets title="Par heure (Paris)" rows={t.proxies.hour} />
        </div>
      </Fold>
      <Fold summary="Sources et détail des détecteurs">
        <ul className="plain-list small muted">
          <li>{plw.label} — {plw.source}. Fenêtre : {fmtNum(plw.n_window_hands)} mains ({fmtNum(plw.n_window_spots)} décisions) contre {fmtNum(plw.n_base_hands)} mains hors fenêtre.</li>
          <li>{t.post_loss_decision.label} — {t.post_loss_decision.source}</li>
          <li>
            {ss.label} — {ss.source}
            {ss.stop ? ` · arrêt : ${ss.stop.verdict.text}` : ''}
          </li>
          <li>
            {r9.label} — {r9.source}. Mains autorisées pour un tapis d'ouverture &gt; 15 BB : {r9.allowed}.
          </li>
          <li>Calculé le {fmtDateTime(t.computed_at)}.{NBSP}</li>
        </ul>
      </Fold>
    </div>
  )
}
