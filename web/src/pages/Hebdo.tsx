import { useMemo, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, ApiError, bilanPlein, type Criterion, type InchwormSession, type JournalEntry, type Weekly, type WeeklyChange, type WeeklyChanges } from '../api'
import { useApi } from '../useApi'
import { fmtDate, fmtDateTime, fmtEur, fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { Badge, Delta, ErrorBox, Fold, Kpi, Loading, MoreRow, Notice, Progress, Section, StatN, Status, Term, usePaged, type StatusKind } from '../components/ui'
import { Sparkline } from '../components/charts'
import { AuditTable } from './Fuites'
import { GradeBadge } from './Seance'
import { FilterBar } from './Filters'

const KINDS: { k: string; label: string }[] = [
  { k: 'hypothese', label: 'hypothèse' },
  { k: 'drill', label: 'drill' },
  { k: 'relance', label: 'relance du filtre' },
  { k: 'mental', label: 'mental' },
  { k: 'note', label: 'note' },
]

export function HebdoPage() {
  const [sp, setSp] = useSearchParams()
  const week = sp.get('week') ?? ''
  const list = useApi(() => api.weeklyList(), [])
  const w = useApi(() => api.weekly({ week: week || undefined }), [week])
  const [saving, setSaving] = useState(false)
  const [saveMsg, setSaveMsg] = useState<string | null>(null)

  const setWeek = (v: string) => {
    const next = new URLSearchParams(sp)
    if (v) next.set('week', v)
    else next.delete('week')
    setSp(next, { replace: true })
  }

  async function save() {
    setSaving(true)
    setSaveMsg(null)
    try {
      const r = await api.weekly({ week: week || undefined, save: true })
      setSaveMsg(`Rapport ${r.week} enregistré (${fmtDateTime(r.created_at)}).`)
      list.reload()
    } catch (e) {
      setSaveMsg(e instanceof ApiError ? e.message : String(e))
    } finally {
      setSaving(false)
    }
  }

  const options = useMemo(() => {
    const seen = new Set<string>()
    const out: { v: string; label: string }[] = [
      { v: '', label: 'dernière semaine complète' },
      { v: 'courante', label: 'semaine en cours' },
    ]
    for (const it of list.data?.weeks ?? []) {
      if (seen.has(it.week)) continue
      seen.add(it.week)
      out.push({ v: it.week, label: `${it.week} (enregistré le ${fmtDate(it.created_at)})` })
    }
    if (w.data && !seen.has(w.data.week) && week && week !== 'courante') out.push({ v: w.data.week, label: w.data.week })
    return out
  }, [list.data, w.data, week])

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Coach hebdomadaire</h1>
          <p className="lead">Ce qui a changé depuis le rapport précédent, puis la semaine en chiffres, le thème, les séances et le journal.</p>
        </div>
      </div>
      <FilterBar>
        <label className="field">
          Semaine
          <select value={week} onChange={(e) => setWeek(e.target.value)}>
            {options.map((o) => (
              <option key={o.v} value={o.v}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Ou saisir
          <input
            type="text"
            placeholder="2026-W42"
            defaultValue={/^\d{4}-W\d{2}$/.test(week) ? week : ''}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                const v = (e.target as HTMLInputElement).value.trim()
                if (/^\d{4}-W\d{2}$/.test(v)) setWeek(v)
              }
            }}
            style={{ width: 110 }}
          />
        </label>
        <button type="button" className="btn" onClick={() => void save()} disabled={saving || !w.data}>
          {saving ? 'Enregistrement…' : 'Enregistrer ce rapport'}
        </button>
        {saveMsg && <span className="small muted">{saveMsg}</span>}
      </FilterBar>
      {w.loading && !w.data && <Loading text="Calcul du rapport de la semaine…" />}
      {w.error && <ErrorBox error={w.error} retry={w.reload} />}
      {w.data && (
        <div style={{ opacity: w.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
          <WeeklyView w={w.data} />
        </div>
      )}
    </div>
  )
}

function WeeklyView({ w }: { w: Weekly }) {
  const b = w.bilan
  const themeFamily = w.theme?.family ?? null
  const sinceFr = fmtDate(w.since)
  const untilFr = fmtDate(w.until)
  const series = useApi(() => (w.scope.games_week > 0 ? api.bilanSeries({ since: sinceFr, until: untilFr, stake: w.stake ?? undefined }) : Promise.resolve(null)), [sinceFr, untilFr, w.stake, w.scope.games_week])
  return (
    <>
      <p className="small muted">
        Semaine <strong>{w.week}</strong> : du {sinceFr} au {untilFr} · {fmtNum(w.scope.games_week)} parties sur {fmtNum(w.scope.games_total)} au total{w.stake !== null ? ` · cave ${fmtStake(w.stake)}` : w.main_stake ? ` · toutes caves (la plus jouée : ${fmtStake(w.main_stake)})` : ''} · calculé le{' '}
        {fmtDateTime(w.created_at)}
      </p>

      <Section title="Ce qui a changé" aside={w.changes?.previous_week ? `par rapport au rapport ${w.changes.previous_week} (${fmtDateTime(w.changes.previous_created_at)})` : 'premier rapport : rien à comparer'}>
        <ChangesTable ch={w.changes} />
        <Fold summary={`Texte complet du rapport (${fmtNum(w.text.split('\n').length)} lignes)`}>
          <RawText text={w.text} filename={`spinlab-hebdo-${w.week}.txt`} />
        </Fold>
      </Section>

      <Section title="Bilan de la semaine" aside="chance retirée d'abord ; fourchettes à 95 %">
        {bilanPlein(b) ? (
          <div className="panel">
            <div className="grid-2">
              <div className="kpis">
                <Kpi
                  label={
                    <>
                      CEV <Term k="corrigé" />
                    </>
                  }
                  value={<span className={b.cev_corrected >= b.breakeven[b.w_mode] ? 'gain' : 'loss'}>{fmtSigned(b.cev_corrected)}</span>}
                  sub={<StatN n={b.games} ci={b.cev_corrected_ci95} />}
                />
                <Kpi label="Résultat réel" value={<span className={b.real_eur >= 0 ? 'gain' : 'loss'}>{fmtEur(b.real_eur, { signed: true })}</span>} sub={`mérité ${fmtEur(b.merit_corrected_eur, { signed: true })}`} />
                <Kpi label="Victoires" value={`${fmtNum(b.wins)} / ${fmtNum(b.expected_wins, 1)}`} sub="réelles / attendues" tone="muted" />
              </div>
              <div>
                {series.data && series.data.games.length >= 3 ? (
                  <>
                    <div className="chart-head">
                      <span className="chart-title">Euros cumulés sur la semaine</span>
                    </div>
                    <Sparkline values={series.data.games.map((g) => g.eur_cum)} baseline={0} height={60} ariaLabel="Euros cumulés sur la semaine" />
                  </>
                ) : (
                  <p className="muted small">Pas assez de parties pour une courbe.</p>
                )}
              </div>
            </div>
            <p className="small mt-1 mb-0">
              <Link to={`/bilan?since=${encodeURIComponent(sinceFr)}&until=${encodeURIComponent(untilFr)}`}>Bilan complet de la semaine →</Link> · cumul {fmtSigned(w.cev_cumul.cev_corrected)} sur {fmtNum(w.cev_cumul.games)} parties · 60 jours {fmtSigned(w.cev_window.cev_corrected)} sur {fmtNum(w.cev_window.games)}
            </p>
          </div>
        ) : (
          <Notice>Aucune partie cette semaine.</Notice>
        )}
      </Section>

      <Section title="Thème et transfert" aside="un seul thème à la fois">
        <div className="grid-2">
          <div className="panel">
            <h3>Thème de la semaine</h3>
            {w.theme?.label ? (
              <>
                <p>{w.theme.label}</p>
                <div className="kpis">
                  {w.theme.chips_per_100 !== undefined && <Kpi label="Coût" value={<span className="loss">{fmtSigned(w.theme.chips_per_100)}</span>} sub="jetons / 100 parties" />}
                  {w.theme.n !== undefined && <Kpi label="Occasions" value={fmtNum(w.theme.n)} sub={<Badge n={w.theme.n} label="occasions" />} />}
                </div>
              </>
            ) : (
              <p className="muted">Pas de thème choisi.</p>
            )}
          </div>
          <div className="panel">
            <h3>Transfert du thème précédent</h3>
            {w.transfer ? (
              <>
                <p>
                  <Status kind={w.transfer.measurable ? 'good' : 'neutral'}>{w.transfer.measurable ? 'mesurable' : 'pas encore mesurable'}</Status>
                </p>
                <p className="small muted">{w.transfer.text}</p>
              </>
            ) : (
              <p className="small muted">Pas de thème précédent : rien à transférer.</p>
            )}
          </div>
        </div>
      </Section>

      <Section title="Fuites de la semaine" aside={<Link to="/fuites">toutes les fuites, forces et manques →</Link>}>
        {w.leaks.leaks.length === 0 ? (
          <p className="muted">Aucune fuite mesurée cette semaine.</p>
        ) : (
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th>Famille</th>
                  <th className="num">Jetons / 100</th>
                  <th className="num">n</th>
                  <th className="num">Sur 60 j</th>
                </tr>
              </thead>
              <tbody>
                {w.leaks.leaks.slice(0, 5).map((l) => {
                  const l60 = w.leaks_60d.leaks.find((x) => x.family === l.family)
                  return (
                    <tr key={l.family}>
                      <td>{l.label}</td>
                      <td className={`num ${l.chips_per_100 < 0 ? 'loss' : 'gain'}`}>{fmtSigned(l.chips_per_100)}</td>
                      <td className="num">
                        {fmtNum(l.n)} <Badge n={l.n} label="occasions" />
                      </td>
                      <td className="num muted">{l60 ? fmtSigned(l60.chips_per_100) : '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <div className="grid-2">
        <Section title="Audit de range" aside="écarts signalés seulement">
          <AuditTable rows={w.audit} flagsOnly />
        </Section>
        <Section title="Dérives de population">
          {w.drift.length === 0 ? <p className="muted">Aucune dérive : les fréquences récentes de la population restent dans leurs intervalles.</p> : <p>{w.drift[0]!.text}</p>}
          {w.drift.length > 1 && (
            <Fold plain summary={`${fmtNum(w.drift.length - 1)} autres alertes`}>
              <ul className="plain-list small">
                {w.drift.slice(1).map((d, i) => (
                  <li key={i}>{d.text}</li>
                ))}
              </ul>
            </Fold>
          )}
          {Object.keys(w.population_labels).length > 0 && (
            <Fold plain summary="Adversaires typés par cave">
              <div className="table-wrap">
                <table className="table table-compact">
                  <thead>
                    <tr>
                      <th>Cave</th>
                      <th className="num">Récréatifs</th>
                      <th className="num">Regs</th>
                      <th className="num">Inconnus</th>
                      <th className="num">n</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(w.population_labels).map(([s, v]) => (
                      <tr key={s}>
                        <td>{fmtStake(Number(s))}</td>
                        <td className="num">{fmtPct(v.rec_share)}</td>
                        <td className="num">{fmtPct(v.reg_share)}</td>
                        <td className="num">{fmtPct(v.unknown_share)}</td>
                        <td className="num">{fmtNum(v.n)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Fold>
          )}
        </Section>
      </div>

      <div className="grid-2">
        <Section title="Palier" aside={<Link to="/progression">échelle, simulateur →</Link>}>
          <div className="panel">
            {w.ladder.texts[0] && <p className="mb-0">{w.ladder.texts[0]}</p>}
            {w.ladder.criteria && w.ladder.criteria.length > 0 ? <CritBars criteria={w.ladder.criteria} /> : <p className="small muted">{w.ladder.texts.slice(1).join(' ')}</p>}
            {(w.ladder.warnings ?? []).map((x) => (
              <p key={x.tables} className="small">
                <Status kind="warn">attention</Status> {x.text}
              </p>
            ))}
          </div>
        </Section>
        <Section title="Tilt" aside={<Link to="/seance">détail des détecteurs →</Link>}>
          <div className="panel">
            <TiltBadges lines={w.tilt.summary} />
          </div>
        </Section>
      </div>

      <Section title="Séances de la semaine (règles R8)" aside="règles personnelles, pas de la science">
        <div className="panel">
          <div className="kpis">
            {(['A', 'B', 'C'] as const).map((g) => (
              <Kpi key={g} label={<GradeBadge g={g} />} value={fmtNum(w.r8.grades[g] ?? 0)} sub="séances" />
            ))}
          </div>
          {w.r8.texts.length > 2 && (
            <Fold plain summary="Détail des séances">
              <ul className="plain-list small">
                {w.r8.texts.slice(2).map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </Fold>
          )}
        </div>
      </Section>

      <Section title="Vue inchworm" aside={`${fmtNum(w.inchworm.days)} derniers jours, ${fmtNum(w.inchworm.sessions)} séances : remonter les pires, les meilleures suivront`}>
        <div className="grid-2">
          <InchList title="Trois pires séances" rows={w.inchworm.worst} tone="loss" />
          <InchList title="Trois meilleures séances" rows={w.inchworm.best} tone="gain" />
        </div>
        {w.inchworm.texts.length > 0 && (
          <Fold plain summary="En clair">
            <ul className="plain-list small muted">
              {w.inchworm.texts.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </Fold>
        )}
      </Section>

      <Section title="Questions pour un humain" aside="à poser à un coach, un ami meilleur que toi, ou à toi-même">
        {w.questions.length === 0 ? (
          <p className="muted">Aucune question générée cette semaine.</p>
        ) : (
          <ol className="plain-list">
            {w.questions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ol>
        )}
      </Section>

      <Journal themeFamily={themeFamily} themeLabel={w.theme?.label ?? null} />
      <ExportPack families={[...(themeFamily ? [{ family: themeFamily, label: w.theme?.label ?? themeFamily }] : []), ...w.leaks_60d.leaks.map((l) => ({ family: l.family, label: l.label }))]} />
    </>
  )
}

// ----------------------------------------------------------------------------- ce qui a changé

interface ChangeRow {
  family: string
  label: string
  kind: 'nouvelle' | 'disparue' | 'bouge'
  before: number | null
  after: number | null
  delta: number
  n_before: number | null
  n_after: number | null
}

function changeRows(ch: WeeklyChanges): ChangeRow[] {
  const rows: ChangeRow[] = []
  const push = (c: WeeklyChange, kind: ChangeRow['kind']) => {
    const before = kind === 'nouvelle' ? null : (c.before ?? c.chips_per_100 ?? 0)
    const after = kind === 'disparue' ? null : (c.after ?? c.chips_per_100 ?? 0)
    const delta = kind === 'bouge' ? (c.delta ?? (after ?? 0) - (before ?? 0)) : kind === 'nouvelle' ? (after ?? 0) : -(before ?? 0)
    rows.push({ family: c.family, label: c.label, kind, before, after, delta, n_before: kind === 'nouvelle' ? null : (c.n_before ?? c.n ?? null), n_after: kind === 'disparue' ? null : (c.n_after ?? c.n ?? null) })
  }
  ch.leaks.moved.forEach((c) => push(c, 'bouge'))
  ch.leaks.appeared.forEach((c) => push(c, 'nouvelle'))
  ch.leaks.disappeared.forEach((c) => push(c, 'disparue'))
  rows.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta))
  return rows
}

function ChangesTable({ ch }: { ch: WeeklyChanges | null }) {
  const rows = useMemo(() => (ch ? changeRows(ch) : []), [ch])
  const pg = usePaged(rows.length, 8, 8)
  if (!ch || (rows.length === 0 && Object.keys(ch.cev).length === 0)) return <p className="muted">Rien de nouveau par rapport au rapport précédent.</p>
  const cevRows = Object.entries(ch.cev)
  return (
    <>
      {cevRows.length > 0 && (
        <div className="kpis" style={{ marginBottom: '0.75rem' }}>
          {cevRows.map(([k, v]) => (
            <Kpi key={k} label={k === 'cev_cumul' ? 'CEV cumulé' : 'CEV sur 60 jours'} value={<Delta value={v.delta} decimals={1} threshold={0.05} />} sub={`${fmtSigned(v.before)} → ${fmtSigned(v.after)} · ${fmtNum(v.games_before)} → ${fmtNum(v.games_after)} parties`} />
          ))}
          {[...ch.population]
            .sort((a, b) => b.n_after - a.n_after)
            .slice(0, 2)
            .map((p) => (
            <Kpi key={p.stake} label={`Récréatifs à ${fmtStake(Number(p.stake))}`} value={<Delta value={(p.rec_after - p.rec_before) * 100} decimals={1} unit="pts" threshold={0.05} />} sub={`${fmtPct(p.rec_before)} → ${fmtPct(p.rec_after)} · regs ${fmtPct(p.reg_after)} · n = ${fmtNum(p.n_after)}`} />
          ))}
        </div>
      )}
      {rows.length > 0 && (
        <>
          <div className="table-wrap">
            <table className="table table-compact table-mid">
              <thead>
                <tr>
                  <th>Famille</th>
                  <th />
                  <th className="num">Avant</th>
                  <th className="num">Après</th>
                  <th className="num">Écart</th>
                  <th className="num">n</th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, pg.shown).map((r) => (
                  <tr key={`${r.kind}-${r.family}`}>
                    <td>{r.label}</td>
                    <td>
                      <span className={`badge ${r.kind === 'nouvelle' ? 'badge-loss' : r.kind === 'disparue' ? 'badge-gain' : 'badge-weak'}`}>{r.kind}</span>
                    </td>
                    <td className="num muted">{r.before === null ? '—' : fmtSigned(r.before)}</td>
                    <td className="num">{r.after === null ? '—' : fmtSigned(r.after)}</td>
                    <td className="num">
                      <Delta value={r.delta} threshold={0.5} />
                    </td>
                    <td className="num muted">
                      {r.n_before === null ? '—' : fmtNum(r.n_before)} → {r.n_after === null ? '—' : fmtNum(r.n_after)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <MoreRow hidden={rows.length - pg.shown} onMore={pg.more} onAll={pg.all} label="familles" />
          <p className="tiny muted">Jetons par 100 parties, contre la population ; ▲ = la fuite coûte moins qu'avant, ▼ = elle coûte plus. {ch.note}</p>
        </>
      )}
    </>
  )
}

const TILT_LABEL: Record<string, string> = { R9: 'tapis hors liste (R9)', proxies: 'CEV par minute, tables, heure' }

function TiltBadges({ lines }: { lines: string[] }) {
  const detectors = lines.filter((t) => t.includes(' : ') && !/^avec σ/i.test(t))
  if (detectors.length === 0) return <p className="muted small">Aucun détecteur calculé.</p>
  return (
    <>
      <div className="row">
        {detectors.map((t) => {
          const raw = t.split(' : ')[0] ?? t
          const label = TILT_LABEL[raw] ?? raw.replace(/\s*\(.*$/, '').replace(/^taux de /, '')
          const kind: StatusKind = /écart réel|— réel/.test(t) ? 'critical' : /pas de verdict/.test(t) ? 'neutral' : 'good'
          return (
            <Status key={t} kind={kind} title={t}>
              {label}
              {kind === 'critical' ? ' · écart réel' : kind === 'neutral' ? ' · pas de verdict' : ''}
            </Status>
          )
        })}
      </div>
      <Fold plain summary="Voir le détail">
        <ul className="plain-list small">
          {lines.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      </Fold>
    </>
  )
}

/** Critères d'un palier en jauges (valeur / requis). */
export function CritBars({ criteria }: { criteria: Criterion[] }) {
  return (
    <div>
      {criteria.map((c) => {
        const isCev = c.id === 'cev_corrected'
        const isMax = c.id === 'r1_violations'
        const ratio = isMax ? (c.value <= c.required ? 1 : 0) : isCev ? Math.max(0, Math.min(1, (c.value + 50) / (c.required + 50))) : c.required ? c.value / c.required : 0
        const f = (x: number) => (isCev ? fmtSigned(x) : fmtNum(x))
        return (
          <div key={c.id} className="crit">
            <span className="lab">{c.label}</span>
            <span className="val">
              <strong className={c.done ? 'gain' : ''}>{f(c.value)}</strong> <span className="muted">/ {isMax ? '≤ ' : isCev ? '≥ ' : ''}{f(c.required)}</span>
            </span>
            <Progress value={ratio} tone={c.done ? 'gain' : isMax && !c.done ? 'loss' : 'accent'} label={c.label} />
            {(isCev && c.ci_95) || typeof c.n === 'number' ? (
              <span className="tiny muted" style={{ gridColumn: '1 / -1' }}>
                {isCev && c.ci_95 ? `[${fmtSigned(c.ci_95[0])} ; ${fmtSigned(c.ci_95[1])}] à 95 %` : ''}
                {typeof c.n === 'number' ? ` · n = ${fmtNum(c.n)}` : ''}
                {!c.done ? ` · reste ${f(c.remaining)} ${c.unit}` : ' · fait'}
              </span>
            ) : null}
          </div>
        )
      })}
    </div>
  )
}

function InchList({ title, rows, tone }: { title: string; rows: InchwormSession[]; tone: 'gain' | 'loss' }) {
  return (
    <div className="panel">
      <h3>{title}</h3>
      {rows.length === 0 ? (
        <p className="muted small">Pas assez de séances.</p>
      ) : (
        <ul className="clean">
          {rows.map((s) => (
            <li key={`${s.date}-${s.start_paris}`} className="row spread small" style={{ padding: '0.3rem 0', borderTop: '1px solid var(--border)' }}>
              <span>
                <strong>{s.start_paris}</strong> <span className="muted">· {fmtNum(s.games)} parties</span>
              </span>
              <span className="row">
                <span className={tone}>{fmtSigned(s.cev_per_game)} / partie</span>
                <span className="muted">{fmtEur(s.result_eur, { signed: true })}</span>
                <GradeBadge g={s.grade} />
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard?.writeText) return navigator.clipboard.writeText(text).then(() => true, () => false)
  return Promise.resolve(false)
}

function download(text: string, filename: string) {
  const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function RawText({ text, filename }: { text: string; filename: string }) {
  const [msg, setMsg] = useState<string | null>(null)
  return (
    <>
      <div className="btn-row" style={{ marginBottom: '0.5rem' }}>
        <button type="button" className="btn btn-small" onClick={() => void copyText(text).then((ok) => setMsg(ok ? 'Copié dans le presse-papiers.' : 'Copie impossible : sélectionne le texte à la main.'))}>
          Copier
        </button>
        <button type="button" className="btn btn-small" onClick={() => download(text, filename)}>
          Télécharger .txt
        </button>
        {msg && <span className="small muted">{msg}</span>}
      </div>
      <pre className="rawtext">{text}</pre>
    </>
  )
}

// ----------------------------------------------------------------------------- journal

function Journal({ themeFamily, themeLabel }: { themeFamily: string | null; themeLabel: string | null }) {
  const [kind, setKind] = useState('hypothese')
  const [text, setText] = useState('')
  const [theme, setTheme] = useState(themeFamily ?? '')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const entries = useApi(() => api.journal({ limit: 50 }), [])
  const timeline = useApi(() => (themeFamily ? api.journalTimeline(themeFamily) : Promise.resolve(null)), [themeFamily, entries.data])
  const pg = usePaged(entries.data?.entries.length ?? 0, 5, 10)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    setMsg(null)
    try {
      await api.journalAdd({ kind, text: text.trim(), theme: theme || null })
      setText('')
      setMsg('Entrée ajoutée.')
      entries.reload()
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function remove(id: number) {
    try {
      await api.journalDelete(id)
      entries.reload()
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : String(err))
    }
  }

  const tl = timeline.data
  return (
    <Section title="Journal" aside="hypothèse → drill → relance du filtre : ce que tu crois, ce que tu entraînes, ce que tu vérifies à l'import suivant">
      <Fold summary="Nouvelle entrée">
        <form onSubmit={submit}>
          <div className="filters bare">
            <label className="field">
              Type
              <select value={kind} onChange={(e) => setKind(e.target.value)}>
                {KINDS.map((k) => (
                  <option key={k.k} value={k.k}>
                    {k.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field" style={{ flex: 1, minWidth: 200 }}>
              Thème (famille)
              <input type="text" value={theme} onChange={(e) => setTheme(e.target.value)} placeholder={themeFamily ?? 'famille de fuite'} spellCheck={false} style={{ width: '100%' }} />
            </label>
          </div>
          <textarea className="textarea" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={kind === 'hypothese' ? 'Ex. : je couche trop face aux tapis parce que je lis mal la taille adverse.' : kind === 'drill' ? 'Ex. : 30 questions « payer un tapis » par jour cette semaine.' : kind === 'relance' ? 'Ex. : revérifier la fuite au prochain import (n ≥ 30 occasions).' : ''} />
          <div className="btn-row" style={{ marginTop: '0.4rem' }}>
            <button type="submit" className="btn btn-primary btn-small" disabled={busy || !text.trim()}>
              Ajouter
            </button>
            {msg && <span className="small muted">{msg}</span>}
          </div>
        </form>
      </Fold>
      {tl && (
        <Fold summary={`Fil du thème ${themeLabel ? `« ${themeLabel} »` : ''}`}>
          <p className="small">
            {Object.entries(tl.counts)
              .map(([k, v]) => `${fmtNum(v)} ${KINDS.find((x) => x.k === k)?.label ?? k}${v > 1 && k !== 'relance' && k !== 'mental' ? 's' : ''}`)
              .join(' · ') || 'aucune entrée'}
            {tl.missing_steps.length ? <span className="muted"> · manque : {tl.missing_steps.join(', ')}</span> : null}
          </p>
          {tl.transfer && (
            <p className="small">
              <Status kind={tl.transfer.measurable ? 'good' : 'neutral'}>{tl.transfer.measurable ? 'transfert mesurable' : 'pas encore mesurable'}</Status> {tl.transfer.text}
            </p>
          )}
          {tl.entries.length > 0 && (
            <ul className="plain-list small">
              {tl.entries.map((e) => (
                <li key={e.id}>
                  <span className="badge badge-weak">{e.kind_fr}</span> {e.created_paris} — {e.text}
                </li>
              ))}
            </ul>
          )}
        </Fold>
      )}
      <div className="panel mt-1">
        <h3>Dernières entrées</h3>
        {entries.loading && !entries.data && <Loading />}
        {entries.error && <ErrorBox error={entries.error} retry={entries.reload} />}
        {entries.data && entries.data.entries.length === 0 && <p className="muted small">Journal vide.</p>}
        {entries.data && entries.data.entries.length > 0 && (
          <>
            <ul className="journal-list">
              {entries.data.entries.slice(0, pg.shown).map((e: JournalEntry) => (
                <li key={e.id}>
                  <span className="badge badge-weak">{e.kind_fr}</span>
                  <span className="small muted">{e.created_paris}</span>
                  {e.theme_label && <span className="small muted">· {e.theme_label}</span>}
                  <span className="journal-text">{e.text}</span>
                  <button type="button" className="btn btn-small" onClick={() => void remove(e.id)} title="Supprimer cette entrée">
                    Supprimer
                  </button>
                </li>
              ))}
            </ul>
            <MoreRow hidden={entries.data.entries.length - pg.shown} onMore={pg.more} label="entrées" />
          </>
        )}
      </div>
    </Section>
  )
}

// ----------------------------------------------------------------------------- export pack

function ExportPack({ families }: { families: { family: string; label: string }[] }) {
  const uniq = families.filter((f, i) => families.findIndex((x) => x.family === f.family) === i)
  const [family, setFamily] = useState(uniq[0]?.family ?? '')
  const [limit, setLimit] = useState(10)
  const [anonymize, setAnonymize] = useState(true)
  const [handIds, setHandIds] = useState('')
  const [busy, setBusy] = useState(false)
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function run(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setText(await api.exportPack({ family: handIds.trim() ? undefined : family || undefined, hand_ids: handIds.trim() || undefined, limit, anonymize }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Section title="Export d'un pack de mains" aside="texte + explications, pour un Discord ou un coach humain">
      <Fold summary="Préparer un pack">
        <form className="filters bare" onSubmit={run}>
          <label className="field" style={{ minWidth: 220 }}>
            Famille de fuite
            <select value={family} onChange={(e) => setFamily(e.target.value)}>
              <option value="">les plus coûteuses, toutes familles</option>
              {uniq.map((f) => (
                <option key={f.family} value={f.family}>
                  {f.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field" style={{ minWidth: 200 }}>
            Ou identifiants de mains
            <input type="text" value={handIds} onChange={(e) => setHandIds(e.target.value)} placeholder="séparés par des virgules" spellCheck={false} style={{ width: '100%' }} />
          </label>
          <label className="field">
            Mains
            <select value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
              {[5, 10, 20, 50].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label className="field" style={{ flexDirection: 'row', alignItems: 'center', gap: '0.4rem', paddingBottom: '0.4rem' }}>
            <input type="checkbox" checked={anonymize} onChange={(e) => setAnonymize(e.target.checked)} /> pseudos remplacés
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Préparation…' : 'Préparer le pack'}
          </button>
        </form>
        {error && <ErrorBox error={error} />}
        {text !== null && <RawText text={text} filename={`spinlab-pack-${family ? family.replace(/[^a-z0-9]+/gi, '-') : 'mains'}.txt`} />}
        {text !== null && (
          <p className="small muted">
            {fmtNum(text.length)} caractères.{NBSP}Montants en BB (jetons entre parenthèses) ; EV contre la population typée, alternative sous l'équilibre quand elle existe.
          </p>
        )}
      </Fold>
    </Section>
  )
}
