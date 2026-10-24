import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { api, bilanPlein, type BilanPlein, type BilanSeries, type CevMethod, type LeakExample, type WMode } from '../api'
import { useApi } from '../useApi'
import { fmtDate, fmtDateTime, fmtDayKey, fmtEur, fmtNum, fmtPct, fmtSigned, fmtStake, fmtWeek, NBSP } from '../format'
import { handIdx, STREET_FR } from '../decisionText'
import { AuditTable, LeakTopList } from './Fuites'
import { Compare, ErrorBox, Fold, Gauge, Kpi, Loading, Notice, Pct, Section, StatN, Term } from '../components/ui'
import { BarChart, DivergingBars, LineChart } from '../components/charts'
import { FilterBar, PeriodFields, StakeField, usePeriodFilters } from './Filters'

const ZONE_ORDER = ['3J préflop', '3J postflop', 'limpé', 'HU préflop', 'HU postflop']
const POS_ORDER = ['BTN', 'SB 3J', 'BB 3J', 'SB HU', 'BB HU']
const METHOD_SHORT: Record<CevMethod, string> = { hero_called: 'dernière action du héros', last_action: 'dernière action de la main' }
const WMODE_SHORT: Record<WMode, string> = { places: 'places', winner: 'vainqueur seul', pool: 'dotation moyenne' }
const LANDMARK_SHORT: Record<string, string> = { rien: 'rien', début: 'début', tendance: 'tendance', 'palier de stable': 'stable', 'verdict provisoire': 'verdict', 'distingue +40 de +50': '+40 / +50' }
const CHART_START = 10 // la courbe commence à la 10e partie ; la bande ±1,96 σ/√n à la 30e (sinon elle écrase l'échelle)
const BAND_START = 30

function ordered(obj: Record<string, number>, order: string[]) {
  const keys = [...order.filter((k) => k in obj), ...Object.keys(obj).filter((k) => !order.includes(k))]
  return keys.map((k) => ({ label: k, value: obj[k] ?? 0 }))
}

export function BilanPage() {
  const f = usePeriodFilters()
  const method = (f.sp.get('method') as CevMethod | null) ?? 'hero_called'
  const wMode = (f.sp.get('w_mode') as WMode | null) ?? 'places'
  const status = useApi(() => api.status(), [])
  const datesOk = f.sinceOk && f.untilOk
  const bilan = useApi(
    () => (datesOk ? api.bilan({ since: f.since, until: f.until, stake: f.stake, method, w_mode: wMode }) : Promise.reject(new Error('date invalide'))),
    [f.since, f.until, f.stake, method, wMode, datesOk],
  )
  const series = useApi(() => (datesOk ? api.bilanSeries({ since: f.since, until: f.until, stake: f.stake, method, window: 100 }) : Promise.reject(new Error('date invalide'))), [f.since, f.until, f.stake, method, datesOk])

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Bilan</h1>
          <p className="lead">
            Le niveau de jeu chance retirée (<Term k="CEV" />) d'abord, les euros ensuite. Fourchettes à 95 %.
          </p>
        </div>
      </div>

      <FilterBar>
        <PeriodFields f={f} />
        <StakeField value={f.stake} stakes={status.data?.stakes ?? []} onChange={(v) => f.set({ stake: v })} />
        <label className="field">
          Méthode CEV
          <select value={method} onChange={(e) => f.set({ method: e.target.value })} title="Rue où la chance des tapis est mesurée">
            <option value="hero_called">hero_called (défaut)</option>
            <option value="last_action">last_action (bilans 3–15)</option>
          </select>
        </label>
        <label className="field">
          Mode euros
          <select value={wMode} onChange={(e) => f.set({ w_mode: e.target.value })} title="Valeur d'une victoire pour convertir le CEV en euros">
            <option value="places">places (défaut)</option>
            <option value="winner">vainqueur seul</option>
            <option value="pool">dotation moyenne</option>
          </select>
        </label>
      </FilterBar>
      {!datesOk && <ErrorBox error="Date invalide : écris JJ/MM, JJ/MM/AAAA ou JJ/MM HHhMM (heure de Paris)." />}

      {bilan.loading && datesOk && !bilan.data && <Loading text="Calcul du bilan (bootstrap 1 000 tirages)…" />}
      {bilan.error && datesOk && <ErrorBox error={bilan.error} retry={bilan.reload} />}
      {bilan.data && !bilanPlein(bilan.data) && (
        <Notice>
          <strong>Aucune partie</strong> dans cette période{f.stake ? ` à ${fmtStake(Number(f.stake))}` : ''}. Élargis les filtres.
        </Notice>
      )}
      {bilan.data && bilanPlein(bilan.data) && (
        <div style={{ opacity: bilan.loading ? 0.6 : 1, transition: 'opacity 0.2s' }}>
          <BilanPleinView b={bilan.data} s={series.data} filters={{ since: f.since, until: f.until, stake: f.stake }} />
        </div>
      )}
    </div>
  )
}

function BilanPleinView({ b, s, filters }: { b: BilanPlein; s: BilanSeries | null; filters: { since: string; until: string; stake: string } }) {
  const be = b.breakeven[b.w_mode]
  const period = `${b.since ? `du ${fmtDate(b.since)}` : 'depuis le début'}${b.until ? ` au ${fmtDate(b.until)}` : ''}${b.stake !== null ? ` · cave ${fmtStake(b.stake)}` : ' · toutes caves'}`
  const reached = [...b.landmarks].filter(([n]) => n <= b.games).pop()
  const next = b.landmarks.find(([n]) => n > b.games)
  const halfWidth = (n: number) => (1.96 * b.cev_sd) / Math.sqrt(n)
  const q = new URLSearchParams()
  if (filters.since) q.set('since', filters.since)
  if (filters.until) q.set('until', filters.until)
  if (filters.stake) q.set('stake', filters.stake)
  const fuitesLink = `/fuites${q.toString() ? `?${q}` : ''}`

  return (
    <>
      <p className="small muted">
        {fmtNum(b.games)} parties {period} · méthode {METHOD_SHORT[b.method]} · euros en mode {WMODE_SHORT[b.w_mode]}
      </p>

      {/* (1) en-tête : chiffre héros + repères */}
      <div className="hero-row">
        <div className="tile hero">
          <div className="tile-label">
            CEV <Term k="corrigé" /> · jetons par partie, chance des tapis et des cartes retirée
          </div>
          <div className={`tile-value ${b.cev_corrected >= be ? 'gain' : 'loss'}`}>
            {fmtSigned(b.cev_corrected)}
            <span className="unit">jetons/partie</span>
          </div>
          <StatN n={b.games} ci={b.cev_corrected_ci95} />
          <div className="tile-sub">
            {b.cev_corrected >= be ? 'au-dessus' : 'en dessous'} du <Term k="point mort" /> ({fmtSigned(be, 1)}) · cartes reçues : {fmtSigned(b.card_luck_per_game, 1)}/partie
          </div>
        </div>
        <div className="panel">
          <div className="kpis">
            <Kpi label={<>CEV brut</>} value={fmtSigned(b.cev)} sub={`[${fmtSigned(b.cev_ci95[0])}${NBSP}; ${fmtSigned(b.cev_ci95[1])}]`} tone={b.cev >= be ? 'gain' : 'loss'} />
            <Kpi label={<Term k="point mort" />} value={fmtSigned(be, 1)} sub={`mode ${WMODE_SHORT[b.w_mode]}`} tone="muted" />
            <Kpi label="P(niveau > +38)" value={fmtPct(b.p_above_38)} sub="bootstrap, pas un effectif" />
            <Kpi label="P(niveau > +55)" value={fmtPct(b.p_above_55)} sub="seuil des paliers" />
          </div>
          <Gauge
            value={b.games}
            marks={b.landmarks.map(([n, label]) => {
              const base = label.replace(/\s*\(.*\)$/, '')
              return { at: n, label: LANDMARK_SHORT[base] ?? base }
            })}
            tone="blue"
            caption={
              <>
                <strong>{fmtNum(b.games)} parties</strong>
                {reached ? ` : repère « ${reached[1].replace(/\s*\(.*\)$/, '')} » dépassé` : ' : en dessous du premier repère'}
                {next ? ` ; « ${next[1].replace(/\s*\(.*\)$/, '')} » à ${fmtNum(next[0])}.` : '.'} <Term k="σ" /> = {fmtNum(b.cev_sd)} : ±{fmtNum(halfWidth(b.games))} ici, ±{fmtNum(halfWidth(1000))} à 1{NBSP}000 parties.
              </>
            }
          />
        </div>
      </div>

      {/* (2) et (3) courbes */}
      <Section title="Courbe du CEV" aside={`CEV cumulé moyen par partie, méthode ${b.method} ; repères : point mort ${fmtSigned(be, 0)} et palier +55`}>
        <div className="panel">{s ? <CevChart s={s} sd={b.cev_sd} be={be} /> : <Loading text="Séries…" />}</div>
      </Section>
      <Section title="Euros cumulés" aside="résultat réel, cave par cave, dans l'ordre des parties">
        <div className="panel">{s ? <EurChart s={s} /> : <Loading text="Séries…" />}</div>
      </Section>

      {/* (4) décomposition */}
      <Section title="D'où vient le résultat" aside="réel = mérité + tapis + multiplicateurs + cartes">
        <div className="panel">
          <div className="panel-head">
            <h3>
              Réel : <span className={b.real_eur >= 0 ? 'gain' : 'loss'}>{fmtEur(b.real_eur, { signed: true })}</span>
            </h3>
            <span className="small muted">sur {fmtNum(b.games)} parties · somme des quatre barres</span>
          </div>
          <DivergingBars
            ariaLabel="Décomposition du résultat en euros"
            unit="€"
            fmt={(v) => fmtEur(v, { signed: true })}
            wideLabel
            data={[
              { label: 'Mérité', value: b.merit_corrected_eur, sub: 'niveau de jeu, chance retirée' },
              { label: 'Chance des tapis', value: b.allin_luck_eur, sub: 'rapporté − équité' },
              { label: 'Multiplicateurs', value: b.multiplier_luck_eur, sub: `x2 ${fmtEur(b.multiplier_luck_x2_eur, { signed: true, decimals: 0 })} · x4+ ${fmtEur(b.multiplier_luck_x4plus_eur, { signed: true, decimals: 0 })}` },
              { label: 'Cartes reçues', value: b.cards_luck_eur, sub: `base ${fmtNum(b.card_luck_base_hands)} mains` },
            ]}
          />
          <Fold summary="Voir le détail" plain>
            <p className="small muted">
              <Term k="mérité" /> = euros qu'aurait rapportés le CEV corrigé avec une chance moyenne ({fmtEur(b.merit_eur, { signed: true })} cartes comprises). Chance des <Term k="tapis" /> = écart entre ce que les tapis ont rapporté et leur équité. Chance des{' '}
              <Term k="multiplicateur">multiplicateurs</Term> = prix touchés moins la dotation moyenne attendue : les parties gagnées à x2 rapportent moins que la moyenne, les x4 et plus davantage. Cartes reçues : {fmtSigned(b.card_luck_per_game, 1)} jetons/partie par rapport aux{' '}
              {fmtNum(b.card_luck_base_hands)} mains d'avant la période.
            </p>
          </Fold>
        </div>
      </Section>

      {/* (5) réel contre attendu */}
      <Section title="Réel contre attendu" aside="victoires d'après le CEV ; tapis d'après l'équité">
        <div className="grid-2">
          <div className="panel">
            <div className="panel-head">
              <h3>Victoires</h3>
              <span className="small">
                écart <span className={b.wins - b.expected_wins >= 0 ? 'gain' : 'loss'}>{fmtSigned(b.wins - b.expected_wins, 1)}</span>
              </span>
            </div>
            <Compare real={b.wins} expected={b.expected_wins} realLabel="réelles" expectedLabel="attendues" fmt={(x) => fmtNum(x, Number.isInteger(x) ? 0 : 1)} />
            <p className="small muted mb-0">
              <Pct value={b.wins / b.games} n={b.games} /> · {fmtNum(b.expected_wins_corrected, 1)} attendues d'après le CEV corrigé
            </p>
          </div>
          <div className="panel">
            <div className="panel-head">
              <h3>Tapis gagnés</h3>
              <span className="small">
                écart <span className={b.allins_won - b.allins_expected >= 0 ? 'gain' : 'loss'}>{fmtSigned(b.allins_won - b.allins_expected, 1)}</span>
              </span>
            </div>
            <Compare real={b.allins_won} expected={b.allins_expected} realLabel="gagnés" expectedLabel="attendus" />
            <p className="small muted mb-0">
              {b.allins ? <Pct value={b.allins_won / b.allins} n={b.allins} /> : '—'} · un pot partagé compte ½ ; sans cartes adverses montrées, pas de correction
            </p>
          </div>
        </div>
      </Section>

      {/* (6) zones et positions */}
      <Section title="Zones et positions" aside="jetons par partie, chance des tapis retirée ; les zones somment au CEV">
        <div className="grid-2">
          <div className="panel">
            <h3>Par zone (rue où le pot s'est décidé)</h3>
            <DivergingBars ariaLabel="CEV par zone" data={ordered(b.zones, ZONE_ORDER)} sorted />
          </div>
          <div className="panel">
            <h3>Par position du héros</h3>
            <DivergingBars ariaLabel="CEV par position" data={ordered(b.positions, POS_ORDER)} sorted />
          </div>
        </div>
      </Section>

      {/* (7) multiplicateurs ; (8) semaines */}
      <Section title="Multiplicateurs tirés" aside="nombre de parties par multiplicateur ; la dotation moyenne attendue vaut ≈ 2,8 caves">
        <div className="panel">{s ? <MultChart s={s} /> : <Loading text="Séries…" />}</div>
      </Section>
      <Section title="Résultats par semaine" aside="euros et CEV moyen par semaine (heure de Paris) ; deux graphiques, une échelle chacun">
        {s ? <WeekCharts s={s} be={be} /> : <Loading text="Séries…" />}
      </Section>

      <LeaksBlock filters={filters} link={fuitesLink} />

      <Section title="Voir aussi">
        <div className="links-row">
          <Link to={fuitesLink}>Fuites, forces et manques</Link>
          <Link to="/seance">Règles de séance et détecteurs de tilt</Link>
          <Link to="/hebdo">Ce qui a changé cette semaine</Link>
          <Link to="/progression">CEV par cave et paliers</Link>
        </div>
      </Section>
    </>
  )
}

// ----------------------------------------------------------------------------- graphiques

function CevChart({ s, sd, be }: { s: BilanSeries; sd: number; be: number }) {
  const g = s.games.slice(CHART_START - 1)
  const data = useMemo(() => {
    const labels = g.map((x) => fmtDate(x.date, false))
    const tipTitles = g.map((x) => `partie n°${fmtNum(x.i)} · ${fmtDateTime(x.date)}`)
    const cum = g.map((x) => x.cev_cum_mean)
    const roll = g.map((x) => x.cev_rolling)
    const lo = g.map((x) => (x.i >= BAND_START ? x.cev_cum_mean - (1.96 * sd) / Math.sqrt(x.i) : null))
    const hi = g.map((x) => (x.i >= BAND_START ? x.cev_cum_mean + (1.96 * sd) / Math.sqrt(x.i) : null))
    return { labels, tipTitles, cum, roll, lo, hi }
  }, [g, sd])
  if (g.length < 2) return <div className="chart-empty">Il faut au moins {CHART_START} parties pour tracer la courbe (ici {fmtNum(s.n)}).</div>
  return (
    <LineChart
      ariaLabel="CEV cumulé moyen par partie avec sa fourchette à 95 %, et CEV glissant"
      labels={data.labels}
      tipTitles={data.tipTitles}
      series={[
        { name: 'CEV cumulé moyen', values: data.cum },
        { name: `CEV glissant (${fmtNum(s.window)} parties)`, values: data.roll, thin: true },
      ]}
      band={{ lo: data.lo, hi: data.hi }}
      hlines={[
        { y: be, label: `point mort ${fmtSigned(be, 0)}` },
        { y: 55, label: 'palier +55' },
      ]}
      height={240}
      yFormat={(v) => fmtSigned(v, 0)}
      unit="jetons/partie"
      sub={`à partir de la ${CHART_START}e partie ; bande ±1,96 σ/√n dès la ${BAND_START}e`}
    />
  )
}

function EurChart({ s }: { s: BilanSeries }) {
  const g = s.games
  if (g.length < 2) return <div className="chart-empty">Pas assez de parties.</div>
  return (
    <LineChart
      ariaLabel="Euros cumulés partie après partie"
      labels={g.map((x) => fmtDate(x.date, false))}
      tipTitles={g.map((x) => `partie n°${fmtNum(x.i)} · ${fmtDateTime(x.date)} · ${fmtStake(x.stake)}`)}
      series={[{ name: 'Euros cumulés', values: g.map((x) => x.eur_cum) }]}
      area
      height={200}
      yFormat={(v) => `${fmtNum(v, 0)}${NBSP}€`}
    />
  )
}

function MultChart({ s }: { s: BilanSeries }) {
  const total = Object.values(s.multipliers).reduce((a, b) => a + b, 0) || 1
  const data = Object.entries(s.multipliers)
    .map(([k, v]) => ({ m: Number(k.replace('x', '')), k, v }))
    .sort((a, b) => a.m - b.m)
    .map((x) => ({ label: x.k, value: x.v, sub: `${fmtPct(x.v / total, 1)} des parties` }))
  return <BarChart ariaLabel="Répartition des multiplicateurs tirés" data={data} height={170} yFormat={(v) => fmtNum(v)} unit="parties" values={data.length <= 8 ? 'all' : 'extremes'} />
}

function WeekCharts({ s, be }: { s: BilanSeries; be: number }) {
  const useWeeks = s.weeks.length >= 2
  const buckets = useWeeks ? s.weeks : s.days.slice(-14)
  const lab = useWeeks ? fmtWeek : fmtDayKey
  if (buckets.length === 0) return <div className="chart-empty">Pas assez de parties.</div>
  return (
    <div className="grid-2">
      <div className="panel">
        <BarChart ariaLabel={`Euros par ${useWeeks ? 'semaine' : 'jour'}`} title="Euros" sub={useWeeks ? 'par semaine' : '14 derniers jours'} data={buckets.map((w) => ({ label: lab(w.key), value: w.eur, sub: `${fmtNum(w.games)} parties · ${fmtNum(w.wins)} victoires` }))} polarity yFormat={(v) => `${fmtNum(v, 0)}${NBSP}€`} height={170} />
      </div>
      <div className="panel">
        <BarChart ariaLabel={`CEV moyen par ${useWeeks ? 'semaine' : 'jour'}`} title="CEV moyen" sub="jetons/partie ; une semaine ne prouve rien (σ ≈ 430)" data={buckets.map((w) => ({ label: lab(w.key), value: w.cev, sub: `${fmtNum(w.games)} parties` }))} polarity yFormat={(v) => fmtSigned(v, 0)} hline={{ y: be, label: `point mort ${fmtSigned(be, 0)}` }} height={170} />
      </div>
    </div>
  )
}

// ----------------------------------------------------------------------------- fuites, erreurs, audit (compacts)

function LeaksBlock({ filters, link }: { filters: { since: string; until: string; stake: string }; link: string }) {
  const leaks = useApi(() => api.leaks({ ...filters, limit: 5 }), [filters.since, filters.until, filters.stake])
  const audit = useApi(() => api.audit({ since: filters.since, stake: filters.stake }), [filters.since, filters.stake])
  const d = leaks.data
  const errors: (LeakExample & { label: string })[] = []
  if (d) {
    const seen = new Set<number>()
    for (const l of [...d.leaks, ...d.missed]) {
      for (const e of l.examples) {
        if (seen.has(e.spot_id)) continue
        seen.add(e.spot_id)
        errors.push({ ...e, label: l.label })
      }
    }
    errors.sort((a, b) => b.delta_ev_bb - a.delta_ev_bb)
  }
  return (
    <>
      <Section title="Ce qui coûte le plus" aside={<Link to={link}>toutes les fuites, forces, manques →</Link>}>
        {leaks.loading && !d && <Loading />}
        {leaks.error && <ErrorBox error={leaks.error} retry={leaks.reload} />}
        {d && d.leaks.length === 0 && <p className="muted">Aucune fuite mesurée sur cette période.</p>}
        {d && d.leaks.length > 0 && (
          <div className="panel">
            <LeakTopList items={d.leaks.slice(0, 5)} compact />
            {d.others && d.others.families > 0 && (
              <p className="small muted mt-1 mb-0">
                et {fmtNum(d.others.families)} autres familles ({fmtSigned(d.others.chips_per_100)} jetons/100) · <Link to={link}>voir plus</Link>
              </p>
            )}
          </div>
        )}
        {errors.length > 0 && (
          <Fold summary={`Erreurs classées : les ${fmtNum(Math.min(10, errors.length))} plus coûteuses en EV (clic → replayer)`}>
            <div className="table-wrap">
              <table className="table table-compact">
                <thead>
                  <tr>
                    <th>Quand</th>
                    <th>Rue</th>
                    <th>Famille</th>
                    <th className="num">EV perdue</th>
                  </tr>
                </thead>
                <tbody>
                  {errors.slice(0, 10).map((e) => (
                    <tr key={e.spot_id}>
                      <td className="nowrap">
                        <Link to={`/main/${e.hand_id}`}>
                          {fmtDateTime(e.date)} · main {handIdx(e.hand_id)}
                        </Link>
                      </td>
                      <td>{STREET_FR[e.street] ?? e.street}</td>
                      <td>{e.label}</td>
                      <td className="num loss">
                        −{fmtNum(e.delta_ev_bb, 1)}
                        {NBSP}BB
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="small muted">L'API fournit trois exemples par famille : ce classement couvre les familles les plus coûteuses, pas chaque décision.</p>
          </Fold>
        )}
      </Section>
      <Section title="Audit de range" aside={<Link to={link}>détail par classe de main →</Link>}>
        {audit.loading && !audit.data && <Loading />}
        {audit.error && <ErrorBox error={audit.error} retry={audit.reload} />}
        {audit.data && <AuditTable rows={audit.data.audits} flagsOnly />}
      </Section>
    </>
  )
}
