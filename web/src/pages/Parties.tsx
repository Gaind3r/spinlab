import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, type CevMethod, type TournamentRow } from '../api'
import { useApi } from '../useApi'
import { fmtDateTime, fmtEur, fmtMult, fmtNum, fmtPlace, fmtSigned, fmtStake } from '../format'
import { ErrorBox, Loading, Notice, Signed } from '../components/ui'
import { DateField, StakeField, usePeriodFilters } from './Filters'

const PAGE = 100

export function Flags({ t }: { t: TournamentRow }) {
  const flags: { label: string; cls: string; title: string }[] = []
  if (t.truncated) flags.push({ label: 'coupée', cls: 'badge badge-warn', title: 'historique coupé (fichier incomplet)' })
  if (t.excluded) flags.push({ label: 'hors totaux', cls: 'badge badge-weak', title: 'mains analysées mais partie non comptée dans les totaux' })
  if (!t.has_summary) flags.push({ label: 'sans résumé', cls: 'badge badge-weak', title: 'pas de fichier résumé Winamax' })
  if (flags.length === 0) return null
  return (
    <span className="flags" title={t.exclusion_reason || undefined}>
      {flags.map((f) => (
        <span key={f.label} className={f.cls} title={t.exclusion_reason || f.title}>
          {f.label}
        </span>
      ))}
    </span>
  )
}

export function PartiesPage() {
  const f = usePeriodFilters()
  const nav = useNavigate()
  const method = (f.sp.get('method') as CevMethod | null) ?? 'hero_called'
  const offset = Math.max(0, Number(f.sp.get('offset') ?? 0) || 0)
  const [since, setSince] = useState(f.since)
  const [until, setUntil] = useState(f.until)
  useEffect(() => setSince(f.since), [f.since])
  useEffect(() => setUntil(f.until), [f.until])

  const status = useApi(() => api.status(), [])
  const datesOk = f.sinceOk && f.untilOk
  const list = useApi(
    () => (datesOk ? api.tournaments({ since: f.since, until: f.until, stake: f.stake, limit: PAGE, offset }) : Promise.reject(new Error('date invalide'))),
    [f.since, f.until, f.stake, offset, datesOk],
  )

  function apply(e: FormEvent) {
    e.preventDefault()
    f.set({ since: since.trim(), until: until.trim() })
  }
  function goOffset(o: number) {
    const next = new URLSearchParams(f.sp)
    if (o > 0) next.set('offset', String(o))
    else next.delete('offset')
    nav({ search: next.toString() })
  }

  const total = list.data?.total ?? 0
  const items = list.data?.items ?? []

  return (
    <div className="page">
      <h1>Parties</h1>
      <p className="lead">Chaque ligne est une partie ; clique pour voir ses mains, puis chaque main dans le replayer. Heures de Paris.</p>
      <form className="filters" onSubmit={apply}>
        <DateField label="Depuis" value={since} ok={!since || f.sinceOk || since !== f.since} onChange={setSince} />
        <DateField label="Jusqu'au" value={until} ok={!until || f.untilOk || until !== f.until} onChange={setUntil} />
        <StakeField value={f.stake} stakes={status.data?.stakes ?? []} onChange={(v) => f.set({ stake: v })} />
        <label className="field">
          Méthode CEV
          <select value={method} onChange={(e) => f.set({ method: e.target.value })}>
            <option value="hero_called">hero_called</option>
            <option value="last_action">last_action</option>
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
      {list.loading && datesOk && <Loading />}
      {list.error && datesOk && <ErrorBox error={list.error} retry={list.reload} />}
      {list.data && items.length === 0 && <Notice>Aucune partie pour ces filtres.</Notice>}
      {list.data && items.length > 0 && (
        <>
          <Pager total={total} offset={offset} count={items.length} onGo={goOffset} />
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Cave</th>
                  <th>Place</th>
                  <th>Multi.</th>
                  <th className="num">Résultat €</th>
                  <th className="num">Jetons</th>
                  <th className="num">CEV</th>
                  <th className="num">Mains</th>
                  <th>Drapeaux</th>
                </tr>
              </thead>
              <tbody>
                {items.map((t) => {
                  const cev = method === 'last_action' ? t.cev_last_action : t.cev_hero_called
                  return (
                    <tr key={t.id} className={`clickable${t.excluded ? ' row-excluded' : ''}`} onClick={() => nav(`/parties/${t.id}`)}>
                      <td>
                        <Link to={`/parties/${t.id}`} onClick={(e) => e.stopPropagation()}>
                          {fmtDateTime(t.started_at)}
                        </Link>
                      </td>
                      <td>{fmtStake(t.stake)}</td>
                      <td>{fmtPlace(t.hero_place)}</td>
                      <td>{fmtMult(t.multiplier)}</td>
                      <td className="num">
                        <Signed value={t.hero_result_eur}>{fmtEur(t.hero_result_eur, { signed: true })}</Signed>
                      </td>
                      <td className="num">
                        <Signed value={t.hero_result_chips}>{fmtSigned(t.hero_result_chips)}</Signed>
                      </td>
                      <td className="num">
                        <Signed value={cev}>{fmtSigned(cev)}</Signed>
                      </td>
                      <td className="num">{fmtNum(t.hand_count)}</td>
                      <td>
                        <Flags t={t} />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <Pager total={total} offset={offset} count={items.length} onGo={goOffset} />
          <p className="small muted">
            Jetons et CEV : écart par rapport au tapis de départ (500 jetons) ; le CEV retire la chance des tapis (méthode {method}).
          </p>
        </>
      )}
    </div>
  )
}

function Pager({ total, offset, count, onGo }: { total: number; offset: number; count: number; onGo: (o: number) => void }) {
  const from = offset + 1
  const to = offset + count
  return (
    <div className="pager">
      <span>
        Parties {fmtNum(from)}–{fmtNum(to)} sur {fmtNum(total)}
      </span>
      <span className="btn-row">
        <button type="button" className="btn btn-small" disabled={offset === 0} onClick={() => onGo(Math.max(0, offset - PAGE))}>
          ← Plus récentes
        </button>
        <button type="button" className="btn btn-small" disabled={to >= total} onClick={() => onGo(offset + PAGE)}>
          Plus anciennes →
        </button>
      </span>
    </div>
  )
}
