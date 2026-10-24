import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { useApi } from '../useApi'
import { fmtBB, fmtDateTime, fmtDuration, fmtEur, fmtMult, fmtNum, fmtPct, fmtPlace, fmtSigned, fmtStake, NBSP } from '../format'
import { BB, ErrorBox, Loading, Notice, Section, Signed, Term, Tile, Tiles } from '../components/ui'
import { Board, HandCards } from '../components/Cards'
import { Flags } from './Parties'

const STREET_FR: Record<string, string> = { preflop: 'préflop', flop: 'flop', turn: 'turn', river: 'river' }

export function PartiePage() {
  const { id } = useParams()
  const nav = useNavigate()
  const d = useApi(() => api.tournament(id ?? ''), [id])

  if (d.loading) return <Loading />
  if (d.error) return <ErrorBox error={d.error} retry={d.reload} />
  if (!d.data) return null
  const t = d.data.tournament
  const hands = d.data.hands
  const cev = t.hero_result_chips !== null ? t.hero_result_chips - hands.reduce((s, h) => s + (h.luck_hero_called ?? 0), 0) : null

  return (
    <div className="page">
      <div className="crumbs">
        <Link to="/parties">Parties</Link> › partie {fmtDateTime(t.started_at)}
      </div>
      <div className="page-head">
        <div>
          <h1>
            Expresso {fmtStake(t.stake)} · {fmtMult(t.multiplier)} · {fmtDateTime(t.started_at, true)}
          </h1>
          <p className="lead">
            {fmtPlace(t.hero_place)} place · {fmtNum(t.hand_count)} mains · {fmtDuration(t.started_at, t.ended_at)} · dotation {fmtEur(t.prize_pool)} · n° {t.id} <Flags t={t} />
          </p>
        </div>
      </div>
      {t.exclusion_reason && <Notice tone="warn">{t.exclusion_reason}</Notice>}
      <Tiles cols={4}>
        <Tile label="Résultat" value={fmtEur(t.hero_result_eur, { signed: true })} sub={`gagné ${fmtEur(t.hero_won_eur)} pour ${fmtEur(t.buyin + t.fee)} (commission ${fmtEur(t.fee)})`} tone={(t.hero_result_eur ?? 0) >= 0 ? 'gain' : 'loss'} />
        <Tile label="Jetons" value={fmtSigned(t.hero_result_chips)} sub="écart par rapport aux 500 de départ" tone={(t.hero_result_chips ?? 0) >= 0 ? 'gain' : 'loss'} />
        <Tile
          label={
            <>
              <Term k="CEV" /> de la partie
            </>
          }
          value={fmtSigned(cev)}
          sub="chance des tapis retirée (hero_called) ; une partie seule ne prouve rien"
          tone={(cev ?? 0) >= 0 ? 'gain' : 'loss'}
        />
        <Tile label="Tapis" value={fmtNum(hands.filter((h) => h.allin).length)} sub={`mains à tapis sur ${fmtNum(hands.length)}`} tone="muted" />
      </Tiles>

      <Section title="Mains" aside="clique sur une main pour la rejouer rue par rue">
        <div className="table-wrap">
          <table className="table table-wide">
            <thead>
              <tr>
                <th>N°</th>
                <th>Heure</th>
                <th>Niveau</th>
                <th>J.</th>
                <th>Position</th>
                <th>Héros</th>
                <th>Tableau</th>
                <th className="num">Résultat</th>
                <th>Zone</th>
                <th>Tapis</th>
                <th className="num">Équité</th>
                <th className="num">Chance</th>
              </tr>
            </thead>
            <tbody>
              {hands.map((h) => {
                const bb = h.level_bb
                return (
                  <tr key={h.id} className="clickable" onClick={() => nav(`/main/${h.id}`)}>
                    <td>
                      <Link to={`/main/${h.id}`} onClick={(e) => e.stopPropagation()}>
                        {h.idx}
                      </Link>
                    </td>
                    <td className="muted nowrap">{fmtDateTime(h.played_at).split(' ')[1]}</td>
                    <td className="nowrap" title={`niveau ${h.level}`}>
                      {fmtNum(h.level_sb)}/{fmtNum(h.level_bb)}
                    </td>
                    <td>{h.players_count}</td>
                    <td className="nowrap">
                      {h.hero_position ?? '—'} <span className="muted small">{fmtBB(h.hero_stack_start, bb, { decimals: 1 })}</span>
                    </td>
                    <td>
                      <HandCards cards={h.hero_cards} size="sm" />
                    </td>
                    <td>
                      <Board cards={h.board} size="sm" placeholders={false} />
                    </td>
                    <td className="num">
                      <BB chips={h.hero_result_chips} bb={bb} signed />
                    </td>
                    <td className="muted small nowrap">{h.zone ?? '—'}</td>
                    <td>
                      {h.allin ? (
                        <span className="badge badge-accent" title={h.allin_street ? `tapis ${STREET_FR[h.allin_street] ?? h.allin_street}` : 'tapis'}>
                          {h.allin_street ? STREET_FR[h.allin_street] ?? h.allin_street : 'tapis'}
                        </span>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td className="num">
                      {h.allin_equity !== null ? (
                        <span title={h.allin_won !== null ? `tapis ${h.allin_won >= 1 ? 'gagné' : h.allin_won > 0 ? 'partagé' : 'perdu'}` : undefined}>
                          {fmtPct(h.allin_equity)}
                          {h.allin_won !== null && (
                            <span className="muted small">
                              {NBSP}
                              {h.allin_won >= 1 ? '✓' : h.allin_won > 0 ? '½' : '✗'}
                            </span>
                          )}
                        </span>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td className="num">
                      {h.luck_hero_called ? (
                        <Signed value={h.luck_hero_called}>{fmtBB(h.luck_hero_called, bb, { signed: true, decimals: 1 })}</Signed>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <p className="tiny muted">
          Résultat et chance en BB du niveau joué, jetons entre parenthèses. Chance = jetons ramassés moins l'<Term k="équité" /> × pot sur les tapis dont les cartes adverses sont connues (méthode hero_called).
        </p>
      </Section>
    </div>
  )
}
