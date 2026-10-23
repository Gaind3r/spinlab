import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError, type ImportResult, type Theme } from '../api'
import { useApi } from '../useApi'
import { fmtDate, fmtDateTime, fmtNum, fmtSigned, fmtStake } from '../format'
import { ErrorBox, Loading, Notice, Section, Tile, Tiles } from '../components/ui'

const SHORTCUTS: { to: string; label: string; text: string; soon?: boolean }[] = [
  { to: '/bilan', label: 'Bilan', text: 'Niveau de jeu chance retirée, résultat, décomposition, zones et positions.' },
  { to: '/parties', label: 'Parties', text: 'Toutes les parties, puis chaque main jusqu’au replayer.' },
  { to: '/fuites', label: 'Fuites et forces', text: 'Thème de la semaine, jetons par 100 parties, audit de range.' },
  { to: '/entraineur', label: 'Entraîneur', text: 'Drills préflop et sur mes erreurs, score en EV perdue.', soon: true },
  { to: '/progression', label: 'Progression', text: 'Paliers de montée et simulateur.', soon: true },
  { to: '/seance', label: 'Séance', text: 'Échauffement, chrono, bouton tilt, cool-down.', soon: true },
  { to: '/hebdo', label: 'Hebdo', text: 'Rapport de la semaine et export de mains.', soon: true },
  { to: '/regs', label: 'Vu par les regs', text: 'Les stats du HUD Winamax calculées sur toi.', soon: true },
  { to: '/a-propos', label: 'À propos', text: 'Limites, ce que le logiciel ne remplace pas, attribution.' },
]

export function Dashboard() {
  const st = useApi(() => api.status(), [])
  return (
    <div className="page">
      <h1>Tableau de bord</h1>
      <Notice tone="warn">
        <strong>Jamais pendant une séance.</strong> SpinLab ne lit rien pendant le jeu et ne doit pas être ouvert pendant une séance : il sert avant (échauffement,
        entraînement) et après (import, bilan, revue). L'aide en temps réel est traitée par Winamax comme une fraude.
      </Notice>

      <Section title="État de la base">
        {st.loading && <Loading />}
        {st.error && <ErrorBox error={st.error} retry={st.reload} />}
        {st.data && (
          <>
            <Tiles>
              <Tile label="Parties comptées" value={fmtNum(st.data.counted)} sub={`${fmtNum(st.data.tournaments)} importées (dont hors totaux)`} />
              <Tile label="Mains" value={fmtNum(st.data.hands)} />
              <Tile
                label="Période"
                value={st.data.first ? `${fmtDate(st.data.first, false)} → ${fmtDate(st.data.last, false)}` : '—'}
                sub={st.data.first ? `du ${fmtDate(st.data.first)} au ${fmtDate(st.data.last)} (heure de Paris)` : 'aucune partie importée'}
              />
              <Tile label="Caves" value={st.data.stakes.length ? st.data.stakes.map(fmtStake).join(' · ') : '—'} />
              <Tile
                label="Dernier import"
                value={st.data.last_import ? fmtDateTime(st.data.last_import.run_at) : 'jamais'}
                sub={
                  st.data.last_import
                    ? `${fmtNum(st.data.last_import.tournaments_new)} parties et ${fmtNum(st.data.last_import.hands_new)} mains nouvelles · ${st.data.last_import.source}`
                    : undefined
                }
              />
            </Tiles>
            {st.data.warnings.map((w) => (
              <p key={w} className="small muted">
                {w}
              </p>
            ))}
            <p className="small muted mono">{st.data.db}</p>
          </>
        )}
      </Section>

      <Section title="Cette semaine">
        <Tiles>
          <ThemeTile />
          <DriftTile stakes={st.data?.stakes ?? []} />
        </Tiles>
      </Section>

      <ImportForm onDone={st.reload} />

      <Section title="Écrans">
        <div className="shortcuts">
          {SHORTCUTS.map((s) => (
            <Link key={s.to} to={s.to} className={`shortcut${s.soon ? ' soon' : ''}`}>
              <strong>
                {s.label}
                {s.soon ? ' · prochain jalon' : ''}
              </strong>
              <span className="small">{s.text}</span>
            </Link>
          ))}
        </div>
      </Section>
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
    <Section title="Importer un dossier ou un zip" aside="chemin sur ce Mac ; l'import est incrémental (doublons ignorés)">
      <form className="filters" onSubmit={submit}>
        <label className="field" style={{ flex: 1, minWidth: 260 }}>
          Chemin du dossier d'export Winamax ou du zip
          <input type="text" value={source} onChange={(e) => setSource(e.target.value)} placeholder="~/Documents/Winamax Poker/accounts/Hero/history" spellCheck={false} />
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
        <div className="panel">
          <h3>Import terminé</h3>
          {reportRows.length > 0 && (
            <dl className="kv">
              {reportRows.map(([k, v]) => (
                <div key={k} style={{ display: 'contents' }}>
                  <dt>{k}</dt>
                  <dd>{typeof v === 'number' ? fmtNum(v, Number.isInteger(v) ? 0 : 2) : String(v)}</dd>
                </div>
              ))}
            </dl>
          )}
          <h3 style={{ marginTop: '0.7rem' }}>Journal</h3>
          <pre className="log">{result.log.length ? result.log.join('\n') : '(journal vide)'}</pre>
        </div>
      )}
    </Section>
  )
}

/** Thème de la semaine : `/api/theme` (réglage courant), sinon le thème calculé par `/api/leaks`. */
function ThemeTile() {
  const t = useApi<Partial<Theme> | null>(async () => {
    const cur = await api.theme()
    if (cur && cur.family) return cur
    const l = await api.leaks({})
    return l.theme
  }, [])
  if (t.loading) return <Tile label="Thème de la semaine" value="…" tone="muted" />
  if (t.error) return <Tile label="Thème de la semaine" value="indisponible" sub={t.error.message} tone="muted" />
  const th = t.data
  if (!th || !th.label) return <Tile label="Thème de la semaine" value="aucun" sub="pas assez de décisions évaluées sur 60 jours" tone="muted" />
  return (
    <Tile
      label="Thème de la semaine"
      value={<Link to="/fuites">{th.label}</Link>}
      sub={`${th.chips_per_100 !== undefined ? `${fmtSigned(th.chips_per_100)} jetons / 100 parties` : ''}${th.n !== undefined ? ` · n = ${fmtNum(th.n)}` : ''}${th.reason ? ` · ${th.reason.split(':')[0]}` : ''}`}
      wide
    />
  )
}

/** Dernière dérive de population sur la cave la plus jouée (comptage par cave via `/api/tournaments?limit=1`). */
function DriftTile({ stakes }: { stakes: number[] }) {
  const d = useApi(async () => {
    if (stakes.length === 0) return null
    const counts = await Promise.all(stakes.map(async (s) => ({ s, n: (await api.tournaments({ stake: s, limit: 1 })).total })))
    const top = counts.reduce((a, b) => (b.n > a.n ? b : a))
    const r = await api.drift(top.s)
    return { stake: top.s, games: top.n, alert: r.alerts[0] ?? null, count: r.alerts.length }
  }, [stakes.join(',')])
  if (d.loading) return <Tile label="Dérive de population" value="…" tone="muted" />
  if (d.error) return <Tile label="Dérive de population" value="indisponible" sub={d.error.message} tone="muted" />
  if (!d.data) return <Tile label="Dérive de population" value="—" sub="aucune partie importée" tone="muted" />
  return (
    <Tile
      label={`Dérive de population (cave ${fmtStake(d.data.stake)}, ${fmtNum(d.data.games)} parties)`}
      value={d.data.alert ? d.data.alert.text : 'aucune dérive'}
      sub={d.data.alert ? `${fmtNum(d.data.count)} alerte${d.data.count > 1 ? 's' : ''} ; la population de la limite est comparée à sa fenêtre récente` : 'les fréquences récentes de la population restent dans leurs intervalles'}
      tone={d.data.alert ? 'accent' : 'muted'}
    />
  )
}
