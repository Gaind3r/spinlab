import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type AuditRow, type Leak, type LeakExample, type Strength, type Theme } from '../api'
import { useApi } from '../useApi'
import { fmtDateTime, fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { Badge, ErrorBox, Fold, Kpi, Loading, MoreRow, Notice, Pct, Section, Status, Term, usePaged, type StatusKind } from '../components/ui'
import { handIdx, leakTrend, nodeKeyFr, STREET_FR } from '../decisionText'
import { FilterBar, PeriodFields, StakeField, usePeriodFilters } from './Filters'

const FIRST = 5
const STEP = 10
const FULL = 50

export function FuitesPage() {
  const f = usePeriodFilters()
  const status = useApi(() => api.status(), [])
  const datesOk = f.sinceOk && f.untilOk
  const [limit, setLimit] = useState(FIRST)
  const [shown, setShown] = useState(FIRST)
  useEffect(() => {
    setLimit(FIRST)
    setShown(FIRST)
  }, [f.since, f.until, f.stake])
  const leaks = useApi(() => (datesOk ? api.leaks({ since: f.since, until: f.until, stake: f.stake, limit }) : Promise.reject(new Error('date invalide'))), [f.since, f.until, f.stake, datesOk, limit])
  const audit = useApi(() => (datesOk ? api.audit({ since: f.since, stake: f.stake }) : Promise.reject(new Error('date invalide'))), [f.since, f.stake, datesOk])

  const d = leaks.data
  const total = d?.total_families ?? d?.leaks.length ?? 0
  const visible = d ? d.leaks.slice(0, shown) : []
  const hiddenLoaded = d ? d.leaks.slice(shown) : []
  const hiddenFamilies = Math.max(0, total - visible.length)
  const hiddenChips = hiddenLoaded.reduce((s, l) => s + l.chips_per_100, 0) + (d?.others?.chips_per_100 ?? 0)
  function more() {
    setShown((s) => s + STEP)
    if (limit < FULL) setLimit(FULL)
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Mes fuites, mes forces</h1>
          <p className="lead">Ce que chaque habitude coûte ou rapporte, en jetons par 100 parties, avec son effectif. Un seul thème à la fois.</p>
        </div>
      </div>
      <FilterBar>
        <PeriodFields f={f} />
        <StakeField value={f.stake} stakes={status.data?.stakes ?? []} onChange={(v) => f.set({ stake: v })} />
      </FilterBar>
      {!datesOk && <ErrorBox error="Date invalide : écris JJ/MM, JJ/MM/AAAA ou JJ/MM HHhMM (heure de Paris)." />}
      {leaks.loading && datesOk && !d && <Loading text="Calcul des fuites et des forces…" />}
      {leaks.error && datesOk && <ErrorBox error={leaks.error} retry={leaks.reload} />}

      {d && (
        <div style={{ opacity: leaks.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
          <p className="small muted">
            {fmtNum(d.games)} parties{f.stake ? ` à ${fmtStake(Number(f.stake))}` : ''} · <Badge n={d.games} label="parties" /> · {fmtNum(total)} familles mesurées
          </p>

          <Section title="Thème de la semaine" aside="une seule fuite à travailler à la fois">
            {d.theme ? <ThemeCard t={d.theme} /> : <Notice>Pas de thème choisi : il faut assez de décisions évaluées sur 60 jours.</Notice>}
          </Section>

          <Section title="Ce qui coûte" aside="jetons par 100 parties, EV contre la population typée">
            {d.leaks.length === 0 ? (
              <p className="muted">Aucune fuite mesurée sur cette période.</p>
            ) : (
              <div className="panel">
                <LeakTopList items={visible} />
                <MoreRow hidden={hiddenFamilies} onMore={more}>
                  {hiddenFamilies > 0 ? (
                    <span>
                      et {fmtNum(hiddenFamilies)} autres familles, <strong className="loss">{fmtSigned(hiddenChips)}</strong> jetons/100
                      {d.others?.labels.length && hiddenLoaded.length === 0 ? <span className="muted"> · {d.others.labels.slice(0, 3).join(' · ')}…</span> : null}
                    </span>
                  ) : (
                    <span className="muted">toutes les familles sont affichées</span>
                  )}
                </MoreRow>
              </div>
            )}
          </Section>

          <div className="grid-2">
            <Section title="Ce qui rapporte" aside="nœuds où le héros gagne le plus, chance retirée">
              {d.strengths.length === 0 ? <p className="muted">Aucune force mesurée sur cette période.</p> : <StrengthList items={d.strengths.slice(0, 5)} />}
            </Section>
            <Section title="Manques à gagner" aside="options plus rentables non prises">
              {d.missed.length === 0 ? (
                <p className="muted">Aucun manque mesuré sur cette période.</p>
              ) : (
                <div className="panel">
                  <LeakTopList items={d.missed.slice(0, 5)} compact />
                </div>
              )}
            </Section>
          </div>
        </div>
      )}

      <Section title={<>Audit de <Term k="range" /></>} aside="fréquences réelles par nœud, comparées à la cible (Galfond)">
        {audit.loading && datesOk && !audit.data && <Loading />}
        {audit.error && datesOk && <ErrorBox error={audit.error} retry={audit.reload} />}
        {audit.data && <AuditTable rows={audit.data.audits} />}
      </Section>
    </div>
  )
}

function Examples({ ex, max = 3 }: { ex: LeakExample[]; max?: number }) {
  if (!ex.length) return null
  return (
    <ul className="examples">
      {ex.slice(0, max).map((e) => (
        <li key={e.spot_id}>
          <Link to={`/main/${e.hand_id}`} title={`${fmtDateTime(e.date)} · main ${handIdx(e.hand_id)} · ${STREET_FR[e.street] ?? e.street}`}>
            {fmtDateTime(e.date)} · main {handIdx(e.hand_id)}
            <span className="loss">
              −{fmtNum(e.delta_ev_bb, 1)}
              {NBSP}BB
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function ThemeCard({ t }: { t: Theme }) {
  return (
    <div className="panel theme">
      <h3>{t.label}</h3>
      <div className="kpis">
        <Kpi label="Coût" value={<span className={t.chips_per_100 < 0 ? 'loss' : 'gain'}>{fmtSigned(t.chips_per_100)}</span>} sub="jetons / 100 parties" />
        <Kpi label="Occasions" value={fmtNum(t.n)} sub={<Badge n={t.n} label="occasions" />} />
        <Kpi label="Fréquence" value={fmtNum(t.freq_per_100, 1)} sub="pour 100 parties" tone="muted" />
      </div>
      <p className="small muted">{t.reason}</p>
      <Examples ex={t.examples} />
    </div>
  )
}

/** Liste classée des familles : rang, libellé, coût en gros, n et tendance en petit, trois exemples. */
export function LeakTopList({ items, compact = false, start = 1 }: { items: Leak[]; compact?: boolean; start?: number }) {
  return (
    <div>
      {items.map((l, i) => {
        const tr = leakTrend(l)
        const kinds: string[] = []
        if (l.kinds.mistake) kinds.push(`${fmtNum(l.kinds.mistake)} erreur${l.kinds.mistake > 1 ? 's' : ''}`)
        if (l.kinds.missed_value) kinds.push(`${fmtNum(l.kinds.missed_value)} manque${l.kinds.missed_value > 1 ? 's' : ''}`)
        return (
          <div key={l.family} className="leak-top">
            <span className="rank">{start + i}</span>
            <div>
              <div className="title">{l.label}</div>
              <div className="meta">
                n{NBSP}= {fmtNum(l.n)} <Badge n={l.n} label="occasions" /> · {fmtNum(l.freq_per_100, 1)}/100 parties ·{' '}
                <span title={tr.text}>
                  <span className="trend">{tr.arrow}</span> {tr.text}
                </span>
                {!compact && kinds.length ? ` · ${kinds.join(', ')}` : ''}
                {!compact && l.cost_actual_chips ? ` · vraies mains : ${fmtSigned(l.cost_actual_chips)} jetons` : ''}
              </div>
            </div>
            <div className={`cost ${l.chips_per_100 < 0 ? 'loss' : 'gain'}`}>
              {fmtSigned(l.chips_per_100)}
              <small>jetons / 100</small>
            </div>
            {!compact && <Examples ex={l.examples} />}
          </div>
        )
      })}
    </div>
  )
}

function StrengthList({ items }: { items: Strength[] }) {
  return (
    <div className="table-wrap">
      <table className="table" style={{ minWidth: 400 }}>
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
              <td>{nodeKeyFr(s.node_key)}</td>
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

export function auditStatus(flag: string | null): { kind: StatusKind; label: string } {
  if (!flag) return { kind: 'good', label: 'dans la cible' }
  if (flag.startsWith('trop rare')) return { kind: 'warn', label: 'trop rare' }
  if (flag.startsWith('trop fréquent')) return { kind: 'serious', label: 'trop fréquent' }
  return { kind: 'serious', label: flag }
}

export function AuditTable({ rows, flagsOnly = false }: { rows: AuditRow[]; flagsOnly?: boolean }) {
  const list = flagsOnly ? rows.filter((r) => r.flag) : rows
  const pg = usePaged(list.length, 8, 8)
  if (list.length === 0) return <p className="muted">Aucun écart signalé.</p>
  return (
    <>
      <div className="table-wrap">
        <table className="table table-compact" style={{ minWidth: 460 }}>
          <thead>
            <tr>
              <th>Nœud</th>
              <th>Réel</th>
              <th className="num">Cible</th>
              <th>Écart</th>
            </tr>
          </thead>
          <tbody>
            {list.slice(0, pg.shown).map((r) => {
              const st = auditStatus(r.flag)
              return (
                <tr key={r.id}>
                  <td>
                    {r.description}
                    {!flagsOnly && Object.keys(r.by_class).length > 1 && (
                      <Fold plain summary={<span className="tiny">détail par classe de main ({Object.keys(r.by_class).length})</span>}>
                        <ByClass rows={r.by_class} />
                      </Fold>
                    )}
                  </td>
                  <td className="nowrap">
                    <Pct value={r.freq} n={r.n} ci={[Math.round(r.ci95[0] * 100), Math.round(r.ci95[1] * 100)]} stack />
                  </td>
                  <td className="num">{fmtPct(r.target)}</td>
                  <td>
                    <Status kind={st.kind} title={`${r.flag ?? 'dans la cible'} · source : ${r.source}`}>
                      {st.label}
                    </Status>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <MoreRow hidden={list.length - pg.shown} onMore={pg.more} label="nœuds" />
    </>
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
