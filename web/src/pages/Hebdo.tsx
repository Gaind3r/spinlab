import { useMemo, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, ApiError, bilanPlein, type InchwormSession, type JournalEntry, type Weekly } from '../api'
import { useApi } from '../useApi'
import { fmtCI, fmtDate, fmtDateTime, fmtEur, fmtNum, fmtPct, fmtSigned, fmtStake, NBSP } from '../format'
import { Badge, ErrorBox, Loading, Notice, Section, Term, Tile, Tiles } from '../components/ui'
import { AuditTable } from './Fuites'
import { GradeBadge } from './Seance'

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
      <h1>Coach hebdomadaire</h1>
      <p className="lead">
        Le rapport de la semaine : ce qui a changé, le bilan, les fuites classées, le transfert du thème précédent, l'audit de range, les dérives de population, le palier, les séances. Puis le journal « hypothèse → drill → relance du filtre » et l'export d'un pack de
        mains pour un coach humain.
      </p>
      <form className="filters" onSubmit={(e) => e.preventDefault()}>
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
          Ou saisir (AAAA-Www)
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
            style={{ maxWidth: 120 }}
          />
        </label>
        <button type="button" className="btn" onClick={() => void save()} disabled={saving || !w.data}>
          {saving ? 'Enregistrement…' : 'Enregistrer ce rapport'}
        </button>
        {saveMsg && <span className="small muted">{saveMsg}</span>}
      </form>
      {w.loading && <Loading text="Calcul du rapport de la semaine…" />}
      {w.error && <ErrorBox error={w.error} retry={w.reload} />}
      {w.data && <WeeklyView w={w.data} />}
    </div>
  )
}

function WeeklyView({ w }: { w: Weekly }) {
  const b = w.bilan
  const ch = w.changes
  const themeFamily = w.theme?.family ?? null
  return (
    <>
      <p className="small muted">
        Semaine <strong>{w.week}</strong> : du {fmtDate(w.since)} au {fmtDate(w.until)} · {fmtNum(w.scope.games_week)} parties sur {fmtNum(w.scope.games_total)} au total{w.stake !== null ? ` · cave ${fmtStake(w.stake)}` : w.main_stake ? ` · toutes caves (la plus jouée : ${fmtStake(w.main_stake)})` : ''} ·
        calculé le {fmtDateTime(w.created_at)}
      </p>

      <Section title="Ce qui a changé" aside={ch?.previous_week ? `par rapport au rapport ${ch.previous_week} (${fmtDateTime(ch.previous_created_at)})` : 'premier rapport : rien à comparer'}>
        {!ch || (ch.texts.length === 0 && !ch.note) ? (
          <p className="muted">Rien de nouveau par rapport au rapport précédent.</p>
        ) : (
          <>
            {ch.texts.length > 0 && (
              <ul className="plain-list">
                {ch.texts.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            )}
            {ch.note && <p className="small muted">{ch.note}</p>}
            {ch.leaks.moved.length > 0 && (
              <details className="small">
                <summary>Fuites qui ont bougé ({fmtNum(ch.leaks.moved.length)})</summary>
                <div className="table-wrap">
                  <table className="table table-compact">
                    <thead>
                      <tr>
                        <th>Famille</th>
                        <th className="num">Avant</th>
                        <th className="num">Après</th>
                        <th className="num">Écart</th>
                        <th className="num">n</th>
                      </tr>
                    </thead>
                    <tbody>
                      {ch.leaks.moved.map((m) => (
                        <tr key={m.family}>
                          <td style={{ whiteSpace: 'normal' }}>{m.label}</td>
                          <td className="num">{fmtSigned(m.before ?? 0)}</td>
                          <td className="num">{fmtSigned(m.after ?? 0)}</td>
                          <td className={`num ${(m.delta ?? 0) >= 0 ? 'gain' : 'loss'}`}>{fmtSigned(m.delta ?? 0)}</td>
                          <td className="num">
                            {fmtNum(m.n_before ?? 0)} → {fmtNum(m.n_after ?? 0)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            )}
            {Object.keys(ch.cev).length > 0 && (
              <p className="small muted">
                {Object.entries(ch.cev)
                  .map(([k, v]) => `${k === 'cev_cumul' ? 'CEV cumulé' : 'CEV 60 jours'} : ${fmtSigned(v.before)} → ${fmtSigned(v.after)} (${fmtNum(v.games_before)} → ${fmtNum(v.games_after)} parties, écart ${fmtSigned(v.delta, 1)})`)
                  .join(' · ')}
              </p>
            )}
          </>
        )}
      </Section>

      <Section title="Bilan de la semaine" aside="chance retirée d'abord ; fourchettes à 95 %">
        {bilanPlein(b) ? (
          <Tiles>
            <Tile
              label={
                <>
                  <Term k="CEV" /> (méthode {b.method})
                </>
              }
              value={`${fmtSigned(b.cev)} jetons/partie`}
              sub={`${fmtCI(b.cev_ci95)} · n = ${fmtNum(b.games)}`}
              tone={b.cev >= b.breakeven[b.w_mode] ? 'gain' : 'loss'}
            />
            <Tile
              label={
                <>
                  CEV <Term k="corrigé" />
                </>
              }
              value={`${fmtSigned(b.cev_corrected)} jetons/partie`}
              sub={fmtCI(b.cev_corrected_ci95)}
              tone={b.cev_corrected >= b.breakeven[b.w_mode] ? 'gain' : 'loss'}
            />
            <Tile label="Résultat réel" value={fmtEur(b.real_eur, { signed: true })} sub={`mérité ${fmtEur(b.merit_corrected_eur, { signed: true })} · tapis ${fmtEur(b.allin_luck_eur, { signed: true })} · multiplicateurs ${fmtEur(b.multiplier_luck_eur, { signed: true })} · cartes ${fmtEur(b.cards_luck_eur, { signed: true })}`} tone={b.real_eur >= 0 ? 'gain' : 'loss'} />
            <Tile label="Victoires" value={`${fmtNum(b.wins)} / ${fmtNum(b.expected_wins, 1)} attendues`} sub={`tapis gagnés ${fmtNum(b.allins_won, 1)} / ${fmtNum(b.allins_expected, 1)} attendus sur ${fmtNum(b.allins)}`} tone="muted" />
          </Tiles>
        ) : (
          <Notice>Aucune partie cette semaine.</Notice>
        )}
        <p className="small">
          <Link to={`/bilan?since=${encodeURIComponent(fmtDate(w.since))}&until=${encodeURIComponent(fmtDate(w.until))}`}>Bilan complet de la semaine →</Link> · cumul : CEV corrigé {fmtSigned(w.cev_cumul.cev_corrected)} {fmtCI(w.cev_cumul.cev_corrected_ci95)} sur {fmtNum(w.cev_cumul.games)} parties
          · 60 jours : {fmtSigned(w.cev_window.cev_corrected)} {fmtCI(w.cev_window.cev_corrected_ci95)} sur {fmtNum(w.cev_window.games)}
        </p>
      </Section>

      <Section title="Fuites classées" aside="jetons par 100 parties, contre la population ; semaine seule">
        {w.leaks.leaks.length === 0 ? (
          <p className="muted">Aucune fuite mesurée cette semaine.</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Famille</th>
                  <th className="num">Jetons / 100</th>
                  <th className="num">Occasions</th>
                  <th className="num">Fréquence / 100</th>
                  <th className="num">Sur 60 jours</th>
                </tr>
              </thead>
              <tbody>
                {w.leaks.leaks.slice(0, 8).map((l) => {
                  const l60 = w.leaks_60d.leaks.find((x) => x.family === l.family)
                  return (
                    <tr key={l.family}>
                      <td style={{ whiteSpace: 'normal' }}>{l.label}</td>
                      <td className={`num ${l.chips_per_100 < 0 ? 'loss' : 'gain'}`}>{fmtSigned(l.chips_per_100)}</td>
                      <td className="num">
                        {fmtNum(l.n)} <Badge n={l.n} label="occasions" />
                      </td>
                      <td className="num">{fmtNum(l.freq_per_100, 1)}</td>
                      <td className="num muted">{l60 ? `${fmtSigned(l60.chips_per_100)} (n = ${fmtNum(l60.n)})` : '—'}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="small">
          <Link to="/fuites">Toutes les fuites, forces et manques →</Link>
        </p>
      </Section>

      <Section title="Thème et transfert" aside="un seul thème à la fois">
        {w.theme?.label ? <p>{w.theme.text ?? w.theme.label}</p> : <p className="muted">Pas de thème choisi.</p>}
        {w.transfer ? (
          <p className="small">
            <span className={`badge ${w.transfer.measurable ? 'badge-accent' : 'badge-weak'}`}>{w.transfer.measurable ? 'mesurable' : 'pas encore mesurable'}</span> {w.transfer.text}
          </p>
        ) : (
          <p className="small muted">Pas de thème précédent : rien à transférer.</p>
        )}
      </Section>

      <Section title="Audit de range" aside="écarts signalés seulement ; détail sur la page Fuites">
        <AuditTable rows={w.audit} flagsOnly />
      </Section>

      <Section title="Dérives de population">
        {w.drift.length === 0 ? (
          <p className="muted">Aucune dérive : les fréquences récentes de la population restent dans leurs intervalles.</p>
        ) : (
          <ul className="plain-list">
            {w.drift.map((d, i) => (
              <li key={i}>{d.text}</li>
            ))}
          </ul>
        )}
        {Object.keys(w.population_labels).length > 0 && (
          <p className="small muted">
            Adversaires typés :{' '}
            {Object.entries(w.population_labels)
              .map(([s, v]) => `${fmtStake(Number(s))} : ${fmtPct(v.rec_share)} récréatifs, ${fmtPct(v.reg_share)} regs, ${fmtPct(v.unknown_share)} inconnus (n = ${fmtNum(v.n)})`)
              .join(' · ')}
          </p>
        )}
      </Section>

      <Section title="Palier" aside={<Link to="/progression">échelle, simulateur, Overdrive →</Link>}>
        <ul className="plain-list small">
          {w.ladder.texts.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
        {(w.ladder.warnings ?? []).map((x) => (
          <Notice key={x.tables} tone="warn">
            {x.text}
          </Notice>
        ))}
      </Section>

      <Section title="Tilt (détecteurs)" aside={<Link to="/seance">détail sur la page Séance →</Link>}>
        <ul className="plain-list small">
          {w.tilt.summary.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      </Section>

      <Section title="Séances et règles personnelles (R8)" aside="règles personnelles, pas de la science">
        <p className="small">
          {(['A', 'B', 'C'] as const).map((g) => (
            <span key={g} style={{ marginRight: '0.6rem' }}>
              <GradeBadge g={g} /> {fmtNum(w.r8.grades[g] ?? 0)}
            </span>
          ))}
        </p>
        <ul className="plain-list small">
          {w.r8.texts.slice(1).map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      </Section>

      <Section title="Vue inchworm" aside={`${fmtNum(w.inchworm.days)} derniers jours, ${fmtNum(w.inchworm.sessions)} séances : remonter les pires, les meilleures suivront`}>
        <div className="two-col">
          <InchList title="Trois pires séances" rows={w.inchworm.worst} tone="loss" />
          <InchList title="Trois meilleures séances" rows={w.inchworm.best} tone="gain" />
        </div>
        {w.inchworm.texts.length > 0 && (
          <ul className="plain-list small muted">
            {w.inchworm.texts.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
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

      <Section title="Rapport en texte brut" aside="le même rapport, lisible et copiable">
        <RawText text={w.text} filename={`spinlab-hebdo-${w.week}.txt`} />
      </Section>

      <Journal themeFamily={themeFamily} themeLabel={w.theme?.label ?? null} />
      <ExportPack families={[...(themeFamily ? [{ family: themeFamily, label: w.theme?.label ?? themeFamily }] : []), ...w.leaks_60d.leaks.map((l) => ({ family: l.family, label: l.label }))]} />
    </>
  )
}

function InchList({ title, rows, tone }: { title: string; rows: InchwormSession[]; tone: 'gain' | 'loss' }) {
  return (
    <div className="panel">
      <h3>{title}</h3>
      {rows.length === 0 ? (
        <p className="muted small">Pas assez de séances.</p>
      ) : (
        <ul className="plain-list small">
          {rows.map((s) => (
            <li key={`${s.date}-${s.start_paris}`}>
              <strong>{s.start_paris}</strong> : CEV <span className={tone}>{fmtSigned(s.cev_per_game)}</span>/partie sur {fmtNum(s.games)} partie(s) <Badge n={s.games} label="parties" /> · {fmtEur(s.result_eur, { signed: true })} · <GradeBadge g={s.grade} />
              {s.infractions.length ? <div className="muted">{s.infractions.join(' ; ')}</div> : null}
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
      <div className="btn-row">
        <button type="button" className="btn btn-small" onClick={() => void copyText(text).then((ok) => setMsg(ok ? 'Copié dans le presse-papiers.' : 'Copie impossible : sélectionne le texte à la main.'))}>
          Copier
        </button>
        <button type="button" className="btn btn-small" onClick={() => download(text, filename)}>
          Télécharger .txt
        </button>
        {msg && <span className="small muted">{msg}</span>}
      </div>
      <details className="explain">
        <summary>Afficher le texte ({fmtNum(text.split('\n').length)} lignes)</summary>
        <pre className="rawtext">{text}</pre>
      </details>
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
    <Section title="Journal : hypothèse → drill → relance du filtre" aside="ce que tu crois, ce que tu entraînes, ce que tu vérifies à l'import suivant">
      <div className="two-col">
        <form className="panel" onSubmit={submit}>
          <h3>Nouvelle entrée</h3>
          <div className="filters" style={{ margin: '0 0 0.5rem', padding: 0, border: 0, background: 'transparent', boxShadow: 'none' }}>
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
              <input type="text" value={theme} onChange={(e) => setTheme(e.target.value)} placeholder={themeFamily ?? 'famille de fuite'} spellCheck={false} />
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
        <div className="panel">
          <h3>Fil du thème {themeLabel ? `« ${themeLabel} »` : ''}</h3>
          {!themeFamily && <p className="muted small">Pas de thème courant.</p>}
          {timeline.loading && themeFamily && <Loading />}
          {timeline.error && <ErrorBox error={timeline.error} />}
          {tl && (
            <>
              <p className="small">
                {Object.entries(tl.counts)
                  .map(([k, v]) => `${fmtNum(v)} ${KINDS.find((x) => x.k === k)?.label ?? k}${v > 1 && k !== 'relance' && k !== 'mental' ? 's' : ''}`)
                  .join(' · ')}
                {tl.missing_steps.length ? <span className="muted"> · manque : {tl.missing_steps.join(', ')}</span> : null}
              </p>
              {tl.transfer && (
                <p className="small">
                  <span className={`badge ${tl.transfer.measurable ? 'badge-accent' : 'badge-weak'}`}>{tl.transfer.measurable ? 'transfert mesurable' : 'transfert pas encore mesurable'}</span> {tl.transfer.text}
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
            </>
          )}
        </div>
      </div>
      <div className="panel" style={{ marginTop: '0.7rem' }}>
        <h3>Toutes les entrées</h3>
        {entries.loading && <Loading />}
        {entries.error && <ErrorBox error={entries.error} retry={entries.reload} />}
        {entries.data && entries.data.entries.length === 0 && <p className="muted small">Journal vide.</p>}
        {entries.data && entries.data.entries.length > 0 && (
          <ul className="journal-list">
            {entries.data.entries.map((e: JournalEntry) => (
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
      <form className="filters" onSubmit={run}>
        <label className="field" style={{ minWidth: 260 }}>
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
        <label className="field" style={{ minWidth: 220 }}>
          Ou identifiants de mains (séparés par des virgules)
          <input type="text" value={handIds} onChange={(e) => setHandIds(e.target.value)} placeholder="facultatif" spellCheck={false} />
        </label>
        <label className="field">
          Nombre de mains
          <select value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
            {[5, 10, 20, 50].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <label className="field" style={{ flexDirection: 'row', alignItems: 'center', gap: '0.4rem', paddingBottom: '0.4rem' }}>
          <input type="checkbox" checked={anonymize} onChange={(e) => setAnonymize(e.target.checked)} /> pseudos adverses remplacés
        </label>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Préparation…' : 'Préparer le pack'}
        </button>
      </form>
      {error && <ErrorBox error={error} />}
      {text !== null && <RawText text={text} filename={`spinlab-pack-${family ? family.replace(/[^a-z0-9]+/gi, '-') : 'mains'}.txt`} />}
      {text !== null && <p className="small muted">{fmtNum(text.length)} caractères.{NBSP}Montants en BB (jetons entre parenthèses) ; EV contre la population typée, alternative sous l'équilibre quand elle existe.</p>}
    </Section>
  )
}
