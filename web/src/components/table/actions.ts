/**
 * Logique de la barre d'action façon Winamax : ce que le héros peut faire (parole ou suivre, miser ou relancer),
 * bornes et crans de taille, et correspondance d'une action libre vers l'option évaluée la plus proche
 * (même règle que `core/trainer/menu.py` : bandes de mise < 45 / 45–80 / > 80 % du pot, relance « proche » jusqu'à ×1,5,
 * ≥ 85 % du tapis = tapis). Arithmétique d'affichage : rien n'est décidé ici.
 */
import type { FreeAction, TableFrame, TableOption, TableState } from '../../tableTypes'
import { isShove, optionLabelFr } from './replay'

export interface Sizing {
  /** `bet` : première mise de la rue (montant) ; `raise` : relance (total « à »). */
  kind: 'bet' | 'raise'
  min: number
  max: number
  step: number
  /** Crans affichés (libellé court → montant), tapis compris en dernier. */
  presets: { label: string; amount: number; key: string }[]
  /** Montant déjà mis par le héros sur la rue (compris dans le total « à » d'une relance). */
  committed: number
}

export interface Legal {
  canFold: boolean
  canCheck: boolean
  canCall: boolean
  /** À payer, borné au tapis. */
  callAmount: number
  callIsAllIn: boolean
  /** Null quand le héros ne peut plus que suivre ou se coucher. */
  sizing: Sizing | null
  stack: number
}

function round2(x: number): number {
  return Math.round(x * 100) / 100
}
function roundStep(x: number, step: number): number {
  return round2(Math.round(x / step) * step)
}

/** Plus grand engagement sur la rue et dernier incrément de relance (pour la relance minimale). */
function streetBets(state: TableState | TableFrame): { top: number; increment: number } {
  let top = 0
  let prev = 0
  let increment = 1
  const posts = state.history.filter((a) => a.street === state.street)
  for (const a of posts) {
    if (a.type === 'post_sb' || a.type === 'post_bb' || a.type === 'bet' || a.type === 'raise' || a.type === 'post_dead') {
      const to = a.to_amount_bb
      if (to > top) {
        if (top > 0 && a.type !== 'post_sb') increment = Math.max(increment, round2(to - top))
        prev = top
        top = to
      }
    }
  }
  void prev
  if (state.street === 'preflop') {
    const max = Math.max(0, ...state.seats.map((s) => s.committed_bb))
    top = Math.max(top, max)
    if (top <= 1) increment = 1
  } else {
    top = Math.max(top, ...state.seats.map((s) => s.committed_bb), 0)
  }
  return { top, increment: Math.max(increment, 1) }
}

/** Ce que le héros peut faire dans cet état, avec les crans de taille (préflop : 2 / 2,5 / 3 BB ; postflop : ⅓ ½ ⅔ pot). */
export function legalActions(state: TableState | TableFrame): Legal {
  const hero = state.seats.find((s) => s.is_hero)
  const stack = hero ? hero.stack_bb : 0
  const committed = hero ? hero.committed_bb : 0
  const toCall = Math.max(0, state.to_call_bb)
  const callAmount = round2(Math.min(toCall, stack))
  const canCall = toCall > 0 && stack > 0
  const canCheck = toCall <= 0
  const { top, increment } = streetBets(state)
  const pot = state.pot_bb
  const maxTo = round2(stack + committed)
  let sizing: Sizing | null = null
  const preflop = state.street === 'preflop'
  const kind: 'bet' | 'raise' = preflop || top > 0 ? 'raise' : 'bet'
  if (stack > toCall + 1e-9) {
    const step = maxTo <= 12 ? 0.25 : 0.5
    if (kind === 'bet') {
      const min = Math.min(1, stack)
      const presets: Sizing['presets'] = []
      const push = (label: string, amount: number, key: string) => {
        const a = round2(Math.min(stack, Math.max(min, amount)))
        if (!presets.some((p) => Math.abs(p.amount - a) < 1e-9)) presets.push({ label, amount: a, key })
      }
      push('⅓ pot', pot / 3, '1')
      push('½ pot', pot / 2, '2')
      push('⅔ pot', (2 * pot) / 3, '3')
      push('Pot', pot, '4')
      push('Tapis', stack, '5')
      sizing = { kind, min, max: round2(stack), step, presets, committed }
    } else {
      const minTo = round2(Math.min(maxTo, Math.max(top + increment, 2)))
      const potRaiseTo = round2(Math.min(maxTo, committed + toCall + (pot + toCall)))
      const presets: Sizing['presets'] = []
      const push = (label: string, amount: number, key: string) => {
        const a = round2(Math.min(maxTo, Math.max(minTo, amount)))
        if (!presets.some((p) => Math.abs(p.amount - a) < 1e-9)) presets.push({ label, amount: a, key })
      }
      if (preflop && top <= 1) {
        push('Min', 2, '1')
        push('2,5 BB', 2.5, '2')
        push('3 BB', 3, '3')
        push('Pot', potRaiseTo, '4')
      } else {
        push('Min', minTo, '1')
        push('2,5×', top * 2.5, '2')
        push('3×', top * 3, '3')
        push('Pot', potRaiseTo, '4')
      }
      push('Tapis', maxTo, '5')
      sizing = { kind, min: minTo, max: maxTo, step, presets, committed }
    }
  }
  return { canFold: true, canCheck, canCall, callAmount, callIsAllIn: canCall && toCall >= stack - 1e-9, sizing, stack }
}

/** Libellé court d'une action libre : « Relancer à 6,5 BB », « Miser 2 BB », « Tapis », « Suivre », « Parole », « Se coucher ». */
export function freeActionLabel(a: FreeAction, legal?: Legal | null): string {
  switch (a.kind) {
    case 'fold':
      return 'Se coucher'
    case 'check':
      return 'Parole'
    case 'call': {
      const amt = a.amount_bb ?? legal?.callAmount ?? 0
      return amt > 0 ? `Suivre ${bb(amt)}` : 'Suivre'
    }
    case 'allin':
      return a.amount_bb ? `Tapis ${bb(a.amount_bb)}` : 'Tapis'
    case 'bet':
      return a.amount_bb ? `Miser ${bb(a.amount_bb)}` : 'Miser'
    case 'raise':
      return a.amount_bb ? `Relancer à ${bb(a.amount_bb)}` : 'Relancer'
  }
}

function bb(x: number): string {
  return `${x.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} BB`
}

const PASSIVE = new Set(['check', 'call', 'limp', 'complete'])
const BET_FRACTION: Record<string, number> = { bet_small: 1 / 3, bet_medium: 2 / 3, bet_big: 1 }
const FRAC_FR: Record<string, string> = { bet_small: '⅓ pot', bet_medium: '⅔ pot', bet_big: 'pot' }

export interface Match {
  option: string
  note: string
}

/**
 * Action libre → option du menu évalué (même règle que le serveur ; sert au replayer, qui note localement).
 * « hors_menu » quand la taille n'est évaluée nulle part.
 */
export function matchAction(a: FreeAction, options: TableOption[], state: TableState | TableFrame): Match {
  const ids = new Map(options.map((o) => [o.id, o]))
  const hero = state.seats.find((s) => s.is_hero)
  const stack = hero ? hero.stack_bb : 0
  const committed = hero ? hero.committed_bb : 0
  const toCall = Math.max(0, state.to_call_bb)
  const pot = state.pot_bb
  const shoveId = ['shove', 'iso_shove'].find((s) => ids.has(s)) ?? null
  const agg = options.filter((o) => o.id !== 'fold' && !PASSIVE.has(o.id) && !isShove(o.id) && o.amount_bb !== null)
  if (a.kind === 'fold') return { option: 'fold', note: ids.has('fold') ? '' : 'jeter = 0 BB par convention (parole était gratuite)' }
  if (a.kind === 'check') return ids.has('check') ? { option: 'check', note: '' } : { option: 'hors_menu', note: "parole n'est pas possible ici" }
  if (a.kind === 'call') {
    for (const o of ['call', 'limp', 'complete']) if (ids.has(o)) return { option: o, note: '' }
    if (ids.has('check') && toCall <= 0) return { option: 'check', note: '' }
    return { option: 'hors_menu', note: "suivre n'est pas une option évaluée ici" }
  }
  if (a.kind === 'allin') {
    if (shoveId) return { option: shoveId, note: '' }
    if (ids.has('call') && toCall >= stack - 1e-9) return { option: 'call', note: 'suivre engage tout ton tapis' }
    return { option: 'hors_menu', note: "le tapis n'est pas une option évaluée ici" }
  }
  const amt = a.amount_bb ?? 0
  const totalForRaise = stack + committed
  const allIn = a.kind === 'raise' ? amt >= totalForRaise * 0.85 : amt >= stack * 0.85
  if (allIn) {
    if (shoveId) return { option: shoveId, note: amt >= totalForRaise - 1e-9 || amt >= stack - 1e-9 ? '' : 'classée comme tapis (≥ 85 % du tapis)' }
    if (ids.has('call') && toCall >= stack - 1e-9) return { option: 'call', note: 'suivre engage tout ton tapis' }
    return { option: 'hors_menu', note: "le tapis n'est pas une option évaluée ici" }
  }
  if (a.kind === 'bet' && pot > 0 && agg.some((o) => o.id in BET_FRACTION)) {
    const pct = (100 * amt) / pot
    const band = pct < 45 ? 'bet_small' : pct < 80 ? 'bet_medium' : 'bet_big'
    if (ids.has(band)) {
      const exact = Math.abs(pct - 100 * BET_FRACTION[band]!) < 8
      return { option: band, note: exact ? '' : `mise de ${Math.round(pct)} % du pot classée comme « ${FRAC_FR[band]} » (bande de taille)` }
    }
    const cands = agg.filter((o) => o.id in BET_FRACTION)
    const near = cands.reduce((b, o) => (Math.abs(100 * BET_FRACTION[o.id]! - pct) < Math.abs(100 * BET_FRACTION[b.id]! - pct) ? o : b))
    return { option: near.id, note: `mise de ${Math.round(pct)} % du pot classée comme « ${FRAC_FR[near.id]} » (taille évaluée la plus proche)` }
  }
  if (agg.length) {
    const near = agg.reduce((b, o) => (Math.abs(Math.log(Math.max(amt, 1e-9) / Math.max(o.amount_bb!, 1e-9))) < Math.abs(Math.log(Math.max(amt, 1e-9) / Math.max(b.amount_bb!, 1e-9))) ? o : b))
    const ratio = Math.max(amt, 1e-9) / Math.max(near.amount_bb!, 1e-9)
    if (Math.abs(amt - near.amount_bb!) < 0.26) return { option: near.id, note: '' }
    if (ratio >= 1 / 1.5 && ratio <= 1.5) return { option: near.id, note: `${a.kind === 'raise' ? 'relance à' : 'mise de'} ${amt.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} BB classée comme « ${optionLabelFr(near)} » (taille évaluée la plus proche)` }
  }
  const menu = options
    .filter((o) => o.id !== 'fold' && !PASSIVE.has(o.id))
    .map((o) => optionLabelFr(o))
    .join(' / ')
  return { option: 'hors_menu', note: `${a.kind === 'raise' ? 'relance à' : 'mise de'} ${amt.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} BB : taille absente du menu évalué ici (${menu || 'aucune relance évaluée'})` }
}

export { roundStep }
