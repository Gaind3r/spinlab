import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, type CooldownEntry, type CooldownTemplate, type Prop, type R8, type R8Session, type Tilt, type TiltBucket, type TiltMetric, type TiltVerdict, type Warmup } from '../api'
import { useApi } from '../useApi'
import { fmtClock, fmtDate, fmtDateTime, fmtEur, fmtNum, fmtSigned, todayParis, NBSP } from '../format'
import { Badge, ErrorBox, Loading, Notice, Pct, Section, Term, Tile, Tiles } from '../components/ui'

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

export function GradeBadge({ g }: { g: string | null | undefined }) {
  if (!g) return <span className="badge badge-weak">—</span>
  return <span className={GRADE_CLS[g] ?? 'badge badge-weak'}>note {g}</span>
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
      <h1>Coach de séance</h1>
      <p className="lead">
        Avant : échauffement de 2–3 min et carte « injection de logique ». Pendant : un chrono de bloc avec pause forcée et un bouton « Tilt » — SpinLab ne lit rien du jeu. Après : cool-down (mental hand history, note A/B/C). Les règles de séance sont{' '}
        <strong>des règles personnelles, pas de la science</strong> ; les détecteurs de tilt fondés sur la littérature sont dans un bloc à part.
      </p>

      <Section title="Objectifs de process du jour" aside="pas d'objectif d'argent">
        <Objectives warm={warm.data} r8={r8.data} advice={trainer.data?.daily.advice_fr ?? null} />
      </Section>

      <Section title="Avant la séance : échauffement" aside={warm.data ? `${warm.data.warmup.duration_min} min (${fmtNum(warm.data.warmup.total_seconds)} s)` : undefined}>
        {warm.loading && <Loading />}
        {warm.error && <ErrorBox error={warm.error} retry={warm.reload} />}
        {warm.data && <WarmupList w={warm.data} />}
      </Section>

      <Section title="Carte « injection de logique »" aside="une phrase à relire quand le déclencheur revient">
        {warm.data && <LogicCardBlock initial={warm.data.logic_card} />}
      </Section>

      <Section title="Pendant la séance : chrono de bloc" aside="bloc de 75 min puis pause forcée de 10 min ; état conservé dans ce navigateur">
        <BlockTimer onTilt={onTilt} />
      </Section>

      <div ref={cooldownRef}>
        <Section title="Après la séance : cool-down (2 min)" aside="mental hand history + note A/B/C ; la note juge le processus, jamais le résultat">
          {tiltFlash && (
            <Notice tone="warn">
              <strong>Tilt déclaré.</strong> Pause de 10 min lancée. Pendant la pause, remplis le cool-down ci-dessous : déclencheur, pensée, émotion, action, la prochaine fois.
            </Notice>
          )}
          {cool.loading && <Loading />}
          {cool.error && <ErrorBox error={cool.error} retry={cool.reload} />}
          {cool.data && <CooldownForm template={cool.data.template} recent={cool.data.recent} onSaved={cool.reload} />}
        </Section>
      </div>

      <Section title="Séances et règles personnelles (R8)" aside="règles personnelles, pas de la science">
        {r8.loading && <Loading />}
        {r8.error && <ErrorBox error={r8.error} retry={r8.reload} />}
        {r8.data && <SessionsTable r={r8.data} />}
      </Section>

      <Section title="Détecteurs de tilt (littérature)" aside="à part des règles personnelles ; « réel » seulement hors intervalle et n ≥ 100">
        {tilt.loading && <Loading />}
        {tilt.error && <ErrorBox error={tilt.error} retry={tilt.reload} />}
        {tilt.data && <TiltBlock t={tilt.data} />}
      </Section>
    </div>
  )
}

// ----------------------------------------------------------------------------- objectifs

const RULE_FR: Record<string, (v: number | string) => string> = {
  tables_max: (v) => `${v} tables au maximum`,
  duration_max_min: (v) => `${v} min au maximum par séance`,
  no_play_after: (v) => `pas de partie commencée après ${v} (heure de Paris)`,
  daily_loss_cap_eur: (v) => `plafond de perte −${v} € par jour`,
  pause_after_two_cooler_bustouts_min: (v) => `pause de ${v} min après deux éliminations sur coolers`,
  cooler_window_min: (v) => `(coolers comptés s'ils tombent en moins de ${v} min)`,
}

function rulesFr(rules: Record<string, number | string>): string[] {
  return Object.entries(rules).map(([k, v]) => (RULE_FR[k] ? RULE_FR[k]!(v) : `${k} : ${v}`))
}

function Objectives({ warm, r8, advice }: { warm: Warmup | null; r8: R8 | null; advice: string | null }) {
  const theme = warm?.warmup.theme
  const last = r8?.sessions.length ? r8.sessions[r8.sessions.length - 1] : null
  return (
    <ul className="plain-list objectives">
      <li>
        <strong>Parties :</strong> {r8 ? rulesFr(r8.config.rules).filter((s) => !s.startsWith('(')).join(' · ') : '…'}. Un bloc de 75 min, puis 10 min de pause.
      </li>
      <li>
        <strong>Règles tenues :</strong> viser la note A (aucune infraction).{' '}
        {last ? (
          <>
            Dernière séance ({last.start_paris}) : <GradeBadge g={last.grade} />
            {last.infractions.length ? ` — ${last.infractions.map((i) => i.text).join(' ; ')}` : ' — aucune infraction'}.
          </>
        ) : null}
      </li>
      <li>
        <strong>Thème :</strong>{' '}
        {theme?.label ? (
          <>
            <Link to="/fuites">{theme.label}</Link>
            {theme.chips_per_100 !== undefined ? ` (${fmtSigned(theme.chips_per_100)} jetons/100 parties` : ''}
            {theme.n !== undefined ? `, n = ${fmtNum(theme.n)})` : theme.chips_per_100 !== undefined ? ')' : ''}. Une seule correction à la fois.
          </>
        ) : (
          'pas de thème choisi pour l’instant.'
        )}
      </li>
      <li>
        <strong>Entraînement :</strong> {advice ?? '50–100 questions par jour (séances de 15 min ≈ 30 décisions).'} <Link to="/entraineur">Ouvrir l'entraîneur →</Link>
      </li>
    </ul>
  )
}

// ----------------------------------------------------------------------------- échauffement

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
        {fmtNum(n)} / {fmtNum(steps.length)} étapes faites aujourd'hui ({todayParis()}).{' '}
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
                {s.text}
                {s.key === 'recall' && (
                  <>
                    {' '}
                    <Link to="/entraineur?n=10" className="btn btn-small">
                      Lancer les 10 questions →
                    </Link>
                  </>
                )}
              </span>
            </label>
          </li>
        ))}
      </ol>
      <details className="small muted">
        <summary>Sources de la routine ({w.warmup.label}, {w.warmup.date})</summary>
        <ul className="plain-list">
          {w.warmup.sources.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </details>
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
      <p className="small muted">
        {card.label}
        {card.updated_at ? ` · modifiée le ${fmtDateTime(card.updated_at)}` : ''}
      </p>
      <div className="btn-row">
        <button type="button" className="btn btn-small" onClick={() => setBig((b) => !b)}>
          {big ? 'Taille normale' : 'Afficher en grand'}
        </button>
        <button type="button" className="btn btn-small" onClick={() => setEditing((e) => !e)}>
          {editing ? 'Annuler' : 'Modifier'}
        </button>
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
    <div className={`panel chrono-panel${c.phase === 'pause' ? ' pause' : ''}${c.tilt ? ' tilt' : ''}`}>
      <div className="chrono-main">
        <div>
          <div className="small muted">{c.phase === 'bloc' ? `Bloc ${fmtNum(c.blocks + 1)} en cours` : c.phase === 'pause' ? (c.tilt ? 'Pause tilt : 10 min loin des tables' : 'Pause forcée : 10 min loin des tables') : 'Aucun bloc en cours'}</div>
          <div className="chrono-big" aria-live="off">
            {c.phase === 'idle' ? fmtClock(c.blockMin * 60) : fmtClock(left)}
          </div>
          {c.phase !== 'idle' && (
            <div className="chrono-bar" style={{ maxWidth: 360 }}>
              <div className={`chrono-fill${left <= 60 ? ' urgent' : ''}`} style={{ width: `${Math.max(0, Math.min(100, (left / total) * 100))}%` }} />
            </div>
          )}
        </div>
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
          <button type="button" className="btn btn-tilt" onClick={tilt} disabled={c.phase === 'pause' && c.tilt}>
            Tilt
          </button>
        </div>
      </div>
      <p className="small muted">
        {c.blocks > 0 ? `${fmtNum(c.blocks)} bloc(s) terminé(s). ` : ''}
        {c.lastEnded === 'bloc' && c.phase === 'pause' ? 'Fin de bloc : la pause de 10 min est obligatoire. ' : ''}
        {c.lastEnded === 'pause' && c.phase === 'idle' ? 'Pause terminée : nouveau bloc, ou arrêt de la séance. ' : ''}
        {c.lastEnded === 'tilt' && c.phase === 'idle' ? 'Pause tilt terminée : reprends seulement si le cool-down est rempli. ' : ''}
        Le bouton « Tilt » arrête le bloc, lance 10 min de pause et t'invite au cool-down. SpinLab ne lit ni l'écran ni les fichiers pendant la séance.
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
      setMsg({ ok: true, text: `Cool-down enregistré pour le ${fmtDate(r.saved.session_date)} (note ${r.saved.grade}${r.saved.created ? ', séance créée en attendant l’import' : ''}).` })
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
    <div className="two-col">
      <form className="panel" onSubmit={submit}>
        <h3>{template.title}</h3>
        <label className="field" style={{ maxWidth: 200 }}>
          Date de la séance (heure de Paris)
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        </label>
        {template.fields.map((f) => (
          <label key={f.key} className="field" style={{ marginTop: '0.5rem' }}>
            <strong>{f.label}</strong> — {f.prompt}
            <textarea className="textarea" rows={2} value={answers[f.key] ?? ''} onChange={(e) => setAnswers({ ...answers, [f.key]: e.target.value })} />
          </label>
        ))}
        <fieldset className="grades">
          <legend className="small">Note de la séance (processus, pas résultat)</legend>
          {Object.entries(template.grades).map(([g, desc]) => (
            <label key={g} className={`grade-opt${grade === g ? ' active' : ''}`}>
              <input type="radio" name="grade" value={g} checked={grade === g} onChange={() => setGrade(g)} />
              <span className={GRADE_CLS[g] ?? 'badge'}>{g}</span> <span className="small">{desc}</span>
            </label>
          ))}
        </fieldset>
        <p className="small muted">{template.note}</p>
        <div className="btn-row">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Enregistrement…' : 'Enregistrer le cool-down'}
          </button>
          {msg && <span className={`small ${msg.ok ? 'gain' : 'loss'}`}>{msg.text}</span>}
        </div>
      </form>
      <div className="panel">
        <h3>Derniers cool-downs</h3>
        <p className="small muted">{template.inchworm}</p>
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
      </div>
    </div>
  )
}

// ----------------------------------------------------------------------------- séances R8

function SessionsTable({ r }: { r: R8 }) {
  const [all, setAll] = useState(false)
  const sessions = [...r.sessions].reverse()
  const shown = all ? sessions : sessions.slice(0, 15)
  const counts = { A: 0, B: 0, C: 0 } as Record<string, number>
  for (const s of r.sessions) counts[s.grade] = (counts[s.grade] ?? 0) + 1
  return (
    <>
      <Notice tone="warn">
        <strong>{r.label}</strong> — {rulesFr(r.config.rules).join(' ; ')}. Source : {r.config.source} (v{r.config.version}, {r.config.date}).
      </Notice>
      <Tiles>
        <Tile label="Séances détectées" value={fmtNum(r.sessions.length)} sub={`sur ${fmtNum(r.scope.games)} parties · une séance = parties séparées de moins de 30 min`} tone="muted" />
        {(['A', 'B', 'C'] as const).map((g) => (
          <Tile key={g} label={`Note ${g}`} value={<Pct value={r.sessions.length ? (counts[g] ?? 0) / r.sessions.length : 0} n={r.sessions.length} />} sub={`${fmtNum(counts[g] ?? 0)} séance(s)`} tone={g === 'A' ? 'gain' : g === 'C' ? 'loss' : 'muted'} />
        ))}
      </Tiles>
      <ul className="plain-list small muted">
        {r.texts.slice(2).map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Quand (Paris)</th>
              <th className="num">Parties</th>
              <th className="num">Tables</th>
              <th className="num">Durée</th>
              <th className="num">Résultat</th>
              <th className="num">CEV / partie</th>
              <th>Note</th>
              <th>Infractions aux règles personnelles</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((s: R8Session) => (
              <tr key={s.index}>
                <td>
                  {s.start_paris} → {s.end_paris.split(' ')[1] ?? s.end_paris}
                </td>
                <td className="num">{fmtNum(s.games)}</td>
                <td className="num">{fmtNum(s.tables_max)}</td>
                <td className="num">{fmtNum(s.duration_min)} min</td>
                <td className={`num ${s.result_eur > 0 ? 'gain' : s.result_eur < 0 ? 'loss' : ''}`}>{fmtEur(s.result_eur, { signed: true })}</td>
                <td className="num muted" title={s.tilt_signals.note}>
                  {fmtSigned(s.tilt_signals.cev_per_game)}
                </td>
                <td>
                  <GradeBadge g={s.grade} />
                </td>
                <td style={{ whiteSpace: 'normal' }}>{s.infractions.length ? s.infractions.map((i) => i.text).join(' ; ') : <span className="muted">aucune</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        CEV par partie d'une séance : avec <Term k="σ" /> ≈ 430, ±270 à 10 parties, ±85 à 100 — il ne prouve rien ; la note juge les règles tenues, pas le résultat.
      </p>
      {sessions.length > shown.length && (
        <button type="button" className="btn btn-small" onClick={() => setAll(true)}>
          Voir les {fmtNum(sessions.length - shown.length)} séances plus anciennes
        </button>
      )}
    </>
  )
}

// ----------------------------------------------------------------------------- détecteurs de tilt

function statusBadge(v: TiltVerdict | undefined | null) {
  if (!v) return null
  const s = v.status
  if (s === 'réel') return <span className="badge badge-loss">réel</span>
  if (s.startsWith('pas de verdict')) return <span className="badge badge-weak">pas de verdict</span>
  return <span className="badge badge-gain">{s}</span>
}

function PropCell({ p }: { p: Prop }) {
  return <Pct value={p.p} n={p.n} ci={[Math.round(p.ci95[0] * 100), Math.round(p.ci95[1] * 100)]} />
}

function MetricRow({ m }: { m: TiltMetric }) {
  return (
    <tr>
      <td style={{ whiteSpace: 'normal' }}>{m.label}</td>
      <td>
        <PropCell p={m.window} />
      </td>
      <td>
        <PropCell p={m.base} />
      </td>
      <td className="num">{fmtSigned(m.diff_points, 1)} pts</td>
      <td className="num">{fmtNum(m.z, 2)}</td>
      <td>
        {statusBadge(m.verdict)} <Badge n={m.window.n} label="occasions dans la fenêtre" />
      </td>
    </tr>
  )
}

function Buckets({ title, rows }: { title: string; rows: TiltBucket[] }) {
  return (
    <div className="panel">
      <h3>{title}</h3>
      <ul className="plain-list small">
        {rows.map((b) => (
          <li key={b.bucket}>
            {b.text} {b.real ? <span className="badge badge-loss">réel</span> : null} <Badge n={b.n} label="parties" />
          </li>
        ))}
      </ul>
    </div>
  )
}

function TiltBlock({ t }: { t: Tilt }) {
  const plw = t.post_loss_window
  return (
    <div className="tilt">
      <p className="small muted">
        {t.label}. Périmètre : {fmtNum(t.scope.games)} parties, {fmtNum(t.scope.hands)} mains, {fmtNum(t.scope.sessions)} séances. Verdict seulement à ≥ {fmtNum(t.min_pooled)} occasions poolées.
      </p>
      <Notice>
        <strong>{t.sigma_note}</strong>
      </Notice>

      <div className="panel">
        <h3>{plw.label}</h3>
        <p className="small muted">{plw.source}</p>
        <div className="table-wrap" style={{ boxShadow: 'none' }}>
          <table className="table table-compact">
            <thead>
              <tr>
                <th>Signal</th>
                <th>Dans la fenêtre</th>
                <th>Hors fenêtre</th>
                <th className="num">Écart</th>
                <th className="num">z</th>
                <th>Verdict</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(plw.metrics).map(([k, m]) => (
                <MetricRow key={k} m={m} />
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted">
          Fenêtre : {fmtNum(plw.n_window_hands)} mains ({fmtNum(plw.n_window_spots)} décisions) contre {fmtNum(plw.n_base_hands)} mains hors fenêtre.
        </p>
      </div>

      <div className="two-col">
        <div className="panel">
          <h3>{t.post_loss_decision.label}</h3>
          <p className="small muted">{t.post_loss_decision.source}</p>
          <p className="small">
            {statusBadge(t.post_loss_decision.verdict)} {t.post_loss_decision.verdict.text}
          </p>
        </div>
        <div className="panel">
          <h3>{t.session_state.label}</h3>
          <p className="small muted">{t.session_state.source}</p>
          <p className="small">
            {statusBadge(t.session_state.verdict)} {t.session_state.verdict.text}
          </p>
          {t.session_state.stop && (
            <p className="small">
              {statusBadge(t.session_state.stop.verdict)} {t.session_state.stop.verdict.text}
            </p>
          )}
        </div>
      </div>

      <div className="panel">
        <h3>{t.r9.label}</h3>
        <p className="small muted">{t.r9.source}</p>
        <p className="small">
          <span className={`badge ${t.r9.overall.status === 'normal' ? 'badge-gain' : 'badge-loss'}`}>{t.r9.overall.status}</span> {t.r9.texts.join(' ; ')} <Badge n={t.r9.overall.n_hands} label="mains" />
        </p>
        <p className="small muted">
          Mains autorisées pour un tapis d'ouverture &gt; 15 BB : {t.r9.allowed}. Normal {fmtNum(t.r9.normal_rate_per_100, 2)} / 100 mains, tilt {fmtNum(t.r9.tilt_rate_per_100, 1)} / 100.
        </p>
      </div>

      <h3 style={{ marginTop: '0.8rem' }}>{t.proxies.label}</h3>
      <p className="small muted">{t.proxies.source}</p>
      <div className="three-col">
        <Buckets title="Par minute de séance" rows={t.proxies.session_minute} />
        <Buckets title="Par nombre de tables" rows={t.proxies.tables} />
        <Buckets title="Par heure (Paris)" rows={t.proxies.hour} />
      </div>
      <p className="small muted">
        CEV moyen {fmtSigned(t.proxies.overall.mean)} ±{fmtNum(t.proxies.overall.half)} (n = {fmtNum(t.proxies.overall.n)}) ; seuls les écarts hors intervalle sont marqués « réel ». Calculé le {fmtDateTime(t.computed_at)}.{NBSP}
      </p>
    </div>
  )
}
