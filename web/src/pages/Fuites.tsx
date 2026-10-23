import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, type AuditRow, type Leak, type LeakExample, type Strength, type Theme } from '../api'
import { useApi } from '../useApi'
import { fmtDateTime, fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { Badge, ErrorBox, Loading, Notice, Pct, Section, Term, Tile, Tiles } from '../components/ui'
import { handIdx, leakTrend, nodeKeyFr, STREET_FR } from '../decisionText'
import { DateField, StakeField, usePeriodFilters } from './Filters'

export function FuitesPage() {
  const f = usePeriodFilters()
  const [since, setSince] = useState(f.since)
  const [until, setUntil] = useState(f.until)
  useEffect(() => setSince(f.since), [f.since])
  useEffect(() => setUntil(f.until), [f.until])
  const status = useApi(() => api.status(), [])
  const datesOk = f.sinceOk && f.untilOk
  const leaks = useApi(() => (datesOk ? api.leaks({ since: f.since, until: f.until, stake: f.stake }) : Promise.reject(new Error('date invalide'))), [f.since, f.until, f.stake, datesOk])
  const audit = useApi(() => (datesOk ? api.audit({ since: f.since, stake: f.stake }) : Promise.reject(new Error('date invalide'))), [f.since, f.stake, datesOk])

  function apply(e: FormEvent) {
    e.preventDefault()
    f.set({ since: since.trim(), until: until.trim() })
  }

  const d = leaks.data
  return (
    <div className="page">
      <h1>Mes fuites, mes forces</h1>
      <p className="lead">
        Par famille de situation : ce que chaque habitude coûte ou rapporte, en jetons par 100 parties, avec son effectif. Un seul thème à la fois.
      </p>
      <form className="filters" onSubmit={apply}>
        <DateField label="Depuis" value={since} ok={!since || f.sinceOk || since !== f.since} onChange={setSince} />
        <DateField label="Jusqu'au" value={until} ok={!until || f.untilOk || until !== f.until} onChange={setUntil} />
        <StakeField value={f.stake} stakes={status.data?.stakes ?? []} onChange={(v) => f.set({ stake: v })} />
        <button type="submit" className="btn btn-primary">
          Appliquer
        </button>
        {(f.since || f.until || f.stake) && (
          <button type="button" className="btn" onClick={() => f.set({ since: '', until: '', stake: '' })}>
            Tout effacer
          </button>
        )}
      </form>
      {!datesOk && <ErrorBox error="Date invalide : écris JJ/MM, JJ/MM/AAAA ou JJ/MM HHhMM (heure de Paris)." />}
      {leaks.loading && datesOk && <Loading text="Calcul des fuites et des forces…" />}
      {leaks.error && datesOk && <ErrorBox error={leaks.error} retry={leaks.reload} />}

      {d && (
        <>
          <p className="small muted">
            {fmtNum(d.games)} parties{f.stake ? ` à ${fmtStake(Number(f.stake))}` : ''} · <Badge n={d.games} label="parties" /> · {d.note}
          </p>

          <Section title="Thème de la semaine" aside="une seule fuite à travailler à la fois">
            {d.theme ? <ThemeCard t={d.theme} /> : <Notice>Pas de thème choisi : il faut assez de décisions évaluées sur 60 jours.</Notice>}
          </Section>

          <div className="two-col">
            <Section title="Ce qui coûte" aside="jetons par 100 parties, contre la population">
              {d.leaks.length === 0 ? <p className="muted">Aucune fuite mesurée sur cette période.</p> : d.leaks.map((l) => <LeakCard key={l.family} l={l} />)}
            </Section>
            <Section title="Ce qui rapporte" aside="nœuds où le héros gagne le plus, chance retirée">
              {d.strengths.length === 0 ? <p className="muted">Aucune force mesurée sur cette période.</p> : <StrengthList items={d.strengths} />}
            </Section>
          </div>

          <Section title="Manques à gagner" aside="options plus rentables non prises">
            {d.missed.length === 0 ? <p className="muted">Aucun manque mesuré sur cette période.</p> : <div className="two-col">{d.missed.map((l) => <LeakCard key={l.family} l={l} missed />)}</div>}
          </Section>
        </>
      )}

      <Section title={<>Audit de <Term k="range" /></>} aside="fréquences réelles par nœud, comparées à la cible (Galfond)">
        {audit.loading && datesOk && <Loading />}
        {audit.error && datesOk && <ErrorBox error={audit.error} retry={audit.reload} />}
        {audit.data && <AuditTable rows={audit.data.audits} />}
      </Section>
    </div>
  )
}

function Examples({ ex }: { ex: LeakExample[] }) {
  if (!ex.length) return null
  return (
    <ul className="examples">
      {ex.map((e) => (
        <li key={e.spot_id}>
          <Link to={`/main/${e.hand_id}`}>
            {fmtDateTime(e.date)} · main {handIdx(e.hand_id)} · {STREET_FR[e.street] ?? e.street}
          </Link>{' '}
          <span className="loss small">−{fmtNum(e.delta_ev_bb, 1)}{NBSP}BB</span>
        </li>
      ))}
    </ul>
  )
}

function ThemeCard({ t }: { t: Theme }) {
  return (
    <div className="panel theme">
      <h3>{t.label}</h3>
      <Tiles>
        <Tile label="Coût" value={`${fmtSigned(t.chips_per_100)} jetons / 100 parties`} tone={t.chips_per_100 < 0 ? 'loss' : 'gain'} />
        <Tile label="Occasions" value={fmtNum(t.n)} sub={<Badge n={t.n} label="occasions" />} />
        <Tile label="Fréquence" value={`${fmtNum(t.freq_per_100, 1)} / 100 parties`} tone="muted" />
      </Tiles>
      <p className="small">{t.reason}</p>
      <Examples ex={t.examples.slice(0, 3)} />
    </div>
  )
}

function LeakCard({ l, missed = false }: { l: Leak; missed?: boolean }) {
  const tr = leakTrend(l)
  const kinds: string[] = []
  if (l.kinds.mistake) kinds.push(`${fmtNum(l.kinds.mistake)} erreur${l.kinds.mistake > 1 ? 's' : ''}`)
  if (l.kinds.missed_value) kinds.push(`${fmtNum(l.kinds.missed_value)} manque${l.kinds.missed_value > 1 ? 's' : ''} à gagner`)
  return (
    <div className="panel leak">
      <div className="leak-head">
        <strong>{l.label}</strong>
        <span className={`leak-cost ${l.chips_per_100 < 0 ? 'loss' : 'gain'}`}>{fmtSigned(l.chips_per_100)} / 100</span>
      </div>
      <p className="small muted">
        n{NBSP}= {fmtNum(l.n)} <Badge n={l.n} label="occasions" /> · {fmtNum(l.freq_per_100, 1)} occasions / 100 parties · tendance 4 semaines{' '}
        <span className="trend" title={tr.text}>
          {tr.arrow}
        </span>{' '}
        {tr.text}
        {kinds.length ? ` · ${kinds.join(', ')}` : ''}
        {!missed && l.cost_actual_chips ? ` · contre les vraies mains : ${fmtSigned(l.cost_actual_chips)} jetons` : ''}
      </p>
      <Examples ex={l.examples.slice(0, 3)} />
    </div>
  )
}

function StrengthList({ items }: { items: Strength[] }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Situation</th>
            <th className="num">Jetons / 100</th>
            <th className="num">n</th>
          </tr>
        </thead>
        <tbody>
          {items.map((s) => (
            <tr key={s.node_key} title={s.node_key}>
              <td style={{ whiteSpace: 'normal' }}>{nodeKeyFr(s.node_key)}</td>
              <td className={`num ${s.chips_per_100 >= 0 ? 'gain' : 'loss'}`}>{fmtSigned(s.chips_per_100)}</td>
              <td className="num">
                {fmtNum(s.n)} <Badge n={s.n} label="occasions" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function flagBadge(flag: string | null) {
  if (!flag) return <span className="badge badge-gain">dans la cible</span>
  if (flag.startsWith('trop rare')) return <span className="badge badge-warn">{flag}</span>
  return <span className="badge badge-loss">{flag}</span>
}

export function AuditTable({ rows, flagsOnly = false }: { rows: AuditRow[]; flagsOnly?: boolean }) {
  const list = flagsOnly ? rows.filter((r) => r.flag) : rows
  if (list.length === 0) return <p className="muted">Aucun écart signalé.</p>
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>Nœud</th>
            <th>Fréquence réelle</th>
            <th className="num">Cible</th>
            <th>Écart</th>
            {!flagsOnly && <th>Source</th>}
          </tr>
        </thead>
        <tbody>
          {list.map((r) => (
            <tr key={r.id}>
              <td style={{ whiteSpace: 'normal' }}>
                {r.description}
                {!flagsOnly && Object.keys(r.by_class).length > 1 && (
                  <details className="byclass">
                    <summary className="small muted">détail par classe de main ({Object.keys(r.by_class).length})</summary>
                    <ByClass rows={r.by_class} />
                  </details>
                )}
              </td>
              <td>
                <Pct value={r.freq} n={r.n} ci={[Math.round(r.ci95[0] * 100), Math.round(r.ci95[1] * 100)]} /> <Badge n={r.n} label="occasions" />
              </td>
              <td className="num">{fmtPct(r.target)}</td>
              <td>{flagBadge(r.flag)}</td>
              {!flagsOnly && (
                <td className="small muted" style={{ whiteSpace: 'normal', maxWidth: 320 }}>
                  {r.source}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ByClass({ rows }: { rows: AuditRow['by_class'] }) {
  const items = Object.entries(rows).sort((a, b) => b[1].n - a[1].n)
  return (
    <div className="byclass-grid">
      {items.map(([cls, v]) => (
        <span key={cls} className={`chip ${v.n < 5 ? 'muted' : ''}`} title={`${cls} : ${v.k} sur ${v.n}`}>
          {cls} {fmtNum(v.freq * 100)}% <span className="muted">({v.k}/{v.n})</span>
        </span>
      ))}
    </div>
  )
}
