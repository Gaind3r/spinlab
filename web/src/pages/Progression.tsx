import { useState, type FormEvent } from 'react'
import { api, ApiError, type Criterion, type Ladder, type LadderStep, type OverdrivePlan, type Simulation } from '../api'
import { useApi } from '../useApi'
import { fmtCI, fmtDate, fmtDateTime, fmtEur, fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { Badge, ErrorBox, Loading, Notice, Progress, Section, Term, Tile, Tiles } from '../components/ui'

export function ProgressionPage() {
  const ladder = useApi(() => api.ladder(), [])
  return (
    <div className="page">
      <h1>Progression et paliers</h1>
      <p className="lead">
        Les paliers de montée avec leurs critères chiffrés (CEV corrigé ≥ +55 sur 1 000 parties, zéro infraction au garde-fou R1), la règle de retour, un simulateur Monte Carlo et le planificateur Overdrive. Rien ne distingue +40 de +50 sous ≈ 7 000
        parties : les repères de variance le rappellent.
      </p>
      {ladder.loading && <Loading text="Calcul des paliers…" />}
      {ladder.error && <ErrorBox error={ladder.error} retry={ladder.reload} />}
      {ladder.data && <LadderView l={ladder.data} reload={ladder.reload} />}
    </div>
  )
}

const STATUS_CLS: Record<string, string> = { courant: 'badge badge-accent', palier: 'badge badge-accent', descente: 'badge badge-loss', suivant: 'badge badge-warn', 'à venir': 'badge badge-weak', atteint: 'badge badge-gain' }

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
  if (!s.move_down) return '—'
  return `retour à ${fmtStake(s.move_down.stake)} sous ${fmtEur(s.move_down.below_eur, { decimals: 0 })}${s.move_down.until_eur ? ` jusqu'à ${fmtEur(s.move_down.until_eur, { decimals: 0 })}` : ''}`
}

function LadderView({ l, reload }: { l: Ladder; reload: () => void }) {
  const p = l.progress
  const used = p.stats_used
  return (
    <>
      <Tiles>
        <Tile label="Palier courant" value={p.current.label} sub={<span className={STATUS_CLS[p.current.status] ?? 'badge badge-weak'}>{p.current.status}</span>} tone="accent" />
        <Tile label="Bankroll" value={fmtEur(l.bankroll_eur, { decimals: 0 })} sub={p.note ? p.note : `mise à jour ${fmtDateTime(l.updated_at)}`} />
        <Tile label="Prochain palier" value={p.next ? p.next.label : '—'} sub={p.next ? criterionText(p.next) : 'dernier palier'} tone="muted" />
        <Tile label="Prêt pour le suivant ?" value={p.ready_for_next ? 'oui' : 'pas encore'} sub={p.move_down?.text ?? ''} tone={p.ready_for_next ? 'gain' : 'muted'} />
        {used && (
          <Tile
            label={
              <>
                CEV <Term k="corrigé" /> utilisé ({fmtStake(l.stake)})
              </>
            }
            value={`${fmtSigned(used.cev_corrected)} jetons/partie`}
            sub={`${fmtCI(used.cev_ci95)} · n = ${fmtNum(used.games)} · σ ${fmtNum(used.cev_sd)} · R1 : ${fmtNum(used.r1_violations)} infraction(s)`}
            tone={used.cev_corrected >= (p.current.criterion.cev_corrected_min ?? 55) ? 'gain' : 'loss'}
          />
        )}
      </Tiles>

      <BankrollForm current={l.bankroll_eur} onSaved={reload} />

      <Section title={`Critères du palier « ${p.current.label} »`} aside={`${p.config.source} (v${p.config.version}, ${p.config.date})`}>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Critère</th>
                <th className="num">Valeur</th>
                <th className="num">Requis</th>
                <th>Avancement</th>
                <th>État</th>
              </tr>
            </thead>
            <tbody>
              {p.criteria.map((c) => (
                <CriterionRow key={c.id} c={c} />
              ))}
            </tbody>
          </table>
        </div>
        <ul className="plain-list small" style={{ marginTop: '0.5rem' }}>
          {p.texts.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      </Section>

      <Section title="Échelle des paliers" aside="valeurs initiales de config/ladder.yaml ; recalculées à chaque import">
        <ol className="ladder">
          {p.ladder.map((s) => (
            <li key={s.id} className={`ladder-step${s.id === p.current.id ? ' current' : ''}`}>
              <div className="leak-head">
                <strong>
                  {s.id}. {s.label}
                </strong>
                <span className={STATUS_CLS[s.status] ?? 'badge badge-weak'}>{s.status}</span>
              </div>
              <div className="small">{criterionText(s)}</div>
              <div className="small muted">
                {moveDownText(s)}
                {s.target_date ? ` · visé pour le ${fmtDate(s.target_date)}` : ''}
                {s.tables_min ? ` · à partir de ${s.tables_min} tables` : ''}
              </div>
            </li>
          ))}
        </ol>
      </Section>

      <Section title="Par cave et par nombre de tables" aside="CEV en jetons/partie, chance des tapis retirée">
        {p.warnings.map((w) => (
          <Notice key={w.tables} tone="warn">
            <strong>{w.text}</strong> — référence : {fmtSigned(w.reference_cev)} sur {fmtNum(w.reference_games)} parties à 2 tables ; <Badge n={w.games} label="parties à ce nombre de tables" />. Sous 100 parties, l'écart ne prouve rien.
          </Notice>
        ))}
        <div className="two-col">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Cave</th>
                  <th className="num">Parties</th>
                  <th className="num">CEV</th>
                  <th className="num">Corrigé</th>
                  <th>Fourchette 95 %</th>
                  <th className="num">R1</th>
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
                      <td className={`num ${s.cev >= 38 ? 'gain' : 'loss'}`}>{fmtSigned(s.cev)}</td>
                      <td className={`num ${s.cev_corrected >= 38 ? 'gain' : 'loss'}`}>{fmtSigned(s.cev_corrected)}</td>
                      <td>{s.cev_ci95 ? fmtCI(s.cev_ci95) : '—'}</td>
                      <td className="num">{fmtNum(s.r1_violations)}</td>
                      <td className="num">{s.real_eur !== undefined ? fmtEur(s.real_eur, { signed: true }) : '—'}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Tables ouvertes</th>
                  <th className="num">Parties</th>
                  <th className="num">CEV</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(l.stats_by_tables).map(([t, s]) => (
                  <tr key={t}>
                    <td>{t}</td>
                    <td className="num">
                      {fmtNum(s.games)} <Badge n={s.games} label="parties" />
                    </td>
                    <td className={`num ${s.cev >= 38 ? 'gain' : 'loss'}`}>{fmtSigned(s.cev)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </Section>

      <Section title="Repères de variance" aside={`σ = ${fmtNum(p.variance.sigma)} jetons par partie ; fourchette = ±1,96 σ/√n`}>
        <p className="small">
          Avec {fmtNum(p.variance.games)} parties, la fourchette à 95 % du CEV est de <strong>±{fmtNum(p.variance.ci_half_width)}</strong> jetons/partie.
        </p>
        <div className="landmarks">
          {p.variance.landmarks.map((lm) => (
            <div key={lm.games} className={`landmark${lm.games <= p.variance.games ? ' reached' : ''}`} title={`${fmtNum(lm.games)} parties : ${lm.label}, ±${fmtNum(lm.ci_half_width)}`}>
              <strong>{fmtNum(lm.games)}</strong>
              {lm.label} (±{fmtNum(lm.ci_half_width)})
            </div>
          ))}
        </div>
      </Section>

      <Simulator l={l} />
      <Overdrive initial={l.overdrive} />
    </>
  )
}

function CriterionRow({ c }: { c: Criterion }) {
  const isCev = c.id === 'cev_corrected'
  const isMax = c.id === 'r1_violations'
  const ratio = isMax ? (c.value <= c.required ? 1 : 0) : isCev ? Math.max(0, Math.min(1, (c.value + 50) / (c.required + 50))) : c.required ? c.value / c.required : 0
  const fmt = (x: number) => (isCev ? fmtSigned(x) : fmtNum(x))
  return (
    <tr>
      <td style={{ whiteSpace: 'normal' }}>
        {c.label}
        {c.note ? <span className="small muted"> — {c.note}</span> : null}
      </td>
      <td className="num">
        {fmt(c.value)}
        {isCev && c.ci_95 ? <div className="small muted">{fmtCI(c.ci_95)}</div> : null}
        {typeof c.n === 'number' ? (
          <div className="small muted">
            n = {fmtNum(c.n)} <Badge n={c.n} label="parties" />
          </div>
        ) : null}
      </td>
      <td className="num">
        {isMax ? '≤ ' : isCev ? '≥ ' : ''}
        {fmt(c.required)} {c.unit}
      </td>
      <td style={{ minWidth: 160 }}>
        <Progress value={ratio} tone={c.done ? 'gain' : 'accent'} label={c.label} />
        <div className="small muted">{c.done ? 'fait' : `reste ${fmt(c.remaining)} ${c.unit}`}</div>
      </td>
      <td>{c.done ? <span className="badge badge-gain">fait</span> : <span className="badge badge-warn">à faire</span>}</td>
    </tr>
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
      setMsg(`Bankroll enregistrée : ${fmtEur(v)} ; paliers recalculés.`)
      onSaved()
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="filters" onSubmit={submit}>
      <label className="field">
        Bankroll (€) — à saisir à la main : les historiques ne la donnent pas
        <input type="text" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} style={{ maxWidth: 140 }} />
      </label>
      <button type="submit" className="btn btn-primary" disabled={busy}>
        {busy ? 'Enregistrement…' : 'Mettre à jour'}
      </button>
      {msg && <span className="small muted">{msg}</span>}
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
  return (
    <Section title="Simulateur Monte Carlo" aside={`P(victoire) tirée du CEV ; ${shown.params.table}`}>
      <form className="filters" onSubmit={run}>
        <label className="field" style={{ minWidth: 260 }}>
          CEV supposé : <strong>{fmtSigned(cev)}</strong> jetons/partie
          <input type="range" min={-60} max={150} step={1} value={cev} onChange={(e) => setCev(Number(e.target.value))} aria-label="CEV supposé" />
        </label>
        <label className="field">
          Départ (€)
          <input type="text" inputMode="decimal" value={start} onChange={(e) => setStart(e.target.value)} style={{ maxWidth: 110 }} />
        </label>
        <label className="field">
          Cave de départ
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
          <input type="text" inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} style={{ maxWidth: 110 }} />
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
      </form>
      {error && <ErrorBox error={error} />}
      <p className="small muted">
        {result ? 'Résultat de ta simulation' : 'Simulation de référence (CEV corrigé courant, calculée à l’import)'} : CEV {fmtSigned(shown.params.cev)} · départ {fmtEur(shown.params.start_eur, { decimals: 0 })} à {fmtStake(shown.params.start_stake)} · repli à{' '}
        {fmtStake(shown.params.down_stake)} sous {fmtEur(shown.params.move_down_below, { decimals: 0 })} jusqu'à {fmtEur(shown.params.move_up_at, { decimals: 0 })} · objectif {fmtEur(shown.params.target, { decimals: 0 })} · {fmtNum(shown.runs)} trajectoires × {fmtNum(shown.max_games)} parties (graine{' '}
        {shown.seed}) · {shown.params.payout_mode}
      </p>
      <Tiles>
        <Tile label={`P(objectif avant ${fmtNum(shown.max_games)} parties)`} value={fmtPct(shown.p_target)} sub={`${fmtNum(shown.games_to_target.n)} trajectoires abouties sur ${fmtNum(shown.runs)} (Monte Carlo, pas un effectif de parties)`} tone={shown.p_target >= 0.5 ? 'gain' : 'loss'} />
        <Tile
          label="Parties jusqu'à l'objectif"
          value={shown.games_to_target.median !== null ? `médiane ${fmtNum(shown.games_to_target.median)}` : '—'}
          sub={shown.games_to_target.q25 !== null && shown.games_to_target.q75 !== null ? `25–75 % : ${fmtNum(shown.games_to_target.q25)}–${fmtNum(shown.games_to_target.q75)}` : 'aucune trajectoire aboutie'}
          tone="muted"
        />
        <Tile label="P(retour à la cave du dessous)" value={fmtPct(shown.p_move_down)} sub={`en moyenne ${fmtNum(shown.move_downs_mean, 2)} retour(s) ; ${fmtPct(shown.share_games_at_down_stake)} des parties jouées en dessous`} tone="muted" />
        <Tile label="P(faillite)" value={fmtPct(shown.p_bust)} sub={`bankroll < ${fmtEur(shown.params.bust_below_eur, { decimals: 0 })}${shown.games_to_bust.median !== null ? ` ; médiane ${fmtNum(shown.games_to_bust.median)} parties` : ''}`} tone={shown.p_bust > 0.2 ? 'loss' : 'muted'} />
        <Tile label="Inachevées" value={fmtPct(shown.p_unfinished)} sub={shown.final_bankroll_unfinished.median !== null ? `bankroll finale médiane ${fmtEur(shown.final_bankroll_unfinished.median, { decimals: 0 })}` : 'ni objectif ni faillite'} tone="muted" />
      </Tiles>
      <div className="two-col" style={{ marginTop: '0.7rem' }}>
        <div className="panel">
          <h3>P(objectif) selon le nombre de parties</h3>
          <div className="pby">
            {Object.entries(shown.p_target_by_games).map(([g, pr]) => (
              <div key={g} className="pby-row">
                <span className="pby-label">{fmtNum(Number(g))}</span>
                <Progress value={pr} tone={pr >= 0.5 ? 'gain' : 'accent'} label={`${g} parties`} />
                <span className="pby-value">{fmtPct(pr)}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="panel">
          <h3>En clair</h3>
          {shown.lines && shown.lines.length > 0 ? (
            <ul className="plain-list small">
              {shown.lines.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          ) : (
            <p className="small muted">Lance une simulation pour avoir les phrases de synthèse.</p>
          )}
          <p className="small muted">
            Repères V10 : {d.v10_targets && Array.isArray(d.v10_targets) ? (d.v10_targets as { cev: number; p_target: number; median_games: number }[]).map((t) => `CEV ${fmtSigned(t.cev)} → ≈ ${fmtPct(t.p_target)}, médiane ≈ ${fmtNum(t.median_games)} parties`).join(' ; ') : '—'} (départ 150 €, objectif 375 €).
          </p>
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
      <form className="filters" onSubmit={run}>
        <label className="field">
          Parties par jour
          <input type="text" inputMode="decimal" value={gpd} onChange={(e) => setGpd(e.target.value)} style={{ maxWidth: 100 }} />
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
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Calcul…' : 'Calculer'}
        </button>
      </form>
      {error && <ErrorBox error={error} />}
      <p className="small muted">
        {fmtNum(plan.inputs.games_per_day, 1)} parties/jour à {fmtStake(plan.inputs.stake)} sur {fmtNum(plan.inputs.days)} jours = {fmtNum(plan.games_month)} parties, {fmtEur(plan.rake_eur_month)} de commission ({fmtEur(plan.rake_eur_per_game)} par partie, {fmtPct(plan.inputs.rake_rate)}
        ), {fmtNum(plan.miles_base_month)} Miles × {fmtNum(plan.miles_multiplier, 2)} = {fmtNum(plan.miles_month)} Miles.
      </p>
      <Tiles>
        <Tile label="Statut du mois" value={plan.status} sub={`${fmtNum(plan.status_bounds_miles[0])}–${fmtNum(plan.status_bounds_miles[1])} Miles${plan.next_status ? ` · ${plan.next_status.status} à ${fmtNum(plan.next_status.miles_min)} Miles (${fmtEur(plan.next_status.rake_eur_needed, { decimals: 0 })} de commission)` : ''}`} tone="accent" />
        <Tile label="Bonus du mois" value={fmtEur(plan.bonus_eur_month)} sub={`${fmtEur(plan.bonus_eur_month_boosted)} avec le Boost permanent (×${fmtNum(plan.boost_factor_max)}${plan.boost_sustainable ? ', tenable' : ', pas tenable à ce rythme'}) · attendu ${fmtEur(plan.bonus_eur_month_expected)}`} tone={plan.bonus_eur_month > 0 ? 'gain' : 'muted'} />
        <Tile label="Parties par déblocage" value={fmtNum(plan.games_per_unlock)} sub={`un déblocage tous les ${fmtNum(plan.days_per_unlock, 1)} jours ; ${fmtNum(plan.unlocks_per_month, 1)} par mois`} tone="muted" />
        <Tile label="Cashback implicite" value={fmtNum(plan.cashback_pct, 1) + `${NBSP}%`} sub={`${fmtNum(plan.cashback_pct_boosted, 1)} % boosté · très loin des 25 % qui comptent à 10 €`} tone="muted" />
      </Tiles>
      <div className="table-wrap" style={{ marginTop: '0.7rem' }}>
        <table className="table table-compact">
          <thead>
            <tr>
              <th>Statut</th>
              <th className="num">Miles</th>
              <th className="num">×</th>
              <th className="num">Bonus</th>
              <th className="num">Coût (Miles)</th>
              <th className="num">Parties / déblocage</th>
              <th className="num">Parties pour le statut</th>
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
                <td className="num">{fmtNum(s.bonus_cost_miles)}</td>
                <td className="num">{fmtNum(s.games_per_unlock)}</td>
                <td className="num">{fmtNum(s.games_for_status)}</td>
                <td className="num">
                  {fmtNum(s.cashback_pct, 1)} % ({fmtNum(s.cashback_pct_boosted, 1)} % boosté)
                </td>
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
      <p className="small muted">Source : {plan.source.source} ({plan.source.date}). Le Challenge Expresso n'est pas modélisé (hors périmètre v2).</p>
    </Section>
  )
}
