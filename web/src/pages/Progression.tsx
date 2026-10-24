import { useState, type FormEvent } from 'react'
import { api, ApiError, type Ladder, type LadderStep, type OverdrivePlan, type Simulation } from '../api'
import { useApi } from '../useApi'
import { fmtCI, fmtDate, fmtEur, fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { Badge, ErrorBox, Fold, Kpi, Loading, Section, StatN, Status, Term, Tile, Tiles, type StatusKind } from '../components/ui'
import { BarChart, StackBar } from '../components/charts'
import { CritBars } from './Hebdo'
import { FilterBar } from './Filters'

export function ProgressionPage() {
  const ladder = useApi(() => api.ladder(), [])
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Progression et paliers</h1>
          <p className="lead">Monter quand les chiffres le disent : CEV corrigé ≥ +55 sur 1 000 parties, zéro infraction R1, bankroll suffisante. Rien ne distingue +40 de +50 sous ≈ 7 000 parties.</p>
        </div>
      </div>
      {ladder.loading && <Loading text="Calcul des paliers…" />}
      {ladder.error && <ErrorBox error={ladder.error} retry={ladder.reload} />}
      {ladder.data && <LadderView l={ladder.data} reload={ladder.reload} />}
    </div>
  )
}

const STATUS_KIND: Record<string, StatusKind> = { courant: 'good', palier: 'good', descente: 'critical', suivant: 'warn', 'à venir': 'neutral', atteint: 'good' }

function criterionText(s: LadderStep): string {
  const c = s.criterion
  const parts: string[] = []
  if (c.games && c.cev_corrected_min !== undefined) parts.push(`CEV corrigé ≥ ${fmtSigned(c.cev_corrected_min)} sur ${fmtNum(c.games)} parties`)
  else if (c.games) parts.push(`${fmtNum(c.games)} parties`)
  if (c.r1_violations_max !== undefined) parts.push(`infractions R1 ≤ ${fmtNum(c.r1_violations_max)}`)
  if (s.bankroll_required_eur) parts.push(`bankroll ≥ ${fmtEur(s.bankroll_required_eur, { decimals: 0 })}`)
  return parts.length ? parts.join(' · ') : 'pas de critère chiffré'
}

function moveDownText(s: LadderStep): string {
  if (!s.move_down) return ''
  return `retour à ${fmtStake(s.move_down.stake)} sous ${fmtEur(s.move_down.below_eur, { decimals: 0 })}${s.move_down.until_eur ? ` jusqu'à ${fmtEur(s.move_down.until_eur, { decimals: 0 })}` : ''}`
}

function LadderView({ l, reload }: { l: Ladder; reload: () => void }) {
  const p = l.progress
  const used = p.stats_used
  return (
    <>
      <Tiles cols={4}>
        <Tile size="hero" label="Palier courant" value={p.current.label} sub={<Status kind={STATUS_KIND[p.current.status] ?? 'neutral'}>{p.current.status}</Status>} tone="accent" />
        <Tile size="hero" label="Bankroll" value={fmtEur(l.bankroll_eur, { decimals: 0 })} sub={<BankrollForm current={l.bankroll_eur} onSaved={reload} />} />
        <Tile size="hero" label="Prêt pour le suivant ?" value={p.ready_for_next ? 'oui' : 'pas encore'} sub={p.next ? `${p.next.label} · ${criterionText(p.next)}` : 'dernier palier'} tone={p.ready_for_next ? 'gain' : 'muted'} />
        {used && (
          <Tile
            size="hero"
            label={
              <>
                CEV <Term k="corrigé" /> utilisé · {fmtStake(l.stake)}
              </>
            }
            value={
              <>
                {fmtSigned(used.cev_corrected)}
                <span className="unit">jetons/partie</span>
              </>
            }
            sub={
              <>
                <StatN n={used.games} ci={used.cev_ci95 ?? null} />
                R1 : {fmtNum(used.r1_violations)} infraction{used.r1_violations > 1 ? 's' : ''}
              </>
            }
            tone={used.cev_corrected >= (p.current.criterion.cev_corrected_min ?? 55) ? 'gain' : 'loss'}
          />
        )}
      </Tiles>
      {p.move_down?.text && (
        <p className="small mt-1">
          <Status kind="warn">règle de retour</Status> {p.move_down.text}
        </p>
      )}

      <Section title="Échelle des paliers" aside={`${p.config.source} (v${p.config.version}, ${p.config.date}) ; recalculée à chaque import`}>
        <div className="panel">
          <ol className="timeline">
            {p.ladder.map((s) => {
              const isCur = s.id === p.current.id
              const cls = isCur ? (s.status === 'descente' ? 'down' : 'current') : s.id < p.current.id ? 'done' : ''
              return (
                <li key={s.id} className={`tl-step ${cls}`}>
                  <span className="tl-dot" aria-hidden="true" />
                  <div className="tl-head">
                    <strong>
                      {s.id}. {s.label}
                    </strong>
                    <Status kind={STATUS_KIND[s.status] ?? 'neutral'}>{s.status}</Status>
                  </div>
                  <div className="small muted">
                    {criterionText(s)}
                    {s.target_date ? ` · visé pour le ${fmtDate(s.target_date)}` : ''}
                    {s.tables_min ? ` · à partir de ${s.tables_min} tables` : ''}
                  </div>
                  {isCur && (
                    <div className="tl-body">
                      <CritBars criteria={p.criteria} />
                      {moveDownText(s) && <p className="tiny muted mb-0">{moveDownText(s)}</p>}
                    </div>
                  )}
                </li>
              )
            })}
          </ol>
          <Fold plain summary="En clair">
            <ul className="plain-list small">
              {p.texts.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </Fold>
        </div>
      </Section>

      <Simulator l={l} />
      <Overdrive initial={l.overdrive} />

      <Section title="Repères de variance" aside={`σ = ${fmtNum(p.variance.sigma)} jetons par partie ; fourchette = ±1,96 σ/√n`}>
        <div className="grid-2">
          <div className="panel">
            <p className="small">
              Avec {fmtNum(p.variance.games)} parties, la fourchette à 95 % du CEV est de <strong>±{fmtNum(p.variance.ci_half_width)}</strong> jetons/partie.
            </p>
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th className="num">Parties</th>
                    <th>Ce que ça permet</th>
                    <th className="num">± à 95 %</th>
                  </tr>
                </thead>
                <tbody>
                  {p.variance.landmarks.map((lm) => (
                    <tr key={lm.games} className={lm.games <= p.variance.games ? '' : 'row-excluded'}>
                      <td className="num">{fmtNum(lm.games)}</td>
                      <td>{lm.label}</td>
                      <td className="num">±{fmtNum(lm.ci_half_width)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="panel">
            <h3>Par cave et par nombre de tables</h3>
            {p.warnings.map((w) => (
              <p key={w.tables} className="small">
                <Status kind="warn">attention</Status> {w.text} — référence {fmtSigned(w.reference_cev)} sur {fmtNum(w.reference_games)} parties ; <Badge n={w.games} label="parties à ce nombre de tables" />
              </p>
            ))}
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th>Cave</th>
                    <th className="num">Parties</th>
                    <th className="num">CEV corrigé</th>
                    <th className="num">Réel</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(l.stats_by_stake)
                    .sort((a, b) => Number(a[0]) - Number(b[0]))
                    .map(([stake, s]) => (
                      <tr key={stake} className={Number(stake) === l.stake ? 'row-taken' : ''}>
                        <td>{fmtStake(Number(stake))}</td>
                        <td className="num">
                          {fmtNum(s.games)} <Badge n={s.games} label="parties" />
                        </td>
                        <td className={`num ${s.cev_corrected >= 38 ? 'gain' : 'loss'}`} title={s.cev_ci95 ? fmtCI(s.cev_ci95) : undefined}>
                          {fmtSigned(s.cev_corrected)}
                        </td>
                        <td className="num">{s.real_eur !== undefined ? fmtEur(s.real_eur, { signed: true }) : '—'}</td>
                      </tr>
                    ))}
                  {Object.entries(l.stats_by_tables).map(([t, s]) => (
                    <tr key={`t${t}`}>
                      <td className="muted">{t} table(s)</td>
                      <td className="num">
                        {fmtNum(s.games)} <Badge n={s.games} label="parties" />
                      </td>
                      <td className={`num ${s.cev >= 38 ? 'gain' : 'loss'}`}>{fmtSigned(s.cev)}</td>
                      <td className="num muted">—</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </Section>
    </>
  )
}

function BankrollForm({ current, onSaved }: { current: number; onSaved: () => void }) {
  const [value, setValue] = useState(String(current))
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  async function submit(e: FormEvent) {
    e.preventDefault()
    const v = Number(value.replace(',', '.'))
    if (!Number.isFinite(v) || v < 0) {
      setMsg('Montant invalide.')
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      await api.settings({ bankroll_eur: v })
      setMsg(`Enregistrée : ${fmtEur(v)} ; paliers recalculés.`)
      onSaved()
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} className="row" style={{ gap: '0.35rem', marginTop: '0.2rem' }}>
      <input type="text" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} style={{ width: '5.5rem', padding: '0.2rem 0.4rem' }} aria-label="Bankroll en euros (à saisir à la main)" />
      <button type="submit" className="btn btn-small" disabled={busy}>
        {busy ? '…' : 'Mettre à jour'}
      </button>
      <span className="tiny muted">{msg ?? 'à saisir à la main'}</span>
    </form>
  )
}

// ----------------------------------------------------------------------------- simulateur

const STAKES = [1, 2, 5, 10]

function Simulator({ l }: { l: Ladder }) {
  const d = l.progress.simulator_defaults
  const base = l.progress.stats_used?.cev_corrected ?? l.simulation.params.cev
  const [cev, setCev] = useState(Math.round(base))
  const [start, setStart] = useState(String(Math.round(l.bankroll_eur)))
  const [stake, setStake] = useState(l.stake)
  const [target, setTarget] = useState(String(d.target_eur))
  const [runs, setRuns] = useState(d.runs > 2000 ? 2000 : d.runs)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<Simulation | null>(null)

  async function run(e?: FormEvent) {
    e?.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setResult(await api.simulate({ cev, start_eur: Number(start.replace(',', '.')), start_stake: stake, target: Number(target.replace(',', '.')), runs }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const shown = result ?? l.simulation
  const pby = Object.entries(shown.p_target_by_games).map(([g, pr]) => ({ label: fmtNum(Number(g)), value: pr * 100, sub: `${g} parties` }))
  return (
    <Section title="Simulateur Monte Carlo" aside={`P(victoire) tirée du CEV ; ${shown.params.table}`}>
      <FilterBar onSubmit={run}>
        <label className="field" style={{ minWidth: 220 }}>
          <span>
            CEV supposé : <strong>{fmtSigned(cev)}</strong> jetons/partie
          </span>
          <input type="range" min={-60} max={150} step={1} value={cev} onChange={(e) => setCev(Number(e.target.value))} aria-label="CEV supposé" />
        </label>
        <label className="field">
          Départ (€)
          <input type="text" inputMode="decimal" value={start} onChange={(e) => setStart(e.target.value)} style={{ width: 90 }} />
        </label>
        <label className="field">
          Cave
          <select value={stake} onChange={(e) => setStake(Number(e.target.value))}>
            {STAKES.map((s) => (
              <option key={s} value={s}>
                {fmtStake(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Objectif (€)
          <input type="text" inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} style={{ width: 90 }} />
        </label>
        <label className="field">
          Trajectoires
          <select value={runs} onChange={(e) => setRuns(Number(e.target.value))}>
            {[500, 1000, 2000, 4000].map((r) => (
              <option key={r} value={r}>
                {fmtNum(r)}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Simulation…' : 'Simuler'}
        </button>
      </FilterBar>
      {error && <ErrorBox error={error} />}
      <p className="small muted">
        {result ? 'Ta simulation' : 'Simulation de référence (CEV corrigé courant, calculée à l’import)'} : CEV {fmtSigned(shown.params.cev)} · départ {fmtEur(shown.params.start_eur, { decimals: 0 })} à {fmtStake(shown.params.start_stake)} · repli à {fmtStake(shown.params.down_stake)} sous{' '}
        {fmtEur(shown.params.move_down_below, { decimals: 0 })} · objectif {fmtEur(shown.params.target, { decimals: 0 })} · {fmtNum(shown.runs)} trajectoires × {fmtNum(shown.max_games)} parties.
      </p>
      <Tiles cols={4}>
        <Tile label={`P(objectif avant ${fmtNum(shown.max_games)} parties)`} value={fmtPct(shown.p_target)} sub={`${fmtNum(shown.games_to_target.n)} trajectoires abouties sur ${fmtNum(shown.runs)} (Monte Carlo)`} tone={shown.p_target >= 0.5 ? 'gain' : 'loss'} />
        <Tile label="Parties jusqu'à l'objectif" value={shown.games_to_target.median !== null ? fmtNum(shown.games_to_target.median) : '—'} sub={shown.games_to_target.q25 !== null && shown.games_to_target.q75 !== null ? `médiane ; 25–75 % : ${fmtNum(shown.games_to_target.q25)}–${fmtNum(shown.games_to_target.q75)}` : 'aucune trajectoire aboutie'} tone="muted" />
        <Tile label="P(retour à la cave du dessous)" value={fmtPct(shown.p_move_down)} sub={`${fmtNum(shown.move_downs_mean, 2)} retour(s) en moyenne ; ${fmtPct(shown.share_games_at_down_stake)} des parties en dessous`} tone="muted" />
        <Tile label="P(faillite)" value={fmtPct(shown.p_bust)} sub={`bankroll < ${fmtEur(shown.params.bust_below_eur, { decimals: 0 })}${shown.games_to_bust.median !== null ? ` ; médiane ${fmtNum(shown.games_to_bust.median)} parties` : ''}`} tone={shown.p_bust > 0.2 ? 'loss' : 'muted'} />
      </Tiles>
      <div className="panel mt-2">
        <h3>Issue des trajectoires</h3>
        <StackBar
          ariaLabel="Répartition des issues : objectif atteint, inachevée, faillite"
          parts={[
            { label: 'objectif atteint', value: shown.p_target, color: 'var(--pos)' },
            { label: 'inachevée', value: shown.p_unfinished, color: 'var(--neutral-mid)' },
            { label: 'faillite', value: shown.p_bust, color: 'var(--neg)' },
          ]}
        />
        {shown.final_bankroll_unfinished.median !== null && <p className="tiny muted mb-0">Inachevées : bankroll finale médiane {fmtEur(shown.final_bankroll_unfinished.median, { decimals: 0 })}.</p>}
      </div>
      <div className="grid-2 mt-2">
        <div className="panel">
          <BarChart ariaLabel="Probabilité d'atteindre l'objectif selon le nombre de parties" title="P(objectif) selon le nombre de parties" data={pby} yFormat={(v) => `${fmtNum(v, 0)}${NBSP}%`} values="all" height={160} />
        </div>
        <div className="panel">
          <h3>En clair</h3>
          {shown.lines && shown.lines.length > 0 ? (
            <ul className="plain-list small">
              {shown.lines.slice(0, 4).map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          ) : (
            <p className="small muted">Lance une simulation pour avoir les phrases de synthèse.</p>
          )}
          <Fold plain summary="Repères V10">
            <p className="small muted">
              {d.v10_targets && Array.isArray(d.v10_targets) ? (d.v10_targets as { cev: number; p_target: number; median_games: number }[]).map((t) => `CEV ${fmtSigned(t.cev)} → ≈ ${fmtPct(t.p_target)}, médiane ≈ ${fmtNum(t.median_games)} parties`).join(' ; ') : '—'} (départ 150 €, objectif 375 €).
            </p>
          </Fold>
        </div>
      </div>
    </Section>
  )
}

// ----------------------------------------------------------------------------- Overdrive

function Overdrive({ initial }: { initial: OverdrivePlan }) {
  const [gpd, setGpd] = useState(String(Math.round(initial.inputs.games_per_day * 10) / 10).replace('.', ','))
  const [stake, setStake] = useState(initial.inputs.stake)
  const [plan, setPlan] = useState<OverdrivePlan>(initial)
  const [example, setExample] = useState<OverdrivePlan | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const r = await api.overdrive({ games_per_day: Number(gpd.replace(',', '.')), stake })
      setPlan(r.plan)
      setExample(r.example)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Section title="Planificateur Overdrive" aside={plan.source.label}>
      <div className="panel">
        <FilterBar onSubmit={run}>
          <label className="field">
            Parties par jour
            <input type="text" inputMode="decimal" value={gpd} onChange={(e) => setGpd(e.target.value)} style={{ width: 80 }} />
          </label>
          <label className="field">
            Cave
            <select value={stake} onChange={(e) => setStake(Number(e.target.value))}>
              {STAKES.map((s) => (
                <option key={s} value={s}>
                  {fmtStake(s)}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="btn btn-primary btn-small" disabled={busy}>
            {busy ? 'Calcul…' : 'Calculer'}
          </button>
        </FilterBar>
        {error && <ErrorBox error={error} />}
        <div className="kpis">
          <Kpi label="Statut du mois" value={plan.status} sub={`${fmtNum(plan.miles_month)} Miles${plan.next_status ? ` · ${plan.next_status.status} à ${fmtNum(plan.next_status.miles_min)}` : ''}`} tone="accent" />
          <Kpi label="Bonus du mois" value={fmtEur(plan.bonus_eur_month)} sub={`${fmtEur(plan.bonus_eur_month_boosted)} boosté (×${fmtNum(plan.boost_factor_max)}${plan.boost_sustainable ? ', tenable' : ', pas tenable'})`} tone={plan.bonus_eur_month > 0 ? 'gain' : 'muted'} />
          <Kpi label="Parties par déblocage" value={fmtNum(plan.games_per_unlock)} sub={`tous les ${fmtNum(plan.days_per_unlock, 1)} jours`} tone="muted" />
          <Kpi label="Cashback implicite" value={`${fmtNum(plan.cashback_pct, 1)}${NBSP}%`} sub={`${fmtNum(plan.cashback_pct_boosted, 1)} % boosté · loin des 25 % qui comptent à 10 €`} tone="muted" />
        </div>
        <p className="small muted">
          {fmtNum(plan.inputs.games_per_day, 1)} parties/jour à {fmtStake(plan.inputs.stake)} sur {fmtNum(plan.inputs.days)} jours = {fmtNum(plan.games_month)} parties, {fmtEur(plan.rake_eur_month)} de commission ({fmtEur(plan.rake_eur_per_game)} par partie).
        </p>
        <Fold plain summary="Table des statuts">
          <div className="table-wrap">
            <table className="table table-compact table-mid">
              <thead>
                <tr>
                  <th>Statut</th>
                  <th className="num">Miles</th>
                  <th className="num">×</th>
                  <th className="num">Bonus</th>
                  <th className="num">Parties / déblocage</th>
                  <th className="num">Cashback</th>
                </tr>
              </thead>
              <tbody>
                {plan.statuses.map((s) => (
                  <tr key={s.status} className={s.status === plan.status ? 'row-taken' : ''}>
                    <td>{s.status}</td>
                    <td className="num">
                      {fmtNum(s.miles_min)}–{fmtNum(s.miles_max)}
                    </td>
                    <td className="num">{fmtNum(s.miles_multiplier, 2)}</td>
                    <td className="num">{fmtEur(s.bonus_eur)}</td>
                    <td className="num">{fmtNum(s.games_per_unlock)}</td>
                    <td className="num">{fmtNum(s.cashback_pct, 1)} %</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {example && (
            <p className="small muted">
              Exemple officiel : {fmtNum(example.games_month)} parties/mois à {fmtStake(example.inputs.stake)} = {fmtEur(example.rake_eur_month)} de commission → {example.status} → {fmtEur(example.bonus_eur_month)} ({fmtEur(example.bonus_eur_month_boosted)} boosté).
            </p>
          )}
          <p className="tiny muted">Source : {plan.source.source} ({plan.source.date}). Le Challenge Expresso n'est pas modélisé.</p>
        </Fold>
      </div>
    </Section>
  )
}
