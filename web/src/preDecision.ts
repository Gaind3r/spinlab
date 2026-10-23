/**
 * Mode pré-décision : correspondance touches → options, et compteur de séance (décisions, EV perdue).
 * Le compteur vit dans `sessionStorage` (il survit au passage d'une main à l'autre, pas à la fermeture de l'onglet) ;
 * aucune écriture serveur pour l'instant : la route POST arrivera avec l'entraîneur.
 */
import type { EvRow, Spot } from './api'

export type AnswerKey = 'F' | 'C' | 'R' | 'A'

export const KEY_LABEL: Record<AnswerKey, string> = { F: 'jeter', C: 'checker / payer', R: 'relancer / miser', A: 'tapis' }

const R_OPTIONS = ['bet_small', 'bet_medium', 'bet_big', 'raise', 'iso', 'minraise', '3bet', 'checkraise', 'donk', 'bet']

/** Option de la table EV (hypothèse population) que désigne une touche ; null si elle n'existe pas dans ce spot. */
export function optionForKey(spot: Spot, key: AnswerKey): EvRow | null {
  const rows = spot.ev_table
  const find = (o: string) => rows.find((r) => r.option === o) ?? null
  switch (key) {
    case 'F':
      return find('fold')
    case 'A':
      return find('shove')
    case 'C': {
      const pref = spot.to_call_bb > 0 ? 'call' : 'check'
      return find(pref) ?? find(pref === 'call' ? 'check' : 'call')
    }
    case 'R': {
      const cands = rows.filter((r) => R_OPTIONS.includes(r.option))
      if (cands.length === 0) return null
      return cands.reduce((a, b) => (b.ev_bb > a.ev_bb ? b : a))
    }
  }
}

export interface AnswerResult {
  key: AnswerKey
  option: string
  ev_bb: number
  best_option: string
  ev_best_bb: number
  lost_bb: number
}

export function evaluateAnswer(spot: Spot, key: AnswerKey): AnswerResult | null {
  const row = optionForKey(spot, key)
  if (!row || spot.ev_table.length === 0) return null
  const best = spot.ev_table.reduce((a, b) => (b.ev_bb > a.ev_bb ? b : a))
  return { key, option: row.option, ev_bb: row.ev_bb, best_option: best.option, ev_best_bb: best.ev_bb, lost_bb: Math.max(0, best.ev_bb - row.ev_bb) }
}

export interface SessionStats {
  decisions: number
  lost_bb: number
  best: number
}

const STATS_KEY = 'spinlab.predecision.stats'
const MODE_KEY = 'spinlab.predecision.mode'

function read<T>(key: string, fallback: T): T {
  try {
    const raw = sessionStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}
function write(key: string, value: unknown) {
  try {
    sessionStorage.setItem(key, JSON.stringify(value))
  } catch {
    /* stockage indisponible : le compteur ne survit pas à la navigation, rien d'autre ne change */
  }
}

export const loadStats = (): SessionStats => read<SessionStats>(STATS_KEY, { decisions: 0, lost_bb: 0, best: 0 })
export const saveStats = (s: SessionStats) => write(STATS_KEY, s)
export const resetStats = (): SessionStats => {
  const s = { decisions: 0, lost_bb: 0, best: 0 }
  write(STATS_KEY, s)
  return s
}
export const loadPreMode = (): boolean => read<boolean>(MODE_KEY, false)
export const savePreMode = (v: boolean) => write(MODE_KEY, v)
