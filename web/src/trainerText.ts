/**
 * Entraîneur : libellés fixes, touches clavier → options, tirage RNG, résumé de séance (EV perdue d'abord).
 * Rien n'est généré à l'exécution : les textes viennent de l'API ou de ces tables.
 */
import type { TrainerAnswer, TrainerItem, TrainerMode, TrainerOption, TrainerQuestion, TrainerSource } from './api'
import { optionFr } from './decisionText'

export const SOURCE_FR: Record<TrainerSource, string> = {
  preflop: 'drill préflop',
  mistake: 'mes erreurs',
  population: 'drill population',
  manual: 'ajouté depuis le replayer',
}

export const MODE_FR: Record<TrainerMode, string> = {
  normal: 'normal',
  rng: 'nœud mixte (RNG)',
  population: 'population',
  predecision: 'pré-décision',
}

/** Noms des 5 niveaux du cursus (repris de `knowledge/curriculum.yaml`, servis aussi par `/api/trainer/curriculum`). */
export const CATEGORY_FR: Record<string, string> = {
  preflop_auto: 'Préflop automatique',
  hu_preflop: 'Tête-à-tête préflop',
  hu_postflop: 'Tête-à-tête postflop',
  bvb_3way: 'Blinde contre blinde à 3 et pots à 3',
  exploit: 'Exploitation',
}

export const KIND_FR: Record<string, string> = {
  hu_push: 'tapis ou jeter en petite blinde (tête-à-tête)',
  hu_call: 'payer ou jeter un tapis en grosse blinde (tête-à-tête)',
  btn_push: 'tapis ou jeter au bouton (3 joueurs)',
  btn_open: 'ouverture au bouton (3 joueurs)',
  call_vs_shove_nash: 'payer un tapis (grille Nash)',
  call_vs_shove_r3: 'payer un tapis (garde-fou R3)',
  call_vs_shove_sb3: 'payer un tapis en petite blinde (3 joueurs)',
  call_vs_shove_bb3: 'payer un tapis en grosse blinde (3 joueurs)',
  call_vs_shove_hu_r3: 'payer un tapis tête-à-tête (garde-fou R3)',
  iso_vs_limp: 'face à un limp',
  transition: 'transition de niveau',
  unequal_stacks: 'tapis inégaux',
  mistake: 'une de tes mains',
  population: 'fréquence de la population',
  manual: 'ajouté à la main',
  borderline: 'cas limite',
}

export const POSITION_FR: Record<string, string> = { BTN: 'bouton', SB: 'petite blinde', BB: 'grosse blinde' }
export const VILLAIN_FR: Record<string, string> = {
  rec: 'récréatif',
  reg: 'régulier (reg)',
  unknown: 'inconnu (traité en récréatif sous 10 €)',
  equilibrium: 'à l’équilibre (Nash / solveur)',
  all: 'tous types',
}

// ----------------------------------------------------------------------------- options et touches

export interface OptionView {
  id: string
  label: string
  /** Touche affichée : F / C / R / A / L quand elle est unique, sinon le chiffre de l'option. */
  key: string
  /** Chiffre toujours accepté (1 = première option). */
  digit: string
}

const KEY_FOR: Record<string, string> = {
  fold: 'F',
  check: 'C',
  call: 'C',
  complete: 'C',
  shove: 'A',
  limp: 'L',
  minraise: 'R',
  raise: 'R',
  iso: 'R',
  iso3: 'R',
  bet: 'R',
  bet_small: 'R',
  bet_medium: 'R',
  bet_big: 'R',
  '3bet': 'R',
  checkraise: 'R',
  donk: 'R',
}

export function optionId(o: TrainerOption): string {
  return typeof o === 'string' ? o : o.id
}

export function optionLabel(q: TrainerQuestion, o: TrainerOption): string {
  if (typeof o !== 'string') return o.label
  const fr = q.options_fr?.[o]
  if (fr) return fr
  if (q.mode === 'population' && /^\d+$/.test(o)) return `${o} %`
  return optionFr(o)
}

export function optionViews(item: TrainerItem): OptionView[] {
  const used = new Set<string>()
  return item.question.options.map((o, i) => {
    const id = optionId(o)
    const digit = String(i + 1)
    let key = KEY_FOR[id]
    if (!key || used.has(key)) key = digit
    used.add(key)
    return { id, label: optionLabel(item.question, o), key, digit }
  })
}

/** Option désignée par une touche (lettre ou chiffre) ; null si aucune. */
export function optionForKey(views: OptionView[], key: string): OptionView | null {
  const k = key.length === 1 ? key.toUpperCase() : key
  return views.find((v) => v.key === k) ?? views.find((v) => v.digit === k) ?? null
}

// ----------------------------------------------------------------------------- tirage RNG

export interface RngInfo {
  draw: number
  threshold: number
  action: string
  alt: string | null
  targetFreq: number | null
}

/** Nœud mixte : `answer` = `action@fréquence`, `question.rng` = tirage 0–99, `threshold_pct` = seuil ; tirage < seuil → action. */
export function rngInfo(item: TrainerItem): RngInfo | null {
  if (item.question.mode !== 'rng') return null
  const [action, freq] = item.answer.split('@')
  if (!action) return null
  const targetFreq = freq !== undefined ? Number(freq) : null
  const threshold = item.question.threshold_pct ?? (targetFreq !== null ? Math.round(targetFreq * 100) : 50)
  const draw = item.question.rng ?? 0
  const alt = item.question.options.map(optionId).find((o) => o !== action) ?? null
  return { draw, threshold, action, alt, targetFreq }
}

/** Cartes du héros au format accepté par `<HandCards>` (`7h 7s` ou `7♥ 7♠`). */
export function heroCards(q: TrainerQuestion): string | null {
  return q.hero_cards_ascii ?? q.hero_cards ?? null
}

// ----------------------------------------------------------------------------- score de séance

export interface Attempt {
  item: TrainerItem
  answer: string
  result: TrainerAnswer | null
  response_ms: number
  timeout?: boolean
}

export interface SessionSummary {
  n: number
  ev_lost_total: number
  ev_lost_mean: number | null
  correct: number
  accuracy: number | null
  best_streak: number
  current_streak: number
  mean_ms: number | null
  grade: 'A' | 'B' | 'C' | 'D' | null
}

/** Mêmes bornes que `core/trainer/score.py` (A < 0,10 BB, B < 0,20, C < 0,40, D au-delà) : arithmétique, pas une génération. */
export function gradeOf(mean: number | null): SessionSummary['grade'] {
  if (mean === null) return null
  if (mean < 0.1) return 'A'
  if (mean < 0.2) return 'B'
  if (mean < 0.4) return 'C'
  return 'D'
}

export function summarize(attempts: Attempt[]): SessionSummary {
  const n = attempts.length
  let total = 0
  let correct = 0
  let best = 0
  let cur = 0
  let ms = 0
  let msN = 0
  for (const a of attempts) {
    const lost = a.result?.ev_lost_bb ?? 0
    total += lost
    if (a.result?.correct) {
      correct++
      cur++
      best = Math.max(best, cur)
    } else cur = 0
    if (a.response_ms > 0) {
      ms += a.response_ms
      msN++
    }
  }
  const mean = n ? total / n : null
  return {
    n,
    ev_lost_total: total,
    ev_lost_mean: mean,
    correct,
    accuracy: n ? correct / n : null,
    best_streak: best,
    current_streak: cur,
    mean_ms: msN ? ms / msN : null,
    grade: gradeOf(mean),
  }
}

/** Série courante de bonnes réponses (mode pression : perdue à la première erreur). */
export function currentStreak(attempts: Attempt[]): number {
  let s = 0
  for (let i = attempts.length - 1; i >= 0; i--) {
    if (attempts[i]!.result?.correct) s++
    else break
  }
  return s
}
