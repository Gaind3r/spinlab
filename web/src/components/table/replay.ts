/**
 * Logique pure de la table : images successives d'une main (une par action), textes des lignes d'historique,
 * regroupement des options pour la barre d'action. Aucun rendu ici. Même logique que
 * `core/trainer/table_state.py` : mises par rue, pot = total engagé, tapis = départ − engagé.
 */
import type { Action, HandDetail } from '../../api'
import { fmtNum, NBSP } from '../../format'
import type { ActionGroups, TableAction, TableFrame, TableOption, TableSeat, TableState, TableStreet } from '../../tableTypes'

export const STREETS: TableStreet[] = ['preflop', 'flop', 'turn', 'river']
export const STREET_LABEL: Record<TableStreet, string> = { preflop: 'Préflop', flop: 'Flop', turn: 'Turn', river: 'River' }
export const BOARD_COUNT: Record<TableStreet, number> = { preflop: 0, flop: 3, turn: 4, river: 5 }
const POST_TYPES = new Set(['post_sb', 'post_bb', 'post_ante', 'post_dead'])

export function isPost(a: TableAction): boolean {
  return POST_TYPES.has(a.type)
}

/** `12,5 BB` : une décimale si besoin, aucune pour un entier. */
export function bbTxt(x: number | null | undefined, decimals?: number): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  const d = decimals ?? (Math.abs(x - Math.round(x)) < 0.005 ? 0 : Math.abs(x * 10 - Math.round(x * 10)) < 0.005 ? 1 : 2)
  return `${fmtNum(x, d)}${NBSP}BB`
}

/** `12,5 BB (250)` quand le niveau est connu. */
export function bbChips(x: number | null | undefined, bb: number | null | undefined, decimals?: number): string {
  const s = bbTxt(x, decimals)
  if (x === null || x === undefined || !bb) return s
  return `${s} (${fmtNum(Math.round(x * bb))})`
}

/** Résultat signé d'un joueur : `+8 BB (160)` / `−2 BB (40)` ; `chips` en jetons si le niveau est connu, sinon en BB. */
export function resultLabel(chips: number, bb: number | null): string {
  const v = bb ? chips / bb : chips
  const s = bbChips(Math.abs(v), bb, 1)
  return chips > 0 ? `+${s}` : chips < 0 ? `−${s}` : s
}

// ----------------------------------------------------------------------------- images de la main

function round2(x: number): number {
  return Math.round(x * 100) / 100
}

/**
 * Images 0…m d'une main à partir d'un état `base` et de son historique : l'image k est l'état **avant** l'action k
 * (donc après k actions) ; l'image m (toutes les actions jouées) est `base` lui-même quand il décrit l'instant de la
 * décision, ou une image de fin (`end`) construite ici pour le replayer.
 */
export function buildFrames(base: TableState, end?: { board: string[]; results?: Record<string, number>; cards?: Record<string, string | null>; reveal: boolean }): TableFrame[] {
  const hist = base.history
  const bb = base.level.bb
  const chips = (x: number): number | null => (bb ? Math.round(x * bb) : null)
  const seatsStart = [...base.seats].sort((a, b) => a.seat - b.seat)
  const committedTotal = new Map<string, number>()
  const committedStreet = new Map<string, number>()
  const folded = new Set<string>()
  const allin = new Set<string>()
  for (const s of seatsStart) {
    committedTotal.set(s.name, 0)
    committedStreet.set(s.name, 0)
  }
  let street: TableStreet = 'preflop'
  const frames: TableFrame[] = []

  const snapshot = (index: number, last: TableAction | null, next: TableAction | null): TableFrame => {
    const curStreet: TableStreet = next ? next.street : last ? last.street : 'preflop'
    const streetCommitted = new Map(committedStreet)
    if (next && last && next.street !== last.street) for (const k of streetCommitted.keys()) streetCommitted.set(k, 0)
    const pot = [...committedTotal.values()].reduce((a, b) => a + b, 0)
    const maxStreet = Math.max(0, ...streetCommitted.values())
    const toAct = next ? next.name : null
    const seats: TableSeat[] = seatsStart.map((s) => {
      const remaining = Math.max(0, s.stack_start_bb - (committedTotal.get(s.name) ?? 0))
      const c = streetCommitted.get(s.name) ?? 0
      return {
        ...s,
        stack_bb: round2(remaining),
        stack_chips: chips(remaining),
        committed_bb: round2(c),
        committed_chips: chips(c),
        cards: s.is_hero ? s.cards : null,
        folded: folded.has(s.name),
        allin: allin.has(s.name),
        to_act: s.name === toAct,
      }
    })
    let toCall = 0
    if (toAct) {
      const me = seatsStart.find((s) => s.name === toAct)
      const remaining = me ? me.stack_start_bb - (committedTotal.get(toAct) ?? 0) : 0
      toCall = Math.min(Math.max(0, maxStreet - (streetCommitted.get(toAct) ?? 0)), Math.max(0, remaining))
    }
    return {
      ...base,
      index,
      last,
      reveal: false,
      street: curStreet,
      board: base.board.slice(0, BOARD_COUNT[curStreet]),
      pot_bb: round2(pot),
      pot_chips: chips(pot),
      to_call_bb: round2(toCall),
      to_call_chips: chips(toCall),
      seats,
      history: hist.slice(0, index),
      to_act: toAct,
      next_ord: next?.ord ?? null,
      finished: false,
      spot_id: null,
      options: undefined,
    }
  }

  frames.push(snapshot(0, null, hist[0] ?? null))
  hist.forEach((a, i) => {
    if (a.street !== street) {
      street = a.street
      for (const k of committedStreet.keys()) committedStreet.set(k, 0)
    }
    committedTotal.set(a.name, (committedTotal.get(a.name) ?? 0) + a.amount_bb)
    if (a.type === 'post_sb' || a.type === 'post_bb' || a.type === 'check' || a.type === 'call' || a.type === 'bet' || a.type === 'raise') {
      committedStreet.set(a.name, a.to_amount_bb)
    }
    if (a.type === 'fold') folded.add(a.name)
    if (a.allin) allin.add(a.name)
    const next = hist[i + 1] ?? null
    if (next || end) frames.push(snapshot(i + 1, a, next))
  })

  const m = hist.length
  if (end) {
    // image de fin : tableau complet (cartes à venir des tapis), cartes montrées, résultats, mises ramassées
    const lastFrame = frames[frames.length - 1]!
    const fullBoard = end.board.length ? end.board : base.board
    const finalStreet: TableStreet = fullBoard.length >= 5 ? 'river' : fullBoard.length === 4 ? 'turn' : fullBoard.length === 3 ? 'flop' : lastFrame.street
    frames.push({
      ...lastFrame,
      index: m,
      reveal: end.reveal,
      street: finalStreet,
      board: fullBoard,
      to_act: null,
      next_ord: null,
      finished: true,
      to_call_bb: 0,
      to_call_chips: 0,
      results: end.results,
      seats: lastFrame.seats.map((s) => ({
        ...s,
        committed_bb: 0,
        committed_chips: bb ? 0 : null,
        to_act: false,
        cards: s.is_hero ? s.cards : (end.cards?.[s.name] ?? null),
      })),
    })
  } else {
    // l'instant de la décision : l'état de l'API fait foi (rue, tableau, mises remises à zéro, à payer)
    frames.push({ ...base, seats: [...base.seats].sort((a, b) => a.seat - b.seat), index: m, last: hist[m - 1] ?? null, reveal: false })
  }
  return frames
}

/** Indice de la première action volontaire (après les blindes) : point de départ naturel de l'animation. */
export function firstVoluntary(frames: TableFrame[]): number {
  const hist = frames[frames.length - 1]?.history ?? []
  const i = hist.findIndex((a) => !isPost(a))
  return i < 0 ? Math.max(0, frames.length - 1) : i
}

// ----------------------------------------------------------------------------- vraie main → état de table

const POS_OF_HU: Record<string, string> = { SB: 'SB', BB: 'BB' }

function handAction(h: HandDetail, a: Action): TableAction {
  const p = h.players.find((x) => x.name === a.player)
  const pos = p?.position ?? (POS_OF_HU[a.player] ?? '')
  return {
    ord: a.ord,
    street: a.street,
    name: a.player,
    position: pos,
    type: a.type,
    amount_bb: a.amount / h.bb,
    to_amount_bb: a.to_amount / h.bb,
    allin: a.is_allin,
    is_hero: a.player === h.hero,
    text: '',
  }
}

/** Toutes les images d'une vraie main (`/api/hands/{id}`), de la distribution à la fin (abattage ou dernier fold). */
export function framesFromHand(h: HandDetail): TableFrame[] {
  const players = [...h.players].sort((a, b) => a.seat - b.seat)
  const headsUp = players.length === 2
  const seats: TableSeat[] = players.map((p) => ({
    seat: p.seat,
    name: p.name,
    position: p.position,
    is_hero: p.is_hero,
    is_button: p.seat === h.button_seat || (headsUp && p.position === 'SB'),
    stack_bb: p.stack_start / h.bb,
    stack_chips: p.stack_start,
    stack_start_bb: p.stack_start / h.bb,
    committed_bb: 0,
    committed_chips: 0,
    cards: p.is_hero ? (p.cards ?? h.hero_cards) : null,
    folded: false,
    allin: false,
    to_act: false,
  }))
  const base: TableState = {
    hand_id: h.id,
    players: players.length,
    heads_up: headsUp,
    hero: h.hero,
    button_seat: h.button_seat,
    level: { sb: h.sb, bb: h.bb, ante: h.ante },
    street: 'preflop',
    board: h.board,
    pot_bb: 0,
    pot_chips: 0,
    to_call_bb: 0,
    to_call_chips: 0,
    seats,
    history: h.actions.map((a) => handAction(h, a)),
    to_act: null,
    next_ord: null,
    finished: false,
    played_at: h.played_at,
  }
  const results: Record<string, number> = {}
  const cards: Record<string, string | null> = {}
  for (const p of players) {
    results[p.name] = p.result
    cards[p.name] = p.cards
  }
  return buildFrames(base, { board: h.board, results, cards, reveal: true })
}

// ----------------------------------------------------------------------------- textes

/** « Joueur 2 (BB) » ; pas de doublon quand le nom contient déjà la position (« Adversaire SB », « Toi »). */
export function actorLabel(a: { name: string; position: string }): string {
  if (!a.position || a.name.includes(a.position) || a.name === 'Toi') return a.name
  return `${a.name} (${a.position})`
}

/** Verbe de la ligne d'historique : « relance à 2 BB », « suit 1 BB », « se couche », « parole », « mise la petite blinde 0,5 BB ». */
export function actionVerb(a: TableAction): string {
  let s: string
  switch (a.type) {
    case 'post_sb':
      s = `mise la petite blinde ${bbTxt(a.amount_bb)}`
      break
    case 'post_bb':
      s = `mise la grosse blinde ${bbTxt(a.amount_bb)}`
      break
    case 'post_ante':
      s = `ante ${bbTxt(a.amount_bb)}`
      break
    case 'post_dead':
      s = `blinde morte ${bbTxt(a.amount_bb)}`
      break
    case 'fold':
      s = 'se couche'
      break
    case 'check':
      s = 'parole'
      break
    case 'call':
      s = `suit ${bbTxt(a.amount_bb)}`
      break
    case 'bet':
      s = `mise ${bbTxt(a.amount_bb)}`
      break
    case 'raise':
      s = `relance à ${bbTxt(a.to_amount_bb)}`
      break
    default:
      s = a.text || a.type
  }
  return a.allin ? `${s} — tapis` : s
}

/** Mot court affiché sur le siège pendant l'animation (« Relance 2 BB », « Suit », « Parole », « Couché »). */
export function actionShort(a: TableAction): string {
  switch (a.type) {
    case 'post_sb':
      return 'Petite blinde'
    case 'post_bb':
      return 'Grosse blinde'
    case 'post_ante':
      return 'Ante'
    case 'post_dead':
      return 'Blinde morte'
    case 'fold':
      return 'Couché'
    case 'check':
      return 'Parole'
    case 'call':
      return a.allin ? 'Suit — tapis' : 'Suit'
    case 'bet':
      return a.allin ? 'Tapis' : `Mise ${bbTxt(a.amount_bb)}`
    case 'raise':
      return a.allin ? 'Tapis' : `Relance ${bbTxt(a.to_amount_bb)}`
    default:
      return a.text
  }
}

export function streetsOf(frames: TableFrame[]): TableStreet[] {
  const seen = new Set<TableStreet>()
  for (const f of frames) seen.add(f.street)
  return STREETS.filter((s) => seen.has(s))
}

// ----------------------------------------------------------------------------- options

const PASSIVE = new Set(['check', 'call', 'limp', 'complete'])
const AGGRESSIVE = new Set(['minraise', 'raise', '3bet', 'iso', 'iso3', 'bet', 'bet_small', 'bet_medium', 'bet_big', 'checkraise', 'donk', 'shove', 'iso_shove'])

export function isShove(id: string): boolean {
  return id === 'shove' || id === 'iso_shove'
}

/** Trois cases façon Winamax ; les tailles agressives triées par montant (tapis en dernier). */
export function groupOptions(options: TableOption[]): ActionGroups {
  const g: ActionGroups = { fold: null, passive: null, aggressive: [], other: [] }
  for (const o of options) {
    if (o.id === 'fold') g.fold = g.fold ?? o
    else if (PASSIVE.has(o.id)) g.passive = g.passive ?? o
    else if (AGGRESSIVE.has(o.id) || o.key === 'R' || o.key === 'A') g.aggressive.push(o)
    else g.other.push(o)
  }
  g.aggressive.sort((a, b) => {
    if (isShove(a.id) !== isShove(b.id)) return isShove(a.id) ? 1 : -1
    const x = a.amount_bb ?? Number.POSITIVE_INFINITY
    const y = b.amount_bb ?? Number.POSITIVE_INFINITY
    return x - y
  })
  return g
}

/** Libellé français de l'option, montant compris : « Suivre 5,2 BB », « Miser 4 BB (⅓ pot) », « Tapis 18 BB ». */
export function optionLabelFr(o: TableOption): string {
  const amt = o.amount_bb !== null && o.amount_bb !== undefined ? bbTxt(o.amount_bb) : ''
  switch (o.id) {
    case 'fold':
      return 'Se coucher'
    case 'check':
      return 'Parole'
    case 'call':
      return amt ? `Suivre ${amt}` : 'Suivre'
    case 'limp':
    case 'complete':
      return amt ? `Compléter ${amt}` : 'Compléter'
    case 'minraise':
      return `Relancer à ${amt || `2${NBSP}BB`}`
    case 'raise':
      return amt ? `Relancer à ${amt}` : 'Relancer'
    case '3bet':
      return amt ? `Sur-relancer à ${amt}` : 'Sur-relancer'
    case 'iso':
    case 'iso3':
      return amt ? `Iso-relancer à ${amt}` : 'Iso-relancer'
    case 'bet':
    case 'donk':
      return amt ? `Miser ${amt}` : 'Miser'
    case 'bet_small':
      return amt ? `Miser ${amt} (⅓ pot)` : 'Miser ⅓ pot'
    case 'bet_medium':
      return amt ? `Miser ${amt} (⅔ pot)` : 'Miser ⅔ pot'
    case 'bet_big':
      return amt ? `Miser ${amt} (pot)` : 'Miser le pot'
    case 'checkraise':
      return amt ? `Check-relancer à ${amt}` : 'Check-relancer'
    case 'shove':
    case 'iso_shove':
      return amt ? `Tapis ${amt}` : 'Tapis'
    default:
      return o.label || o.id
  }
}

/** Verbe seul (ligne du haut du gros bouton). */
export function optionVerb(o: TableOption): string {
  const full = optionLabelFr(o)
  const i = full.search(/ \d| à |\s\(/)
  return i > 0 ? full.slice(0, i) : full
}

/** Partie montant (ligne du bas du gros bouton), vide s'il n'y en a pas. */
export function optionAmount(o: TableOption): string {
  const full = optionLabelFr(o)
  const verb = optionVerb(o)
  return full.slice(verb.length).trim()
}

/** Options reconstruites depuis une table d'EV (replayer sans état API) : libellés sans montant sauf tapis / à payer. */
export function optionsFromEv(rows: { option: string; ev_bb: number | null; detail?: { size_bb?: number | null } }[], state: { to_call_bb: number; pot_bb: number; seats: TableSeat[] }): TableOption[] {
  const hero = state.seats.find((s) => s.is_hero)
  return rows.map((r) => {
    const id = r.option
    let amount: number | null = typeof r.detail?.size_bb === 'number' ? r.detail.size_bb : null
    if (id === 'call' || id === 'limp' || id === 'complete') amount = state.to_call_bb
    else if (id === 'minraise') amount = amount ?? 2
    else if (id === 'iso' || id === 'iso3') amount = amount ?? 3
    else if (id === 'bet_small') amount = amount ?? round2(0.33 * state.pot_bb)
    else if (id === 'bet_medium') amount = amount ?? round2(0.67 * state.pot_bb)
    else if (id === 'bet_big') amount = amount ?? round2(state.pot_bb)
    else if (isShove(id)) amount = hero ? hero.stack_bb : null
    const key = id === 'fold' ? 'F' : PASSIVE.has(id) ? 'C' : isShove(id) ? 'A' : AGGRESSIVE.has(id) ? 'R' : ''
    return { id, label: id, key, amount_bb: amount, ev_bb: r.ev_bb }
  })
}


/** Étiquettes d'adversaire (classifieur, `/decisions`) posées sur les sièges des images : {label, sub, type}. */
export function withTags(frames: TableFrame[], labels: Record<string, { label: string; sublabels?: string[] | string | null }> | null | undefined): TableFrame[] {
  if (!labels) return frames
  const TAG: Record<string, string> = { rec: 'récréatif', reg: 'reg', unknown: 'inconnu' }
  const tagOf = (name: string) => {
    const l = labels[name]
    if (!l) return null
    const subs = Array.isArray(l.sublabels) ? l.sublabels : typeof l.sublabels === 'string' ? l.sublabels.replace(/[[\]"]/g, '').split(',').map((x) => x.trim()).filter(Boolean) : []
    return { label: TAG[l.label] ?? l.label, sub: subs[0] ? SUB_FR[subs[0]] ?? subs[0].replace(/_/g, ' ') : null, type: l.label }
  }
  return frames.map((f) => ({ ...f, seats: f.seats.map((s) => (s.is_hero ? s : { ...s, tag: tagOf(s.name) })) }))
}

const SUB_FR: Record<string, string> = {
  limper: 'limpeur',
  big_baller: 'grosses mises',
  sizing_tell: 'sizing tell',
  fast_player: 'rapide',
  under_bluffer: 'sous-bluffeur',
  station: 'station',
  bb_overfolder: 'jette trop en BB',
  maniac: 'maniaque',
  nit: 'serré',
  shover: 'pousseur',
  min_raiser: 'min-raiseur',
  limp_caller: 'paie les iso',
  overfolder: 'jette trop',
  timing_tell: 'timing',
  shortstack_limper: 'limpe court',
  trapper: 'piégeur',
}
