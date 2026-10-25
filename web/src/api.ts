/**
 * Client typé de l'API locale (FastAPI, 127.0.0.1:8765, relayée par Vite sous `/api`).
 * Un seul point d'entrée `call()` ; les erreurs HTTP remontent en `ApiError` avec le `detail` du serveur.
 */

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type QueryValue = string | number | boolean | null | undefined

function qs(q?: object): string {
  if (!q) return ''
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(q) as [string, QueryValue][]) {
    if (v === undefined || v === null || v === '') continue
    p.set(k, String(v))
  }
  const s = p.toString()
  return s ? `?${s}` : ''
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, { headers: { Accept: 'application/json', ...(init?.headers ?? {}) }, ...init })
  } catch {
    throw new ApiError(0, 'API injoignable : lance `make dev` (ou `make api`) puis recharge la page.')
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = (await res.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
      else if (body.detail) detail = JSON.stringify(body.detail)
    } catch {
      /* corps non JSON : on garde le statut */
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

/** Même chose pour une route qui répond en texte brut (export pack). */
async function callText(path: string): Promise<string> {
  let res: Response
  try {
    res = await fetch(path, { headers: { Accept: 'text/plain' } })
  } catch {
    throw new ApiError(0, 'API injoignable : lance `make dev` (ou `make api`) puis recharge la page.')
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = (await res.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
      else if (body.detail) detail = JSON.stringify(body.detail)
    } catch {
      /* corps non JSON */
    }
    throw new ApiError(res.status, detail)
  }
  return await res.text()
}

// ----------------------------------------------------------------------------- types

export interface LastImport {
  run_at: string
  source: string
  tournaments_new: number
  hands_new: number
}

export interface Status {
  db: string
  tournaments: number
  counted: number
  hands: number
  last_import: LastImport | null
  first: string | null
  last: string | null
  stakes: number[]
  warnings: string[]
}

export type CevMethod = 'hero_called' | 'last_action'
export type WMode = 'places' | 'winner' | 'pool'

export interface BilanParams {
  since?: string
  until?: string
  stake?: number | string
  method?: CevMethod
  w_mode?: WMode
  boot?: number
}

/** Bilan vide (`games: 0`) : seuls ces champs sont garantis. */
export interface BilanVide {
  games: 0
  since: string | null
  until: string | null
  stake: number | null
  card_luck_base_hands: number
}

export interface BilanPlein {
  games: number
  method: CevMethod
  w_mode: WMode
  cev: number
  cev_ci95: [number, number]
  cev_corrected: number
  cev_corrected_ci95: [number, number]
  cev_sd: number
  p_above_38: number
  p_above_55: number
  card_luck_per_game: number
  real_eur: number
  merit_eur: number
  merit_corrected_eur: number
  multiplier_luck_eur: number
  multiplier_luck_x2_eur: number
  multiplier_luck_x4plus_eur: number
  cards_luck_eur: number
  allin_luck_eur: number
  wins: number
  expected_wins: number
  expected_wins_corrected: number
  allins: number
  allins_won: number
  allins_expected: number
  zones: Record<string, number>
  positions: Record<string, number>
  breakeven: { pool: number; places: number; winner: number }
  landmarks: [number, string][]
  since: string | null
  until: string | null
  stake: number | null
  card_luck_base_hands: number
}

export type Bilan = BilanVide | BilanPlein

export function bilanPlein(b: Bilan): b is BilanPlein {
  return b.games > 0
}

export interface TournamentRow {
  id: number
  name: string
  stake: number
  buyin: number
  fee: number
  started_at: string
  ended_at: string | null
  multiplier: number | null
  prize_pool: number | null
  hero_place: number | null
  hero_won_eur: number | null
  hero_result_eur: number | null
  hero_result_chips: number | null
  hand_count: number
  truncated: 0 | 1
  excluded: 0 | 1
  ignored: 0 | 1
  exclusion_reason: string
  has_summary: 0 | 1
  cev_hero_called?: number
  cev_last_action?: number
}

export interface TournamentList {
  total: number
  items: TournamentRow[]
}

export interface TournamentParams {
  since?: string
  until?: string
  stake?: number | string
  limit?: number
  offset?: number
}

export type Zone = '3J préflop' | '3J postflop' | 'limpé' | 'HU préflop' | 'HU postflop'
export type PositionZone = 'SB 3J' | 'BTN' | 'BB 3J' | 'BB HU' | 'SB HU'
export type Position = 'BTN' | 'SB' | 'BB'
export type Street = 'preflop' | 'flop' | 'turn' | 'river'

export interface HandRow {
  id: string
  idx: number
  played_at: string
  level: number
  level_sb: number
  level_bb: number
  players_count: number
  board: string | null
  hero_cards: string | null
  hero_position: Position | null
  hero_stack_start: number | null
  hero_result_chips: number | null
  pot_final: number | null
  went_to_showdown: 0 | 1
  allin: 0 | 1
  zone: Zone | null
  position_zone: PositionZone | null
  luck_hero_called: number | null
  luck_last_action: number | null
  allin_street: Street | null
  allin_equity: number | null
  allin_won: number | null
}

export interface TournamentDetail {
  tournament: TournamentRow
  hands: HandRow[]
}

export interface Player {
  name: string
  seat: number
  stack_start: number
  stack_start_bb: number
  position: Position
  cards: string | null
  result: number
  is_hero: boolean
  folded_street: Street | null
  is_allin: boolean
}

export type ActionType = 'post_sb' | 'post_bb' | 'post_ante' | 'fold' | 'check' | 'call' | 'bet' | 'raise'

export interface Action {
  street: Street
  ord: number
  player: string
  type: ActionType
  amount: number
  amount_bb: number
  to_amount: number
  pot_before: number
  to_call: number
  is_allin: boolean
  stack_before: number
}

export interface LuckLayer {
  amount: number
  eligible: string[]
  equity: number
  collected: number
}

export interface LuckMethod {
  allin: boolean
  street: Street | null
  equity: number | null
  won: number | null
  layers: LuckLayer[]
  expected: number
  actual: number
  note: string
}

export interface Luck {
  hero_called: LuckMethod
  last_action: LuckMethod
}

// ----------------------------------------------------------------------------- décisions (M3/M4)

export type VerdictKind = 'mistake' | 'missed_value' | 'good' | 'strong' | 'neutral' | 'borderline' | 'error'
export type Confidence = 'faible' | 'moyenne' | 'forte'
export type VillainType = 'rec' | 'reg' | 'unknown'
export type OptionKey =
  | 'fold' | 'check' | 'call' | 'bet_small' | 'bet_medium' | 'bet_big' | 'minraise' | 'raise' | 'iso' | 'shove'
  | 'limp' | 'complete' | 'donk' | '3bet' | 'checkraise' | (string & {})

export interface EvRow {
  spot_id: number
  option: OptionKey
  ev_bb: number
  ev_chips: number | null
  equity: number | null
  required_equity: number | null
  fold_equity_needed: number | null
  fold_equity_observed: number | null
  n_pop: number | null
  prior_weight: number | null
  villain_type_used: string | null
  hypothesis: 'population' | 'equilibrium'
  detail: { source?: string; size_bb?: number | null; size_pct_pot?: number | null; [k: string]: unknown }
}

export interface VerdictSlots {
  taken?: string
  ev_taken_bb?: number
  ev_best_bb?: number
  guardrail?: string | null
  guardrail_text?: string | null
  notes?: string[]
  situation?: string
  reliability?: string
  n_pop?: number
  evidence_fr?: string
  villain_type?: string
  [k: string]: unknown
}

export interface Verdict {
  spot_id: number
  verdict: VerdictKind
  best_option: OptionKey
  delta_ev_bb: number
  delta_ev_chips: number | null
  /** En BB malgré le nom (coût contre la vraie main adverse) ; null si l'adversaire n'a pas montré. */
  cost_vs_actual_chips: number | null
  leak_family: string | null
  rule_ids: string
  confidence: Confidence
  villain_type_used: string | null
  alt_best_equilibrium: OptionKey | null
  alt_ev_equilibrium_bb: number | null
  explanation_text: string
  slots: VerdictSlots
}

export interface Spot {
  id: number
  hand_id: string
  tournament_id: number
  /** Ordinal de l'action du héros (`actions[].ord`) : la décision se place juste avant cette action. */
  action_ord: number
  street: Street
  players_in_hand: number
  hero_position: Position
  heads_up: 0 | 1
  eff_stack_bb: number
  depth_band: string
  facing: string
  facing_size_band: string | null
  villain: string | null
  villain_stack_bb: number | null
  villain_deep: 0 | 1
  villain_type: string | null
  pot_bb: number
  to_call_bb: number
  pot_odds: number | null
  spr: number | null
  hero_hand_class: string
  hero_hand_detail: Record<string, unknown>
  board_texture: Record<string, unknown>
  action_taken: string
  size_taken_pct_pot: number | null
  villain_shown: string | null
  node_key: string
  features: Record<string, unknown>
  verdict: Verdict | null
  ev_table: EvRow[]
  ev_table_equilibrium: EvRow[]
}

export interface Evidence {
  marker: string
  /** Absent sur les pseudo-éléments (`hands`, `effective_label`, `stake`, `memory`) que l'API aplatit depuis le dict stocké. */
  hand_id?: string
  street?: Street | null
  detail: Record<string, unknown> | number | string | null
  label?: string
  weight?: number
  sublabel?: string | null
}

export interface VillainLabel {
  label: VillainType
  sublabels: string[]
  confidence: number
  evidence: Evidence[]
}

export interface Decisions {
  hand_id: string
  spots: Spot[]
  villain_labels: Record<string, VillainLabel>
}

export interface LeakExample {
  hand_id: string
  spot_id: number
  delta_ev_bb: number
  street: Street
  date: string
}

export interface Leak {
  family: string
  label: string
  n: number
  chips: number
  bb: number
  cost_actual_chips: number
  /** Négatif = coût. */
  chips_per_100: number
  freq_per_100: number
  trend_4w: number | null
  kinds: { mistake?: number; missed_value?: number }
  examples: LeakExample[]
  recent_n?: number
  prev_n?: number
}

export interface Strength {
  node_key: string
  n: number
  chips_per_100: number
}

export interface Theme {
  family: string
  label: string
  chips_per_100: number
  n: number
  freq_per_100: number
  reason: string
  examples: LeakExample[]
}

export interface Leaks {
  games: number
  /** Les `limit` familles les plus coûteuses (8 par défaut). */
  leaks: Leak[]
  strengths: Strength[]
  missed: Leak[]
  theme: Theme | null
  note: string
  /** Le reste, agrégé : nombre de familles, occasions, jetons/100 cumulés, premiers libellés. */
  others?: { families: number; n: number; chips_per_100: number; labels: string[] }
  total_families?: number
}

// ----------------------------------------------------------------------------- séries du bilan (graphiques)

export interface SeriesGame {
  i: number
  date: string
  stake: number
  cev: number
  cev_cum_mean: number
  /** CEV glissant sur `window` parties ; null tant qu'il y a moins de 30 parties. */
  cev_rolling: number | null
  eur_cum: number
  chips_cum: number
  place: number | null
  multiplier: number | null
  won: boolean
}

export interface SeriesBucket {
  /** `AAAA-MM-JJ` (jours) ou `AAAA-Www` (semaines), heure de Paris. */
  key: string
  games: number
  eur: number
  cev: number
  wins: number
}

export interface BilanSeries {
  n: number
  games: SeriesGame[]
  days: SeriesBucket[]
  weeks: SeriesBucket[]
  multipliers: Record<string, number>
  window: number
  method: string
}

export interface SeriesParams {
  since?: string
  until?: string
  stake?: number | string
  window?: number
  method?: CevMethod
}

export interface AuditRow {
  id: string
  description: string
  n: number
  k: number
  freq: number
  ci95: [number, number]
  target: number
  source: string
  flag: string | null
  reliability: string
  by_class: Record<string, { k: number; n: number; freq: number }>
}

export interface DriftAlert {
  text: string
  [k: string]: unknown
}

export interface HandDetail {
  id: string
  tournament_id: number
  idx: number
  played_at: string
  level: number
  sb: number
  bb: number
  ante: number
  button_seat: number
  hero: string
  hero_cards: string | null
  board: string[]
  total_pot: number
  went_to_showdown: boolean
  players: Player[]
  actions: Action[]
  luck: Luck | null
  zone: Zone | null
  position_zone: PositionZone | null
  /** Vides dans `/api/hands/{id}` : les décisions viennent de `/api/hands/{id}/decisions`. */
  spots: unknown[]
  verdicts: unknown[]
}

export interface About {
  limits: string[]
  not_replaced: string[]
  never_during_play: string
  attribution: string[]
}

export interface ImportResult {
  report: Record<string, unknown>
  log: string[]
}

// ----------------------------------------------------------------------------- entraîneur (M5)

export type TrainerSource = 'preflop' | 'mistake' | 'population' | 'manual'
export type TrainerMode = 'normal' | 'rng' | 'population' | 'predecision'
/** Les options arrivent en chaînes (`fold`, `call`, `25`) ; on tolère aussi `{id, label}`. */
export type TrainerOption = string | { id: string; label: string }

export interface TrainerQuestion {
  text: string
  mode: TrainerMode
  kind?: string
  /** Cartes en symboles (`7♥ 7♠`) ; `hero_cards_ascii` (`7h 7s`) sur les drills préflop. */
  hero_cards?: string | null
  hero_cards_ascii?: string | null
  hero_class?: string | null
  board?: string | null
  /** Les tapis en BB par position (`BTN`, `SB`, `BB`, ou `adversaire`). */
  stacks_bb?: Record<string, number> | null
  eff_stack_bb?: number | null
  depth_band?: string | null
  position?: string | null
  players?: number | null
  street?: string | null
  villain_action?: string | null
  villain_type?: string | null
  hypothesis?: string
  options: TrainerOption[]
  options_fr?: Record<string, string>
  /** Source de la réponse (grille, solveur, « ta main du 22/09 », population n = …). */
  source?: string
  source_label?: string
  /** Mode RNG : tirage 0–99 ; `tirage < threshold_pct` → action cible (`answer` = `action@fréquence`). */
  rng?: number
  threshold_pct?: number
  target_freq?: number
  series?: { id: string; step: number; of: number; depths?: number[] }
  explanation?: string | null
  hand_id?: string | null
  action_taken?: string
  verdict?: string | null
  delta_ev_bb?: number | null
  leak_family?: string | null
  guardrail?: string
  r3_range?: string
  open_range?: string
  nash_answer?: string
  ev_note?: string | null
  measured_pct?: number
  ci95_pct?: [number, number]
  n?: number
  metric?: string
  stake?: number
  attribution?: string
  [k: string]: unknown
}

export interface TrainerEvRow {
  option: string
  ev_bb: number | null
  /** Menu complet (mains réelles) : taille en BB, équité, folds observés, effectif, convention (« jeter = 0 BB »). */
  amount_bb?: number | null
  equity?: number | null
  fold_equity_observed?: number | null
  n_pop?: number | null
  convention?: string | null
  /** Option évaluée mais écartée de la recommandation (R4 : tapis sur limp à tapis profond sans données), avec la raison. */
  excluded?: string | null
}

/** Niveau de preuve d'une recommandation : calculé (Nash / équité), mesuré (n ≥ 100), tendance (30–99), règle de la spec, modélisé. */
export interface Evidence {
  level: 'calcule' | 'mesure' | 'tendance' | 'regle' | 'modele' | string
  label_fr: string
  n: number
}

export interface TrainerItem {
  id: number
  source: TrainerSource
  evidence?: Evidence | null
  spot_id: number | null
  category: string
  node_key: string
  question: TrainerQuestion
  answer: string
  ev_table: TrainerEvRow[]
  sm2_interval: number
  sm2_ease: number
  sm2_reps: number
  due_at: string
  history: unknown[]
}

export interface PressureBatch {
  items: TrainerItem[]
  seconds_each: number
  seconds_total: number
  stake_bb: number
  stake_fr: string
  streak_at_risk: boolean
  rule_fr: string
}

export interface TrainerSession {
  items: TrainerItem[]
  theme: string | null
  due: number
  new: number
  mode: string
  solid?: boolean
  batches?: PressureBatch[]
}

export interface AfterQuestion {
  text: string
  choices: string[]
  expected_fr: string
  hint_fr: string
  villain_type: string
  source: string
}

export interface TrainerAnswer {
  correct: boolean
  ev_lost_bb: number
  correct_option: string
  /** Option retenue (après correspondance d'une action libre) ; `hors_menu` quand la taille n'est pas évaluée. */
  answer?: string
  matched?: { option: string; note: string; action: string; amount_bb: number | null } | null
  menu?: { mode: 'raw' | 'zone'; note: string | null; cost_bb: number | null; taken: string | null } | null
  ev_table: TrainerEvRow[] | null
  next_due: string | null
  interval_days: number | null
  after_question: AfterQuestion | null
}

export interface TrainerDay {
  date: string
  items: number
  correct: number
  ev_lost_total: number
  ev_lost_mean: number | null
  accuracy: number | null
  mean_response_ms: number | null
  target_reached: boolean
}

export interface TrainerUnlock {
  level: number
  name: string
  n: number
  window: number
  accuracy: number | null
  ev_lost_mean: number | null
  passed: boolean
  prerequisites: string[]
  missing: string[]
  unlocked: boolean
  blocked_by: string[]
  status_fr: string
}

export interface TrainerGrade {
  n: number
  ev_lost_mean: number | null
  ev_lost_total: number
  grade: string | null
  accuracy: number | null
  best_streak: number
  current_streak: number
  mean_response_ms: number | null
  label_fr: string
}

export interface TrainerStats {
  daily: {
    days: TrainerDay[]
    period_days: number
    total_items: number
    ev_lost_mean: number | null
    days_active: number
    days_on_target: number
    target_min: number
    target_max: number
    today: string
    today_items: number
    advice_fr: string
  }
  evidence_counts?: Record<string, number>
  counts: { active: number; by_source: Record<string, number>; by_category: Record<string, number> }
  unlock: Record<string, TrainerUnlock>
  level: string
  theme: string | null
  recent_grade: TrainerGrade | null
}

export interface TransferRow {
  node_key: string
  drill_n: number
  drill_ev_lost_mean: number | null
  real_n: number
  real_delta_ev_mean: number | null
  gap_bb: number | null
  verdict_fr: string
}

export interface CurriculumLevel {
  level: number
  key: string
  name: string
  description: string
  item_categories: string[]
  item_sources: string[]
  drill_kinds: string[]
  prerequisites: string[]
}

export interface Curriculum {
  version: number
  date: string
  label: string
  source: string
  unlock: { min_accuracy: number; max_ev_lost_bb: number; window_questions: number; interleaved: boolean }
  session: { minutes: number; decisions: number; hands_per_day: [number, number]; theme_share: number; pressure: { spots: [number, number]; seconds_each: number } }
  levels: CurriculumLevel[]
}

// ----------------------------------------------------------------------------- paliers, simulateur, Overdrive (M7)

export interface StakeStats {
  games: number
  cev: number
  cev_corrected: number
  cev_ci95?: [number, number]
  cev_sd?: number
  r1_violations: number
  real_eur?: number
}

export interface LadderStep {
  id: number
  stake: number
  tables: number
  label: string
  status: string
  criterion: { games?: number; cev_corrected_min?: number; r1_violations_max?: number }
  bankroll_required_eur: number | null
  move_down: { stake: number; below_eur: number; until_eur?: number } | null
  target_date: string | null
  tables_min?: number
}

export interface Criterion {
  id: string
  label: string
  required: number
  value: number
  done: boolean
  remaining: number
  unit: string
  ci_half_width?: number
  ci_95?: [number, number]
  n?: number
  corrected?: boolean
  note?: string
}

export interface TablesWarning {
  tables: string
  games: number
  cev: number
  reference_cev: number
  reference_games: number
  gap: number
  stake: number
  text: string
}

export interface VarianceLandmark {
  games: number
  label: string
  ci_half_width: number
}

export interface LadderProgress {
  config: { version: number; date: string; source: string }
  bankroll_eur: number
  stake_played: number | null
  tables_played: number | null
  mode: string
  current: LadderStep
  next: LadderStep | null
  criteria: Criterion[]
  ready_for_next: boolean
  move_down: { stake: number; below_eur: number; until_eur: number | null; action: string | null; text: string } | null
  warnings: TablesWarning[]
  stats_used: StakeStats | null
  sigma: number
  ladder: LadderStep[]
  variance: { sigma: number; games: number; ci_half_width: number; landmarks: VarianceLandmark[] }
  simulator_defaults: {
    start_bankroll_eur: number
    start_stake: number
    down_stake: number
    move_down_below_eur: number
    move_up_again_at_eur: number
    target_eur: number
    max_games: number
    runs: number
    seed: number
    bust_rule: string
    [k: string]: unknown
  }
  texts: string[]
  note?: string
}

export interface Simulation {
  model: string
  runs: number
  max_games: number
  seed: number
  params: {
    cev: number
    start_eur: number
    start_stake: number
    down_stake: number
    move_down_below: number
    move_up_at: number
    target: number
    bust_below_eur: number
    table: string
    payout_mode: string
    p_win_by_stake: Record<string, number>
    [k: string]: unknown
  }
  p_target: number
  p_bust: number
  p_move_down: number
  p_unfinished: number
  games_to_target: { n: number; q25: number | null; median: number | null; q75: number | null; mean: number | null }
  games_to_bust: { n: number; median: number | null }
  p_target_by_games: Record<string, number>
  move_downs_mean: number
  share_games_at_down_stake: number
  final_bankroll_unfinished: { n: number; q25: number | null; median: number | null; q75: number | null }
  lines?: string[]
}

export interface SimulateParams {
  cev: number
  start_eur?: number
  start_stake?: number
  target?: number
  max_games?: number
  runs?: number
}

export interface OverdriveStatus {
  status: string
  miles_min: number
  miles_max: number
  miles_multiplier: number
  bonus_eur: number
  bonus_cost_miles: number
  games_per_unlock: number
  rake_eur_for_status: number
  games_for_status: number
  cashback_pct: number
  cashback_pct_boosted: number
}

export interface OverdrivePlan {
  source: { version: number; date: string; source: string; label: string }
  inputs: { games_per_day: number; stake: number; days: number; boost_unlocks_per_day: number; rake_rate: number }
  games_month: number
  rake_eur_month: number
  rake_eur_per_game: number
  miles_base_month: number
  miles_multiplier: number
  miles_month: number
  status: string
  status_bounds_miles: [number, number]
  next_status: { status: string; miles_min: number; rake_eur_needed: number } | null
  bonus_eur_month: number
  bonus_eur_month_boosted: number
  bonus_eur_month_expected: number
  boost_sustainable: boolean
  boost_factor_max: number
  unlocks_per_month: number
  days_per_unlock: number
  games_per_unlock: number
  games_per_unlock_by_status: Record<string, number>
  cashback_pct: number
  cashback_pct_boosted: number
  statuses: OverdriveStatus[]
}

export interface Ladder {
  bankroll_eur: number
  stake: number
  stats_by_stake: Record<string, StakeStats>
  stats_by_tables: Record<string, { games: number; cev: number }>
  progress: LadderProgress
  simulation: Simulation
  overdrive: OverdrivePlan
  updated_at: string
}

// ----------------------------------------------------------------------------- vu par les regs (M7)

export interface HudStat {
  k: number
  n: number
  p: number
  ci95: [number, number]
}

export interface Regs {
  window_days: number
  since: string
  stake: number | null
  three_handed: { BVTP: HudStat; PFR: HudStat; LSB: HudStat; MAINS: number }
  heads_up: { BTPR: HudStat; 'C-BET': HudStat; BBFR: HudStat; MAINS: number }
  definitions: Record<string, string>
  comments: string[]
  source: string
}

// ----------------------------------------------------------------------------- coach de séance (M6/M7)

export interface WarmupStep {
  key: string
  seconds: number
  text: string
  done: boolean
}

export interface LogicCard {
  text: string
  custom: boolean
  updated_at: string | null
  label: string
  lines: string[]
}

export interface Warmup {
  warmup: {
    version: number
    date: string
    label: string
    sources: string[]
    duration_min: string
    total_seconds: number
    steps: WarmupStep[]
    theme: Partial<Theme> | null
    [k: string]: unknown
  }
  logic_card: LogicCard
}

export interface CooldownField {
  key: string
  label: string
  prompt: string
}

export interface CooldownTemplate {
  title: string
  fields: CooldownField[]
  grades: Record<string, string>
  note: string
  inchworm: string
  texts: string[]
  label: string
  sources: string[]
}

export interface CooldownEntry {
  session_id: number
  session_date: string
  r8_grade: string | null
  answers: Record<string, string>
  grade: string
  saved_at: string
  label: string
  note?: string
  history?: unknown[]
  /** POST seulement : la séance a été créée (import pas encore fait). */
  created?: boolean
}

export interface Cooldown {
  template: CooldownTemplate
  recent: CooldownEntry[]
}

export interface Infraction {
  rule: string
  text: string
  [k: string]: unknown
}

export interface TiltSignals {
  r9_shoves: number
  hands: number
  r9_rate_per_100: number
  post_loss_window_spots: number
  cooler_bustouts: number
  cev_total: number
  cev_per_game: number
  note: string
}

export interface R8Session {
  index: number
  date: string
  start_at: string
  end_at: string
  start_paris: string
  end_paris: string
  duration_min: number
  tables_max: number
  games: number
  counted_games: number
  result_eur: number
  cev: number
  day_result_eur: number
  after_midnight_games: number
  infractions: Infraction[]
  rules_hit: string[]
  grade: string
  tilt_signals: TiltSignals
  tournament_ids: number[]
  text: string
}

export interface R8 {
  label: string
  config: { rules: Record<string, number | string>; version: number; date: string; source: string }
  scope: { since: string | null; stake: number | null; games: number }
  sessions: R8Session[]
  summary: string[]
  texts: string[]
  computed_at: string
}

export interface Prop {
  k: number
  n: number
  p: number
  ci95: [number, number]
}

export interface TiltVerdict {
  status: string
  text: string
}

export interface TiltMetric {
  label: string
  window: Prop
  base: Prop
  diff_points: number
  z: number
  significant: boolean
  verdict: TiltVerdict
}

export interface TiltBucket {
  bucket: string
  n: number
  mean: number
  sd: number
  half: number
  ci95: [number, number]
  real: boolean
  text: string
}

export interface Tilt {
  label: string
  min_pooled: number
  sigma_note: string
  scope: { stake: number | null; since: string | null; games: number; hands: number; spots: number; sessions: number }
  post_loss_window: {
    label: string
    source: string
    n_window_spots: number
    n_window_hands: number
    n_base_spots: number
    n_base_hands: number
    metrics: Record<string, TiltMetric>
    verdict_possible: boolean
    texts: string[]
  }
  post_loss_decision: { label: string; source: string; verdict: TiltVerdict; verdict_possible: boolean; texts: string[]; [k: string]: unknown }
  session_state: {
    label: string
    source: string
    verdict: TiltVerdict
    verdict_possible: boolean
    texts: string[]
    stop?: { sessions: number; verdict: TiltVerdict; [k: string]: unknown }
    [k: string]: unknown
  }
  r9: {
    label: string
    source: string
    allowed: string
    normal_rate_per_100: number
    tilt_rate_per_100: number
    overall: { n_shoves: number; n_hands: number; rate_per_100: number; status: string }
    texts: string[]
    [k: string]: unknown
  }
  proxies: {
    label: string
    source: string
    overall: { n: number; mean: number; half: number; [k: string]: unknown }
    session_minute: TiltBucket[]
    tables: TiltBucket[]
    hour: TiltBucket[]
    real_gaps: unknown[]
    texts: string[]
  }
  texts: string[]
  summary: string[]
  computed_at: string
}

export interface CoachSession {
  id: number
  date: string
  start_at: string
  end_at: string | null
  tables_max: number | null
  games: number
  result_eur: number | null
  cev: number | null
  grade: string | null
  note: string | null
  rules: { infractions: Infraction[]; rules_hit: string[]; label: string; duration_min: number; after_midnight_games: number; day_result_eur: number } | null
  tilt_signals: TiltSignals | null
  mental: { answers?: Record<string, string>; grade?: string; saved_at?: string; [k: string]: unknown } | null
}

export interface CoachSessions {
  sessions: CoachSession[]
  rules: string
}

// ----------------------------------------------------------------------------- coach hebdomadaire (M6)

export interface WeeklyChange {
  family: string
  label: string
  chips_per_100?: number
  n?: number
  before?: number
  after?: number
  delta?: number
  n_before?: number
  n_after?: number
}

export interface InchwormSession {
  date: string
  start_paris: string
  games: number
  cev: number
  cev_per_game: number
  result_eur: number
  grade: string
  infractions: string[]
  tables_max: number
  duration_min: number
  text: string
}

export interface WeeklyChanges {
  previous_week: string | null
  previous_created_at: string | null
  leaks: { appeared: WeeklyChange[]; disappeared: WeeklyChange[]; moved: WeeklyChange[] }
  population: { stake: string; rec_before: number; rec_after: number; reg_before: number; reg_after: number; n_before: number; n_after: number }[]
  cev: Record<string, { before: number; after: number; games_before: number; games_after: number; delta: number }>
  texts: string[]
  note: string
}

export interface Weekly {
  week: string
  since: string
  until: string
  stake: number | null
  main_stake: number | null
  scope: { games_week: number; games_total: number }
  bilan: Bilan
  leaks: Leaks
  leaks_60d: Leaks
  theme: (Partial<Theme> & { text?: string }) | null
  transfer: { family: string; label: string; since: string; measurable: boolean; text: string; [k: string]: unknown } | null
  audit: AuditRow[]
  drift: DriftAlert[]
  ladder: {
    available: boolean
    texts: string[]
    current?: LadderStep
    next?: LadderStep | null
    criteria?: Criterion[]
    warnings?: TablesWarning[]
    note?: string
    [k: string]: unknown
  }
  tilt: { label: string; summary: string[]; [k: string]: unknown }
  r8: { label: string; sessions: R8Session[]; grades: Record<string, number>; texts: string[] }
  inchworm: { days: number; sessions: number; worst: InchwormSession[]; best: InchwormSession[]; spread_per_game: number | null; texts: string[] }
  population_labels: Record<string, { rec: number; reg: number; unknown: number; n: number; rec_share: number; reg_share: number; unknown_share: number }>
  cev_cumul: { games: number; cev: number; cev_corrected: number; cev_corrected_ci95: [number, number]; real_eur: number }
  cev_window: { games: number; cev: number; cev_corrected: number; cev_corrected_ci95: [number, number]; real_eur: number }
  created_at: string
  changes: WeeklyChanges | null
  questions: string[]
  texts: string[]
  text: string
}

export interface WeeklyListItem {
  week: string
  theme: string | null
  created_at: string
}

export type JournalKind = 'hypothese' | 'drill' | 'relance' | 'mental' | 'note'

export interface JournalEntry {
  id: number
  created_at: string
  kind: string
  theme: string | null
  text: string
  data: unknown
  kind_fr: string
  theme_label: string | null
  created_paris: string
}

export interface JournalTimeline {
  family: string
  label: string
  since: string | null
  entries: JournalEntry[]
  counts: Record<string, number>
  transfer: { text: string; measurable: boolean; [k: string]: unknown } | null
  missing_steps: string[]
  texts: string[]
}

export interface ExportParams {
  family?: string
  hand_ids?: string
  limit?: number
  since?: string
  anonymize?: boolean
  stake?: number | string
}

// ----------------------------------------------------------------------------- routes

export const api = {
  status: () => call<Status>('/api/status'),
  bilan: (p: BilanParams = {}) => call<Bilan>(`/api/bilan${qs(p)}`),
  bilanSeries: (p: SeriesParams = {}) => call<BilanSeries>(`/api/bilan/series${qs(p)}`),
  tournaments: (p: TournamentParams = {}) => call<TournamentList>(`/api/tournaments${qs(p)}`),
  tournament: (id: number | string) => call<TournamentDetail>(`/api/tournaments/${encodeURIComponent(String(id))}`),
  hand: (id: string) => call<HandDetail>(`/api/hands/${encodeURIComponent(id)}`),
  about: () => call<About>('/api/about'),
  decisions: (handId: string) => call<Decisions>(`/api/hands/${encodeURIComponent(handId)}/decisions`),
  leaks: (p: { since?: string; until?: string; stake?: number | string; limit?: number } = {}) => call<Leaks>(`/api/leaks${qs(p)}`),
  audit: (p: { stake?: number | string; since?: string } = {}) => call<{ audits: AuditRow[] }>(`/api/audit${qs(p)}`),
  drift: (stake: number) => call<{ alerts: DriftAlert[] }>(`/api/population/drift${qs({ stake })}`),
  theme: () => call<Partial<Theme>>('/api/theme'),
  trainerFromSpot: (spot_id: number, kind: 'manual' | 'borderline') =>
    call<{ item_id: number | null }>('/api/trainer/items/from-spot', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spot_id, kind }),
    }),
  import: (source: string) =>
    call<ImportResult>('/api/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source }),
    }),
  // --- entraîneur
  trainerSession: (p: { n?: number; mode?: string; category?: string; seed?: number } = {}) => call<TrainerSession>(`/api/trainer/session${qs(p)}`),
  trainerAnswer: (body: { item_id: number; answer?: string; action?: string; amount_bb?: number | null; response_ms?: number; mode?: string; rng_draw?: number | null }) =>
    call<TrainerAnswer>('/api/trainer/answer', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  trainerStats: (days = 30) => call<TrainerStats>(`/api/trainer/stats${qs({ days })}`),
  trainerTransfer: () => call<{ rows: TransferRow[] }>('/api/trainer/transfer'),
  trainerCurriculum: () => call<Curriculum>('/api/trainer/curriculum'),
  // --- paliers
  ladder: () => call<Ladder>('/api/ladder'),
  settings: (body: { bankroll_eur?: number; theme_override?: string; logic_card?: string; rakeback_eur_month?: number }) =>
    call<{ ok: boolean }>('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  simulate: (p: SimulateParams) => call<Simulation>(`/api/simulate${qs(p)}`),
  overdrive: (p: { games_per_day?: number; stake?: number; days?: number } = {}) => call<{ plan: OverdrivePlan; example: OverdrivePlan }>(`/api/overdrive${qs(p)}`),
  regs: (p: { days?: number; stake?: number | string } = {}) => call<Regs>(`/api/regs${qs(p)}`),
  // --- coach de séance
  coachWarmup: () => call<Warmup>('/api/coach/warmup'),
  coachLogicCard: (text: string) => call<LogicCard>('/api/coach/logic-card', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) }),
  coachCooldown: () => call<Cooldown>('/api/coach/cooldown'),
  coachCooldownSave: (body: { session_date: string; answers: Record<string, string>; grade: string }) =>
    call<{ ok: boolean; saved: CooldownEntry }>('/api/coach/cooldown', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  coachR8: (p: { since?: string; stake?: number | string } = {}) => call<R8>(`/api/coach/r8${qs(p)}`),
  coachTilt: (p: { since?: string; stake?: number | string } = {}) => call<Tilt>(`/api/coach/tilt${qs(p)}`),
  coachSessions: (limit = 60) => call<CoachSessions>(`/api/coach/sessions${qs({ limit })}`),
  // --- coach hebdomadaire
  weekly: (p: { week?: string; stake?: number | string; save?: boolean } = {}) => call<Weekly>(`/api/coach/weekly${qs(p)}`),
  weeklyList: () => call<{ weeks: WeeklyListItem[] }>('/api/coach/weekly/list'),
  journal: (p: { kind?: string; theme?: string; limit?: number } = {}) => call<{ entries: JournalEntry[] }>(`/api/coach/journal${qs(p)}`),
  journalAdd: (body: { kind: JournalKind | string; text: string; theme?: string | null }) =>
    call<{ id: number }>('/api/coach/journal', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  journalDelete: (id: number) => call<{ ok: boolean }>(`/api/coach/journal/${id}`, { method: 'DELETE' }),
  journalTimeline: (family: string) => call<JournalTimeline>(`/api/coach/journal/timeline${qs({ family })}`),
  /** Texte brut (pack de mains à coller sur un Discord ou à envoyer à un coach). */
  exportPack: (p: ExportParams = {}) => callText(`/api/coach/export${qs(p)}`),
}

