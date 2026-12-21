import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, bilanPlein, type BilanSeries, type ImportResult, type Theme } from '../api'
import { useApi } from '../useApi'
import { fmtDate, fmtDateTime, fmtEur, fmtNum, fmtSigned, fmtStake, NBSP } from '../format'
import { ErrorBox, Fold, Kpi, Loading, Section, StatN, Tile, Tiles } from '../components/ui'
import { Sparkline } from '../components/charts'
import { GradeBadge } from './Seance'

const SHORTCUTS: { to: string; label: string; text: string; ico: string }[] = [
  { to: '/bilan', label: 'Bilan', text: 'CEV, euros, courbes', ico: '∑' },
  { to: '/parties', label: 'Parties', text: 'et chaque main', ico: '♣' },
  { to: '/fuites', label: 'Fuites et forces', text: 'jetons / 100 parties', ico: '↯' },
  { to: '/entraineur', label: 'Entraîneur', text: 'drills, EV perdue', ico: '✎' },
  { to: '/progression', label: 'Progression', text: 'paliers, simulateur', ico: '↗' },
  { to: '/seance', label: 'Séance', text: 'avant · pendant · après', ico: '◷' },
  { to: '/hebdo', label: 'Hebdo', text: 'ce qui a changé', ico: '▤' },
  { to: '/regs', label: 'Vu par les regs', text: 'ton HUD', ico: '◉' },
  { to: '/a-propos', label: 'À propos', text: 'limites, attribution', ico: 'i' },
]

export function Dashboard() {
  const st = useApi(() => api.status(), [])
  const ladder = useApi(() => api.ladder(), [])
  const mainStake = ladder.data?.stake ?? null
  const series = useApi<BilanSeries | null>(() => (st.data ? api.bilanSeries({}) : Promise.resolve(null)), [st.data])
  return (
    <div className="page">
      <h1>Tableau de bord</h1>
      <div className="ribbon" role="note">
        <span className="ribbon-dot" aria-hidden="true" />
        <span>
          <strong>Jamais pendant une séance.</strong> SpinLab ne lit rien pendant le jeu : il sert avant (échauffement, entraînement) et après (import, bilan, revue).
        </span>
      </div>

      <Tiles cols={4}>
        <CevTile stake={mainStake} loading={ladder.loading} />
        <SevenDaysTile s={series.data} loading={series.loading} />
        <ThemeTile />
        <LastSessionTile />
      </Tiles>

      <Section title="CEV cumulé moyen" aside={mainStake !== null ? `cave ${fmtStake(mainStake)}, méthode hero_called, dans l'ordre des parties` : undefined}>
        <div className="panel">
          <SparkBlock s={series.data} stake={mainStake} />
        </div>
      </Section>

      <Section title="Aujourd'hui">
        <Tiles>
          <TrainingTile />
          <DriftTile stake={mainStake} />
        </Tiles>
      </Section>

      <Section title="Base de données" aside={st.data?.last_import ? `dernier import ${fmtDateTime(st.data.last_import.run_at)}` : undefined}>
        {st.loading && <Loading />}
        {st.error && <ErrorBox error={st.error} retry={st.reload} />}
        {st.data && (
          <div className="panel">
            <div className="kpis">
              <Kpi label="Parties comptées" value={fmtNum(st.data.counted)} sub={`${fmtNum(st.data.tournaments)} importées`} />
              <Kpi label="Mains" value={fmtNum(st.data.hands)} />
              <Kpi label="Période" value={st.data.first ? `${fmtDate(st.data.first, false)} → ${fmtDate(st.data.last, false)}` : '—'} sub="heure de Paris" />
              <Kpi label="Caves" value={st.data.stakes.length ? st.data.stakes.map(fmtStake).join(' · ') : '—'} />
            </div>
            <ImportForm onDone={st.reload} />
            <p className="tiny muted mono mb-0">{st.data.db}</p>
          </div>
        )}
      </Section>

      <Section title="Écrans">
        <div className="shortcuts">
          {SHORTCUTS.map((s) => (
            <Link key={s.to} to={s.to} className="shortcut">
              <span className="shortcut-ico" aria-hidden="true">
                {s.ico}
              </span>
              <span>
                <strong>{s.label}</strong>
                <span className="small">{s.text}</span>
              </span>
            </Link>
          ))}
        </div>
      </Section>
    </div>
  )
}

/** CEV corrigé de la cave principale (celle du palier courant), avec sa fourchette à 95 %. */
function CevTile({ stake, loading }: { stake: number | null; loading: boolean }) {
  const b = useApi(() => (stake !== null ? api.bilan({ stake }) : Promise.resolve(null)), [stake])
  if (loading || (b.loading && !b.data)) return <Tile size="hero" label="CEV corrigé" value="…" tone="muted" />
  if (b.error) return <Tile size="hero" label="CEV corrigé" value="indisponible" sub={b.error.message} tone="muted" />
  const d = b.data
  if (!d || !bilanPlein(d)) return <Tile size="hero" label="CEV corrigé" value="—" sub="aucune partie comptée" tone="muted" />
  const be = d.breakeven[d.w_mode]
  return (
    <Tile
      size="hero"
      label={`CEV corrigé · cave ${fmtStake(d.stake)}`}
      value={
        <Link to={`/bilan?stake=${d.stake}`}>
          {fmtSigned(d.cev_corrected)}
          <span className="unit">jetons/partie</span>
        </Link>
      }
      sub={
        <>
          <StatN n={d.games} ci={d.cev_corrected_ci95} />
          {d.cev_corrected >= be ? 'au-dessus' : 'en dessous'} du point mort ({fmtSigned(be, 0)})
        </>
      }
      tone={d.cev_corrected >= be ? 'gain' : 'loss'}
    />
  )
}

function SevenDaysTile({ s, loading }: { s: BilanSeries | null; loading: boolean }) {
  if (loading && !s) return <Tile size="hero" label="Parties sur 7 jours" value="…" tone="muted" />
  if (!s) return <Tile size="hero" label="Parties sur 7 jours" value="—" tone="muted" />
  const limit = Date.now() - 7 * 86400000
  const recent = s.games.filter((g) => new Date(g.date).getTime() >= limit)
  // euros de la fenêtre = cumul à la dernière partie − cumul juste avant la première partie récente
  const first = recent[0]
  const before = first ? (s.games[first.i - 2]?.eur_cum ?? 0) : 0
  const eurSum = recent.length ? recent[recent.length - 1]!.eur_cum - before : 0
  const wins = recent.filter((g) => g.won).length
  const cev = recent.length ? recent.reduce((a, g) => a + g.cev, 0) / recent.length : null
  return (
    <Tile
      size="hero"
      label="Parties sur 7 jours"
      value={<Link to="/parties">{fmtNum(recent.length)}</Link>}
      sub={recent.length ? `${fmtNum(wins)} victoires · ${fmtEur(eurSum, { signed: true })} · CEV moyen ${fmtSigned(cev)} (n = ${fmtNum(recent.length)}, ne prouve rien)` : 'aucune partie importée cette semaine'}
      tone={recent.length ? undefined : 'muted'}
    />
  )
}

function SparkBlock({ s, stake }: { s: BilanSeries | null; stake: number | null }) {
  if (!s) return <Loading text="Séries…" />
  const g = stake !== null ? s.games.filter((x) => Math.abs(x.stake - stake) < 0.001) : s.games
  if (g.length < 10) return <p className="muted small">Il faut au moins 10 parties pour tracer la courbe.</p>
  // recalcul du cumul sur la cave seule (la série de l'API cumule toutes les caves)
  let acc = 0
  const cum = g.map((x, i) => {
    acc += x.cev
    return acc / (i + 1)
  })
  const last = cum[cum.length - 1] ?? 0
  return (
    <div className="row" style={{ alignItems: 'stretch', gap: '1rem' }}>
      <div style={{ flex: '0 0 auto', minWidth: 120 }}>
        <Kpi label="dernière valeur" value={<span className={last >= 38 ? 'gain' : 'loss'}>{fmtSigned(last)}</span>} sub={`n = ${fmtNum(g.length)} · repère +38`} />
      </div>
      <div style={{ flex: '1 1 240px', minWidth: 0 }}>
        <Sparkline values={cum.slice(9)} baseline={38} height={56} ariaLabel="CEV cumulé moyen, courbe compacte" />
      </div>
    </div>
  )
}

function ImportForm({ onDone }: { onDone: () => void }) {
  const [source, setSource] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!source.trim() || busy) return
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      const r = await api.import(source.trim())
      setResult(r)
      onDone()
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, String(err)))
    } finally {
      setBusy(false)
    }
  }

  const report = result?.report ?? {}
  const reportRows = Object.entries(report).filter(([, v]) => typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean')

  return (
    <Fold summary="Importer de nouvelles mains (dossier d'export Winamax ou zip ; import incrémental, doublons ignorés)">
      <form className="filters bare" onSubmit={submit}>
        <label className="field" style={{ flex: 1, minWidth: 220 }}>
          Chemin sur ce Mac
          <input type="text" value={source} onChange={(e) => setSource(e.target.value)} placeholder="~/Documents/Winamax Poker/accounts/<pseudo>/history" spellCheck={false} style={{ width: '100%' }} />
        </label>
        <button type="submit" className="btn btn-primary" disabled={busy || !source.trim()}>
          {busy ? 'Import en cours…' : 'Importer'}
        </button>
      </form>
      {error && (
        <div className={error.status === 423 ? 'notice notice-warn' : 'error'} role="alert">
          <strong>{error.status === 423 ? 'Séance en cours : import refusé.' : 'Import impossible.'}</strong> {error.message}
        </div>
      )}
      {result && (
        <div className="mt-1">
          <h4>Import terminé</h4>
          {reportRows.length > 0 && (
            <dl className="kv small">
              {reportRows.map(([k, v]) => (
                <div key={k} style={{ display: 'contents' }}>
                  <dt>{k}</dt>
                  <dd>{typeof v === 'number' ? fmtNum(v, Number.isInteger(v) ? 0 : 2) : String(v)}</dd>
                </div>
              ))}
            </dl>
          )}
          <Fold plain summary="Journal de l'import">
            <pre className="log">{result.log.length ? result.log.join('\n') : '(journal vide)'}</pre>
          </Fold>
        </div>
      )}
    </Fold>
  )
}

/** Thème de la semaine : `/api/theme` (réglage courant), sinon le thème calculé par `/api/leaks`. */
function ThemeTile() {
  const t = useApi<Partial<Theme> | null>(async () => {
    const cur = await api.theme()
    if (cur && cur.family) return cur
    const l = await api.leaks({ limit: 1 })
    return l.theme
  }, [])
  if (t.loading) return <Tile size="hero" label="Thème de la semaine" value="…" tone="muted" />
  if (t.error) return <Tile size="hero" label="Thème de la semaine" value="indisponible" sub={t.error.message} tone="muted" />
  const th = t.data
  if (!th || !th.label) return <Tile size="hero" label="Thème de la semaine" value="aucun" sub="pas assez de décisions évaluées sur 60 jours" tone="muted" />
  return (
    <Tile
      size="hero"
      label="Thème de la semaine"
      value={
        <Link to="/fuites" style={{ fontSize: '1.15rem', lineHeight: 1.25, display: 'block' }}>
          {th.label}
        </Link>
      }
      sub={`${th.chips_per_100 !== undefined ? `${fmtSigned(th.chips_per_100)} jetons / 100 parties` : ''}${th.n !== undefined ? ` · n = ${fmtNum(th.n)}` : ''}`}
    />
  )
}

/** Dernière dérive de population sur la cave principale. */
function DriftTile({ stake }: { stake: number | null }) {
  const d = useApi(() => (stake !== null ? api.drift(stake) : Promise.resolve(null)), [stake])
  if (stake === null || d.loading) return <Tile label="Dérive de population" value="…" tone="muted" />
  if (d.error) return <Tile label="Dérive de population" value="indisponible" sub={d.error.message} tone="muted" />
  const alert = d.data?.alerts[0] ?? null
  const count = d.data?.alerts.length ?? 0
  return (
    <Tile
      label={`Dérive de population · cave ${fmtStake(stake)}`}
      value={alert ? alert.text : 'aucune dérive'}
      sub={alert ? `${fmtNum(count)} alerte${count > 1 ? 's' : ''} : la population récente sort de ses intervalles` : 'les fréquences récentes restent dans leurs intervalles'}
      tone={alert ? 'accent' : 'muted'}
      size="sm"
    />
  )
}

/** Dernière séance détectée (`/api/coach/sessions`) : note A/B/C (règles personnelles R8). */
function LastSessionTile() {
  const d = useApi(() => api.coachSessions(1), [])
  if (d.loading) return <Tile size="hero" label="Dernière séance" value="…" tone="muted" />
  if (d.error) return <Tile size="hero" label="Dernière séance" value="indisponible" sub={d.error.message} tone="muted" />
  const s = d.data?.sessions[0]
  if (!s) return <Tile size="hero" label="Dernière séance" value="aucune" sub="aucune partie importée" tone="muted" />
  const inf = s.rules?.infractions ?? []
  return (
    <Tile
      size="hero"
      label={`Dernière séance · ${fmtDateTime(s.start_at)}`}
      value={
        <Link to="/seance">
          <GradeBadge g={s.grade} big />
        </Link>
      }
      sub={`${fmtNum(s.games)} partie${s.games > 1 ? 's' : ''}${s.tables_max ? ` · ${fmtNum(s.tables_max)} table${s.tables_max > 1 ? 's' : ''}` : ''}${s.rules ? ` · ${fmtNum(s.rules.duration_min)} min` : ''} · ${s.result_eur !== null ? fmtEur(s.result_eur, { signed: true }) : '—'} · ${inf.length ? `${fmtNum(inf.length)} infraction${inf.length > 1 ? 's' : ''}` : 'aucune infraction'}`}
    />
  )
}

/** Entraînement du jour (`/api/trainer/stats`). */
function TrainingTile() {
  const d = useApi(() => api.trainerStats(), [])
  if (d.loading) return <Tile label="Entraînement aujourd'hui" value="…" tone="muted" />
  if (d.error) return <Tile label="Entraînement aujourd'hui" value="indisponible" sub={d.error.message} tone="muted" />
  const t = d.data?.daily
  if (!t) return null
  return (
    <Tile
      label="Entraînement aujourd'hui"
      value={
        <Link to="/entraineur">
          {fmtNum(t.today_items)}
          <span className="unit">/ {t.target_min}–{t.target_max} questions</span>
        </Link>
      }
      sub={t.ev_lost_mean !== null ? `EV perdue moyenne ${fmtNum(t.ev_lost_mean, 2)}${NBSP}BB sur ${fmtNum(t.period_days)} jours` : t.advice_fr}
      tone={t.today_items >= t.target_min ? 'gain' : 'muted'}
      size="sm"
    />
  )
}
