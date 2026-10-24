import { useSearchParams } from 'react-router-dom'
import { api, type HudStat, type Regs } from '../api'
import { useApi } from '../useApi'
import { fmtDate, fmtNum, fmtPct, fmtStake, NBSP } from '../format'
import { Badge, ErrorBox, Fold, Hint, Loading, Section } from '../components/ui'
import { FilterBar } from './Filters'

const DAYS = [30, 60, 90]

export function RegsPage() {
  const [sp, setSp] = useSearchParams()
  const days = Number(sp.get('days')) || 60
  const stake = sp.get('stake') ?? ''
  const status = useApi(() => api.status(), [])
  const regs = useApi(() => api.regs({ days, stake: stake || undefined }), [days, stake])
  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v)
      else next.delete(k)
    }
    setSp(next, { replace: true })
  }
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Vu par les regs</h1>
          <p className="lead">Les stats du HUD intégré Winamax, calculées sur toi comme les regs les voient (60 jours glissants). Survole un nom pour sa définition.</p>
        </div>
      </div>
      <FilterBar>
        <label className="field">
          Fenêtre
          <select value={days} onChange={(e) => set({ days: e.target.value === '60' ? '' : e.target.value })}>
            {DAYS.map((d) => (
              <option key={d} value={d}>
                {d} jours{d === 60 ? ' (HUD Winamax)' : ''}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Cave
          <select value={stake} onChange={(e) => set({ stake: e.target.value })}>
            <option value="">toutes</option>
            {(status.data?.stakes ?? []).map((s) => (
              <option key={s} value={String(s)}>
                {fmtStake(s)}
              </option>
            ))}
          </select>
        </label>
      </FilterBar>
      {regs.loading && !regs.data && <Loading text="Calcul des stats du HUD…" />}
      {regs.error && <ErrorBox error={regs.error} retry={regs.reload} />}
      {regs.data && (
        <div style={{ opacity: regs.loading ? 0.7 : 1, transition: 'opacity 0.2s' }}>
          <RegsView r={regs.data} />
        </div>
      )}
    </div>
  )
}

function RegsView({ r }: { r: Regs }) {
  const three: [string, HudStat | number][] = [
    ['BVTP', r.three_handed.BVTP],
    ['PFR', r.three_handed.PFR],
    ['LSB', r.three_handed.LSB],
    ['MAINS', r.three_handed.MAINS],
  ]
  const hu: [string, HudStat | number][] = [
    ['BTPR', r.heads_up.BTPR],
    ['C-BET', r.heads_up['C-BET']],
    ['BBFR', r.heads_up.BBFR],
    ['MAINS', r.heads_up.MAINS],
  ]
  return (
    <>
      <p className="small muted">
        Depuis le {fmtDate(r.since)} ({fmtNum(r.window_days)} jours){r.stake !== null ? ` · cave ${fmtStake(r.stake)}` : ' · toutes caves'} · {r.source}
      </p>
      <div className="grid-2">
        <HudBox title="À 3 joueurs" rows={three} defs={r.definitions} />
        <HudBox title="Tête-à-tête" rows={hu} defs={r.definitions} />
      </div>
      <Section title="Ce qu'un reg en déduit" aside="commentaires fixes, déclenchés par les seuils de knowledge/">
        {r.comments.length === 0 ? (
          <p className="muted">Rien à signaler : tes stats sont dans les zones habituelles.</p>
        ) : (
          <ul className="plain-list">
            {r.comments.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        )}
      </Section>
      <Fold summary="Définitions des stats">
        <dl className="kv">
          {Object.entries(r.definitions).map(([k, v]) => (
            <div key={k} style={{ display: 'contents' }}>
              <dt className="mono">{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </Fold>
    </>
  )
}

function HudBox({ title, rows, defs }: { title: string; rows: [string, HudStat | number][]; defs: Record<string, string> }) {
  return (
    <div className="hud">
      <div className="hud-title">{title}</div>
      <div className="hud-grid">
        {rows.map(([name, v]) => (
          <div key={name} className="hud-stat">
            <div className="hud-name">{defs[name] ? <Hint text={defs[name]!}>{name}</Hint> : name}</div>
            {typeof v === 'number' ? (
              <>
                <div className="hud-big">{fmtNum(v)}</div>
                <div className="hud-n">
                  mains · <Badge n={v} label="mains" />
                </div>
              </>
            ) : (
              <>
                <div className="hud-big">{fmtPct(v.p)}</div>
                <div className="hud-n">
                  n{NBSP}= {fmtNum(v.n)} · [{fmtNum(v.ci95[0] * 100)}{NBSP}; {fmtNum(v.ci95[1] * 100)}] · <Badge n={v.n} label="occasions" />
                </div>
              </>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
