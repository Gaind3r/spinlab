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
  leaks: Leak[]
  strengths: Strength[]
  missed: Leak[]
  theme: Theme | null
  note: string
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

// ----------------------------------------------------------------------------- routes

export const api = {
  status: () => call<Status>('/api/status'),
  bilan: (p: BilanParams = {}) => call<Bilan>(`/api/bilan${qs(p)}`),
  tournaments: (p: TournamentParams = {}) => call<TournamentList>(`/api/tournaments${qs(p)}`),
  tournament: (id: number | string) => call<TournamentDetail>(`/api/tournaments/${encodeURIComponent(String(id))}`),
  hand: (id: string) => call<HandDetail>(`/api/hands/${encodeURIComponent(id)}`),
  about: () => call<About>('/api/about'),
  decisions: (handId: string) => call<Decisions>(`/api/hands/${encodeURIComponent(handId)}/decisions`),
  leaks: (p: { since?: string; until?: string; stake?: number | string } = {}) => call<Leaks>(`/api/leaks${qs(p)}`),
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
}
