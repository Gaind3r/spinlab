/**
 * Types de l'état de table « comme en partie » (API `table` des items d'entraînement et `/api/hands/{id}/state`).
 * Les montants sont en BB ; les jetons (`*_chips`) existent quand le niveau de blindes est connu (vraies mains).
 */

export type TableStreet = 'preflop' | 'flop' | 'turn' | 'river'
export type TableActionType = 'post_sb' | 'post_bb' | 'post_ante' | 'post_dead' | 'fold' | 'check' | 'call' | 'bet' | 'raise'
export type TablePosition = 'BTN' | 'SB' | 'BB'
export type OptionKey = 'F' | 'C' | 'R' | 'A' | ''

export interface TableSeat {
  seat: number
  name: string
  position: TablePosition | string
  is_hero: boolean
  is_button: boolean
  /** Tapis restant (BB) après les actions appliquées. */
  stack_bb: number
  stack_chips: number | null
  stack_start_bb: number
  /** Mise engagée sur la rue en cours (BB), remise à zéro à chaque nouvelle rue. */
  committed_bb: number
  committed_chips: number | null
  /** `Ah Kd` ; null = cartes cachées (dos). */
  cards: string | null
  folded: boolean
  allin: boolean
  to_act: boolean
  /** Étiquette d'adversaire (classifieur) affichée sur la plaque, comme une note Winamax ; null pour le héros ou sans avis. */
  tag?: { label: string; sub: string | null; type: string } | null
}

export interface TableAction {
  /** Indice de l'action dans la main (`actions[].ord`) ; absent sur les drills synthétiques. */
  ord?: number | null
  street: TableStreet
  name: string
  position: TablePosition | string
  type: TableActionType
  amount_bb: number
  to_amount_bb: number
  allin: boolean
  is_hero: boolean
  text: string
}

export interface TableOption {
  id: string
  /** Libellé de l'API (« Suivre 10,5 BB », « Tapis 18 BB », « Relancer 2 BB ») ; redit en français côté web. */
  label: string
  key: OptionKey
  amount_bb: number | null
  ev_bb: number | null
}

export interface TableLevel {
  sb: number | null
  bb: number | null
  ante: number | null
}

export interface TableState {
  hand_id: string | null
  players: number
  heads_up: boolean
  hero: string
  button_seat: number
  level: TableLevel
  street: TableStreet
  board: string[]
  /** Pot total (mises de la rue en cours comprises). */
  pot_bb: number
  pot_chips: number | null
  to_call_bb: number
  to_call_chips: number | null
  seats: TableSeat[]
  /** Toutes les actions déjà jouées, dans l'ordre (blindes comprises). */
  history: TableAction[]
  to_act: string | null
  next_ord: number | null
  finished: boolean
  synthetic?: boolean
  note?: string | null
  played_at?: string
  /** Présents sur `/api/hands/{id}/state?ord=N` quand N est une décision du héros. */
  spot_id?: number | null
  options?: TableOption[]
  /** Cadre du menu complet : `raw` (EV brutes cohérentes) ou `zone` (préflop : la grille tranche), coût retenu, action jouée. */
  menu?: { mode: 'raw' | 'zone'; note: string | null; cost_bb: number | null; taken: string | null } | null
}

/** Action libre façon Winamax : ce que le joueur fait à la table, avant toute correspondance avec le menu évalué. */
export type FreeActionKind = 'fold' | 'check' | 'call' | 'bet' | 'raise' | 'allin'
export interface FreeAction {
  kind: FreeActionKind
  /** Montant en BB : mise, ou total « à » de la relance ; absent pour se coucher / parole / suivre / tapis. */
  amount_bb?: number | null
}

/** Une image de la main : l'état de table après `index` actions, plus de quoi l'afficher et l'animer. */
export interface TableFrame extends TableState {
  index: number
  /** Action qui vient d'être jouée (null pour l'image de départ). */
  last: TableAction | null
  /** Vrai sur l'image de fin (abattage ou fin de la main) : cartes montrées, tableau complet, résultats. */
  reveal: boolean
  /** Résultat de chaque joueur en jetons (image de fin seulement). */
  results?: Record<string, number>
}

/** Groupe d'options pour la barre d'action façon Winamax : [coucher] [parole / suivre] [miser / relancer / tapis]. */
export interface ActionGroups {
  fold: TableOption | null
  passive: TableOption | null
  aggressive: TableOption[]
  /** Options qui n'entrent dans aucune des trois cases (drills population : pourcentages). */
  other: TableOption[]
}
