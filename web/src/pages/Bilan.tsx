import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, bilanPlein, type BilanPlein, type CevMethod, type LeakExample, type WMode } from '../api'
import { useApi } from '../useApi'
import { fmtCI, fmtDate, fmtDateTime, fmtEur, fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { handIdx, STREET_FR } from '../decisionText'
import { AuditTable } from './Fuites'
import { Badge, ErrorBox, Loading, Notice, Pct, Reserved, Section, Signed, Term, Tile, Tiles } from '../components/ui'
import { Bars } from '../components/Bars'
import { DateField, StakeField, usePeriodFilters } from './Filters'

const ZONE_ORDER = ['3J préflop', '3J postflop', 'limpé', 'HU préflop', 'HU postflop']
const POS_ORDER = ['BTN', 'SB 3J', 'BB 3J', 'SB HU', 'BB HU']
const METHOD_LABEL: Record<CevMethod, string> = { hero_called: 'dernière action du héros (hero_called)', last_action: 'dernière action de la main (last_action)' }
const WMODE_LABEL: Record<WMode, string> = { places: 'places (vainqueur 2,774 ; 2e 0,0096 ; 3e 0,0064)', winner: 'vainqueur seul (2,774)', pool: 'dotation moyenne (2,79)' }

function ordered(obj: Record<string, number>, order: string[]) {
  const keys = [...order.filter((k) => k in obj), ...Object.keys(obj).filter((k) => !order.includes(k))]
  return keys.map((k) => ({ label: k, value: obj[k] ?? 0 }))
}

export function BilanPage() {
  const f = usePeriodFilters()
  const method = (f.sp.get('method') as CevMethod | null) ?? 'hero_called'
  const wMode = (f.sp.get('w_mode') as WMode | null) ?? 'places'
  const [since, setSince] = useState(f.since)
  const [until, setUntil] = useState(f.until)
  useEffect(() => setSince(f.since), [f.since])
  useEffect(() => setUntil(f.until), [f.until])

  const status = useApi(() => api.status(), [])
  const datesOk = f.sinceOk && f.untilOk
  const bilan = useApi(
    () => (datesOk ? api.bilan({ since: f.since, until: f.until, stake: f.stake, method, w_mode: wMode }) : Promise.reject(new Error('date invalide'))),
    [f.since, f.until, f.stake, method, wMode, datesOk],
  )

  function apply(e: FormEvent) {
    e.preventDefault()
    f.set({ since: since.trim(), until: until.trim() })
  }

  return (
    <div className="page">
      <h1>Bilan</h1>
      <p className="lead">
        D'abord le niveau de jeu chance retirée (<Term k="CEV" />), ensuite seulement le résultat en euros. Toutes les fourchettes sont à 95 %.
      </p>

      <form className="filters" onSubmit={apply}>
        <DateField label="Depuis" value={since} ok={!since || f.sinceOk || since !== f.since} onChange={setSince} />
        <DateField label="Jusqu'au" value={until} ok={!until || f.untilOk || until !== f.until} onChange={setUntil} />
        <StakeField value={f.stake} stakes={status.data?.stakes ?? []} onChange={(v) => f.set({ stake: v })} />
        <label className="field">
          Méthode CEV (rue de la chance des tapis)
          <select value={method} onChange={(e) => f.set({ method: e.target.value })}>
            <option value="hero_called">hero_called — dernière action du héros (défaut)</option>
            <option value="last_action">last_action — dernière action de la main (bilans 3–15)</option>
          </select>
        </label>
        <label className="field">
          Mode euros (valeur d'une victoire)
          <select value={wMode} onChange={(e) => f.set({ w_mode: e.target.value })}>
            <option value="places">places (défaut)</option>
            <option value="winner">vainqueur seul</option>
            <option value="pool">dotation moyenne</option>
          </select>
        </label>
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

      {bilan.loading && datesOk && <Loading text="Calcul du bilan (bootstrap 1 000 tirages)…" />}
      {bilan.error && datesOk && <ErrorBox error={bilan.error} retry={bilan.reload} />}
      {bilan.data && !bilanPlein(bilan.data) && (
        <Notice>
          <strong>Aucune partie</strong> dans cette période{f.stake ? ` à ${fmtStake(Number(f.stake))}` : ''}. Élargis les filtres.
        </Notice>
      )}
      {bilan.data && bilanPlein(bilan.data) && <BilanPlein b={bilan.data} filters={{ since: f.since, until: f.until, stake: f.stake }} />}
    </div>
  )
}

function BilanPlein({ b, filters }: { b: BilanPlein; filters: { since: string; until: string; stake: string } }) {
  const be = b.breakeven[b.w_mode]
  const period = `${b.since ? `du ${fmtDate(b.since)}` : 'depuis le début'}${b.until ? ` au ${fmtDate(b.until)}` : ''}${b.stake !== null ? ` · cave ${fmtStake(b.stake)}` : ' · toutes caves'}`
  const reached = [...b.landmarks].filter(([n]) => n <= b.games).pop()
  const next = b.landmarks.find(([n]) => n > b.games)
  const winRate = b.wins / b.games
  const expRate = b.expected_wins / b.games
  const allinRate = b.allins ? b.allins_won / b.allins : 0
  const allinExpRate = b.allins ? b.allins_expected / b.allins : 0
  const halfWidth = (n: number) => (1.96 * b.cev_sd) / Math.sqrt(n)

  return (
    <>
      <p className="small muted">
        {fmtNum(b.games)} parties {period} · <Badge n={b.games} label="parties" /> · méthode {METHOD_LABEL[b.method]} · euros en mode {WMODE_LABEL[b.w_mode]}
      </p>

      {/* (a) niveau de jeu, chance retirée */}
      <Section title={<>Niveau de jeu, chance retirée</>} aside="jetons par partie ; fourchettes à 95 %">
        <Tiles>
          <Tile
            label={
              <>
                <Term k="CEV" /> (chance des tapis retirée)
              </>
            }
            value={`${fmtSigned(b.cev)} jetons/partie`}
            sub={`${fmtCI(b.cev_ci95)} · méthode ${b.method}`}
            tone={b.cev >= be ? 'gain' : 'loss'}
          />
          <Tile
            label={
              <>
                CEV <Term k="corrigé" /> (cartes reçues retirées aussi)
              </>
            }
            value={`${fmtSigned(b.cev_corrected)} jetons/partie`}
            sub={`${fmtCI(b.cev_corrected_ci95)} · cartes reçues : ${fmtSigned(b.card_luck_per_game, 1)}/partie (base ${fmtNum(b.card_luck_base_hands)} mains)`}
            tone={b.cev_corrected >= be ? 'gain' : 'loss'}
          />
          <Tile
            label={<Term k="point mort" />}
            value={`${fmtSigned(be, 1)} jetons/partie`}
            sub={`mode ${b.w_mode} · pool ${fmtSigned(b.breakeven.pool, 1)} · places ${fmtSigned(b.breakeven.places, 1)} · winner ${fmtSigned(b.breakeven.winner, 1)}`}
            tone="muted"
          />
          <Tile
            label={`P(niveau > ${fmtSigned(38)})`}
            value={fmtPct(b.p_above_38)}
            sub={`probabilité que le vrai CEV dépasse le point mort (bootstrap sur ${fmtNum(b.games)} parties)`}
          />
          <Tile
            label={`P(niveau > ${fmtSigned(55)})`}
            value={fmtPct(b.p_above_55)}
            sub={`seuil des paliers de montée (bootstrap sur ${fmtNum(b.games)} parties)`}
          />
          <Tile
            label={
              <>
                <Term k="σ" /> mesuré
              </>
            }
            value={`${fmtNum(b.cev_sd)} jetons`}
            sub={`écart-type d'une partie à l'autre ; ±${fmtNum(halfWidth(b.games))} à 95 % sur ${fmtNum(b.games)} parties`}
            tone="muted"
          />
        </Tiles>
        <div className="panel" style={{ marginTop: '0.7rem' }}>
          <strong>Taille d'échantillon : {fmtNum(b.games)} parties</strong>
          {reached ? ` : repère « ${reached[1]} » (${fmtNum(reached[0])}) dépassé` : ` : en dessous du premier repère (${fmtNum(b.landmarks[0]?.[0] ?? 300)} parties)`}
          {next ? ` ; « ${next[1]} » à ${fmtNum(next[0])} parties, pas encore atteint.` : '.'}
          <div className="landmarks" aria-label="repères d'échantillon">
            {b.landmarks.map(([n, label]) => (
              <div key={n} className={`landmark${n <= b.games ? ' reached' : ''}`} title={`${fmtNum(n)} parties : ${label}`}>
                <strong>{fmtNum(n)}</strong>
                {label}
              </div>
            ))}
          </div>
        </div>
      </Section>

      {/* (b) résultat */}
      <Section title="Résultat" aside="réel = mérité + tapis + multiplicateurs + cartes">
        <div className="equation">
          <Signed value={b.real_eur}>
            <strong>{fmtEur(b.real_eur, { signed: true })}</strong>
          </Signed>{' '}
          réel <span className="op">=</span>
          <Signed value={b.merit_corrected_eur}>{fmtEur(b.merit_corrected_eur, { signed: true })}</Signed> mérité <span className="op">+</span>
          <Signed value={b.allin_luck_eur}>{fmtEur(b.allin_luck_eur, { signed: true })}</Signed> tapis <span className="op">+</span>
          <Signed value={b.multiplier_luck_eur}>{fmtEur(b.multiplier_luck_eur, { signed: true })}</Signed> multiplicateurs <span className="op">+</span>
          <Signed value={b.cards_luck_eur}>{fmtEur(b.cards_luck_eur, { signed: true })}</Signed> cartes
        </div>
        <Tiles>
          <Tile label="Réel" value={fmtEur(b.real_eur, { signed: true })} sub={`sur ${fmtNum(b.games)} parties`} tone={b.real_eur >= 0 ? 'gain' : 'loss'} />
          <Tile
            label={
              <>
                <Term k="mérité" /> (niveau de jeu, chance retirée)
              </>
            }
            value={fmtEur(b.merit_corrected_eur, { signed: true })}
            sub={`d'après le CEV corrigé ; avec les cartes reçues comprises : ${fmtEur(b.merit_eur, { signed: true })}`}
            tone={b.merit_corrected_eur >= 0 ? 'gain' : 'loss'}
          />
          <Tile
            label={
              <>
                Chance des <Term k="tapis" />
              </>
            }
            value={fmtEur(b.allin_luck_eur, { signed: true })}
            sub="écart entre ce que les tapis ont rapporté et leur équité"
            tone={b.allin_luck_eur >= 0 ? 'gain' : 'loss'}
          />
          <Tile
            label={
              <>
                Chance des <Term k="multiplicateur">multiplicateurs</Term>
              </>
            }
            value={fmtEur(b.multiplier_luck_eur, { signed: true })}
            sub="prix touchés moins la dotation moyenne attendue ; détail x2 / x4+ ci-contre"
            tone={b.multiplier_luck_eur >= 0 ? 'gain' : 'loss'}
          />
          <Tile label="Multiplicateurs x2" value={fmtEur(b.multiplier_luck_x2_eur, { signed: true })} sub="parties gagnées à x2 : moins que la dotation moyenne" tone={b.multiplier_luck_x2_eur >= 0 ? 'gain' : 'loss'} />
          <Tile label="Multiplicateurs x4 et plus" value={fmtEur(b.multiplier_luck_x4plus_eur, { signed: true })} sub="parties gagnées à x4, x5, x10…" tone={b.multiplier_luck_x4plus_eur >= 0 ? 'gain' : 'loss'} />
          <Tile
            label="Chance des cartes reçues"
            value={fmtEur(b.cards_luck_eur, { signed: true })}
            sub={`${fmtSigned(b.card_luck_per_game, 1)} jetons/partie par rapport à la base (${fmtNum(b.card_luck_base_hands)} mains avant la période)`}
            tone={b.cards_luck_eur >= 0 ? 'gain' : 'loss'}
          />
        </Tiles>
      </Section>

      {/* (c) victoires et tapis */}
      <Section title="Victoires et tapis : réel contre attendu">
        <Tiles>
          <Tile label="Victoires réelles" value={fmtNum(b.wins)} sub={<Pct value={winRate} n={b.games} />} />
          <Tile
            label="Victoires attendues"
            value={fmtNum(b.expected_wins, 1)}
            sub={`${fmtPct(expRate, 1)} d'après le CEV ; ${fmtNum(b.expected_wins_corrected, 1)} d'après le CEV corrigé · écart ${fmtSigned(b.wins - b.expected_wins, 1)}`}
            tone="muted"
          />
          <Tile label="Tapis gagnés" value={fmtNum(b.allins_won, 1)} sub={<Pct value={allinRate} n={b.allins} />} />
          <Tile
            label="Tapis attendus"
            value={fmtNum(b.allins_expected, 1)}
            sub={`${fmtPct(allinExpRate, 1)} d'après l'équité, sur ${fmtNum(b.allins)} tapis · écart ${fmtSigned(b.allins_won - b.allins_expected, 1)}`}
            tone="muted"
          />
        </Tiles>
        <p className="small muted">Un pot partagé compte pour ½ tapis gagné. Les tapis sans cartes adverses montrées ne sont pas corrigés.</p>
      </Section>

      {/* (d) zones et positions */}
      <Section title="Zones et positions" aside="jetons par partie, chance des tapis retirée ; les zones somment au CEV">
        <div className="two-col">
          <div className="panel">
            <h3>Par zone (rue où le pot s'est décidé)</h3>
            <Bars title="CEV par zone" data={ordered(b.zones, ZONE_ORDER)} />
          </div>
          <div className="panel">
            <h3>Par position du héros</h3>
            <Bars title="CEV par position" data={ordered(b.positions, POS_ORDER)} />
          </div>
        </div>
      </Section>

      {/* (e) rappel variance */}
      <Section title="Avant de conclure">
        <Notice>
          Avec <Term k="σ" /> ≈ 430 jetons par partie (ici {fmtNum(b.cev_sd)}), <strong>le CEV d'une séance ne prouve rien</strong> : sur 20 parties la fourchette à 95 % est
          ±{fmtNum(halfWidth(20))} jetons/partie ; sur {fmtNum(b.games)} parties elle est ±{fmtNum(halfWidth(b.games))} ; il faut ≈ 1{NBSP}000 parties pour ±
          {fmtNum(halfWidth(1000))} et ≈ 7{NBSP}000 pour distinguer +40 de +50.
        </Notice>
      </Section>

      {/* emplacements réservés */}
      <Reserved title="CEV glissant" text="Courbe du CEV par tranche de parties avec sa fourchette, pour voir une tendance sans la surinterpréter." />
      <Reserved title="Forces" text="Ce qui rapporte des jetons (bouton à 3, tapis/jeter conforme à Nash, bluffs flop…) avec effectif et tendance." />
      <LeaksBlock filters={filters} />
      <Reserved title="Règles" text="Respect des garde-fous R1–R9 : occurrences, infractions, coût, avec n." />
      <Reserved title="Tilt" text="Détecteurs (12 mains après une perte ≥ 20 BB, état de session, tapis profonds hors liste) avec effectif ; verdict seulement à ≥ 100 occasions." />
      <Reserved title="Ce qui a changé" text="Ce que ce bilan dit de différent du précédent : fuites corrigées, nouvelles dérives, transfert du thème." />
    </>
  )
}

/** Fuites (top 5), erreurs classées (10 plus coûteuses) et drapeaux de l'audit de range, sur les mêmes filtres. */
function LeaksBlock({ filters }: { filters: { since: string; until: string; stake: string } }) {
  const leaks = useApi(() => api.leaks(filters), [filters.since, filters.until, filters.stake])
  const audit = useApi(() => api.audit({ since: filters.since, stake: filters.stake }), [filters.since, filters.stake])
  const q = new URLSearchParams()
  if (filters.since) q.set('since', filters.since)
  if (filters.until) q.set('until', filters.until)
  if (filters.stake) q.set('stake', filters.stake)
  const link = `/fuites${q.toString() ? `?${q}` : ''}`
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
      <Section title="Fuites" aside={<Link to={link}>tout voir : fuites, forces, manques →</Link>}>
        {leaks.loading && <Loading />}
        {leaks.error && <ErrorBox error={leaks.error} retry={leaks.reload} />}
        {d && d.leaks.length === 0 && <p className="muted">Aucune fuite mesurée sur cette période.</p>}
        {d && d.leaks.length > 0 && (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Famille</th>
                  <th className="num">Jetons / 100 parties</th>
                  <th className="num">Occasions</th>
                  <th className="num">Fréquence / 100</th>
                </tr>
              </thead>
              <tbody>
                {d.leaks.slice(0, 5).map((l) => (
                  <tr key={l.family}>
                    <td style={{ whiteSpace: 'normal' }}>{l.label}</td>
                    <td className={`num ${l.chips_per_100 < 0 ? 'loss' : 'gain'}`}>{fmtSigned(l.chips_per_100)}</td>
                    <td className="num">
                      {fmtNum(l.n)} <Badge n={l.n} label="occasions" />
                    </td>
                    <td className="num">{fmtNum(l.freq_per_100, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d?.theme && (
          <p className="small">
            Thème de la semaine : <strong>{d.theme.label}</strong> ({fmtSigned(d.theme.chips_per_100)} jetons / 100 parties, n{NBSP}= {fmtNum(d.theme.n)}).
          </p>
        )}
      </Section>
      <Section title="Erreurs classées" aside="les plus coûteuses en EV, contre la population ; clic → replayer">
        {d && errors.length === 0 && <p className="muted">Aucun exemple sur cette période.</p>}
        {errors.length > 0 && (
          <div className="table-wrap">
            <table className="table">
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
                    <td>
                      <Link to={`/main/${e.hand_id}`}>
                        {fmtDateTime(e.date)} · main {handIdx(e.hand_id)}
                      </Link>
                    </td>
                    <td>{STREET_FR[e.street] ?? e.street}</td>
                    <td style={{ whiteSpace: 'normal' }}>{e.label}</td>
                    <td className="num loss">−{fmtNum(e.delta_ev_bb, 1)}{NBSP}BB</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="small muted">L'API fournit trois exemples par famille : ce classement couvre les familles les plus coûteuses, pas chaque décision.</p>
      </Section>
      <Section title="Audit de range" aside={<Link to={link}>détail par classe de main →</Link>}>
        {audit.loading && <Loading />}
        {audit.error && <ErrorBox error={audit.error} retry={audit.reload} />}
        {audit.data && <AuditTable rows={audit.data.audits} flagsOnly />}
      </Section>
    </>
  )
}
