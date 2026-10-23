/**
 * Libellés français statiques pour les décisions : options, verdicts, étiquettes d'adversaire, preuves, nœuds.
 * Tout est une table fixe ; rien n'est généré à l'exécution.
 */
import type { Evidence, VerdictKind, VillainType } from './api'
import { fmtNum, NBSP } from './format'

export const OPTION_FR: Record<string, string> = {
  fold: 'jeter',
  check: 'checker',
  call: 'payer',
  bet_small: 'miser petit (≈ ⅓ pot)',
  bet_medium: 'miser moyen (≈ ⅔ pot)',
  bet_big: 'miser gros (≈ pot)',
  bet: 'miser',
  minraise: 'min-relancer (2 BB)',
  raise: 'relancer',
  iso: 'iso-relancer',
  shove: 'faire tapis',
  limp: 'limper',
  complete: 'compléter la petite blinde',
  donk: 'miser en premier (donk)',
  '3bet': 'sur-relancer',
  checkraise: 'check-relancer',
}

export function optionFr(o: string | null | undefined): string {
  if (!o) return '—'
  return OPTION_FR[o] ?? o.replace(/_/g, ' ')
}

export const VERDICT_FR: Record<VerdictKind, { label: string; cls: string }> = {
  mistake: { label: 'erreur', cls: 'badge badge-loss' },
  missed_value: { label: 'manque à gagner', cls: 'badge badge-warn' },
  good: { label: 'bonne décision', cls: 'badge badge-gain' },
  strong: { label: 'très bonne décision', cls: 'badge badge-gain' },
  neutral: { label: 'sans verdict (trop peu de données)', cls: 'badge badge-weak' },
  borderline: { label: 'cas limite', cls: 'badge badge-weak' },
  error: { label: 'non évaluable', cls: 'badge badge-weak' },
}

export function verdictFr(v: string | null | undefined): { label: string; cls: string } {
  return (v && VERDICT_FR[v as VerdictKind]) || { label: v ?? 'non évalué', cls: 'badge badge-weak' }
}

export const VILLAIN_TYPE_FR: Record<VillainType | string, string> = {
  rec: 'récréatif',
  reg: 'régulier (reg)',
  unknown: 'inconnu (traité comme récréatif sous 10 €)',
}

export const SUBLABEL_FR: Record<string, string> = {
  limper: 'limpeur',
  under_bluffer: 'sous-bluffeur',
  maniac: 'maniaque',
  big_baller: 'grosses mises',
  sizing_tell: 'tailles parlantes',
  fast_player: 'joue vite et fort',
  station: 'station (paie tout)',
  nit: 'très serré',
  passive: 'passif',
  non_value_bettor: 'ne mise pas ses bonnes mains',
  bb_overfolder: 'couche trop en BB',
}

/** Nettoie les sous-étiquettes telles que l'API les renvoie (parfois des morceaux de JSON : `["limper"`, ` "station"]`). */
export function cleanSublabels(raw: string[] | string | null | undefined): string[] {
  const parts = Array.isArray(raw) ? raw : raw ? raw.split(',') : []
  return parts.map((s) => s.replace(/[[\]"']/g, '').trim()).filter(Boolean)
}

export function sublabelFr(s: string): string {
  return SUBLABEL_FR[s] ?? s.replace(/_/g, ' ')
}

export const FACING_FR: Record<string, string> = {
  nothing: 'premier à parler',
  limp: 'face à un limp',
  bet: 'face à une mise',
  minraise: 'face à une min-relance',
  raise: 'face à une relance',
  shove: 'face à un tapis',
  donk: 'face à une mise en premier (donk)',
  raise_postflop: 'face à une relance',
  '3bet': 'face à une sur-relance',
  checkraise: 'face à un check-relance',
}

export const STREET_FR: Record<string, string> = { preflop: 'préflop', flop: 'flop', turn: 'turn', river: 'river' }

export const SIZE_BAND_FR: Record<string, string> = {
  '<45': 'mise < 45 % du pot',
  '45–80': 'mise de 45 à 80 % du pot',
  '80–120': 'mise de 80 à 120 % du pot',
  '>120': 'mise > 120 % du pot',
  'all-in': 'à tapis',
}

const POS_FR: Record<string, string> = { SB: 'petite blinde', BB: 'grosse blinde', BTN: 'bouton' }

/** `preflop|2|SB|nothing|8–12|-` → « préflop, tête-à-tête, petite blinde, premier à parler, 8–12 BB ». */
export function nodeKeyFr(key: string): string {
  const [street, players, pos, facing, depth, size] = key.split('|')
  const out: string[] = []
  if (street) out.push(STREET_FR[street] ?? street)
  if (players) out.push(players === '2' ? 'tête-à-tête' : players === '3' ? 'à 3 joueurs' : `${players} joueurs`)
  if (pos) out.push(POS_FR[pos] ?? pos)
  if (facing) out.push(FACING_FR[facing] ?? facing)
  if (depth && depth !== '-' && depth !== 'all') out.push(`${depth}${NBSP}BB`)
  if (size && size !== '-' && !(facing === 'shove' && size === 'all-in')) out.push(SIZE_BAND_FR[size] ?? size)
  return out.join(', ')
}

function pct(x: unknown): string {
  return typeof x === 'number' ? `${fmtNum(x * 100)}${NBSP}%` : '?'
}
function num(x: unknown, d = 1): string {
  return typeof x === 'number' ? fmtNum(x, d) : '?'
}

const META_MARKERS = new Set(['hands', 'effective_label', 'stake', 'memory'])

/** Ne garde que les vraies preuves (un marqueur de jeu + la main où il a été vu), pas les champs aplatis du dict. */
export function realEvidence(list: Evidence[] | null | undefined): Evidence[] {
  return (list ?? []).filter((e) => typeof e.hand_id === 'string' && e.hand_id.length > 0 && !META_MARKERS.has(e.marker))
}

/** Une preuve de typage en français simple. */
export function evidenceFr(e: Evidence): string {
  const d: Record<string, unknown> = e.detail && typeof e.detail === 'object' ? e.detail : {}
  switch (e.marker) {
    case 'btn_open_limp_deep':
      return `limpe au bouton à ${num(d.eff_bb)}${NBSP}BB`
    case 'big_open_or_big_cbet':
      return `${d.kind === 'cbet' ? 'c-bet' : 'ouverture'} à ${pct(d.pct_pot)} du pot${d.repeat ? ' (répété)' : ''}`
    case 'under_bluffer':
      return `ne bluffe pas le river avec rien (${String(d.cards ?? '?')} sur ${String(d.board ?? '?')})`
    case 'maniac':
      return `très agressif : ${pct(d.rate)} sur ${num(d.occasions, 0)} occasions`
    case 'sb_limp_short_often':
      return `limpe souvent en petite blinde à tapis court (${num(d.limps, 0)} fois, jusqu'à ${num(d.depth_bb_max)}${NBSP}BB)`
    case 'sb_limp_only':
      return `ne fait que limper en petite blinde (${num(d.limps, 0)} sur ${num(d.entries, 0)} entrées)`
    case 'donk_big':
      return `mise en premier hors position à ${pct(d.pct_pot)} du pot${d.is_allin ? ' (à tapis)' : ''}`
    case 'station_call_down':
      return `paie jusqu'au bout avec ${String(d.cls === 'nothing' ? 'rien' : d.cls ?? '?')} (${String(d.cards ?? '?')})`
    case 'nit':
      return `très serré (${pct(d.rate)} sur ${num(d.occasions, 0)} occasions)`
    case 'hu_vpip_low':
      return `joue peu de mains en tête-à-tête (${pct(d.vpip)})`
    case 'non_value_bettor':
      return `ne mise pas ses bonnes mains au river (${String(d.cards ?? '?')})`
    case 'bb_overfolder':
      return `couche trop en grosse blinde (${num(d.folds, 0)} folds dans les ${num(d.first_hands, 0)} premières mains)`
    case 'reg_profile':
      return `profil de régulier (tailles d'ouverture régulières)`
    case 'memory':
      return 'déjà rencontré dans des parties précédentes'
    default:
      return e.marker.replace(/_/g, ' ')
  }
}

/** Numéro de main dans la partie, lu dans l'identifiant `…-{idx}-…`. */
export function handIdx(handId: string | null | undefined): string {
  const m = typeof handId === 'string' ? handId.match(/-(\d+)-/) : null
  return m ? m[1]! : '?'
}

export function leakTrend(l: { chips_per_100: number; trend_4w: number | null; prev_n?: number }): { arrow: string; text: string } {
  if (l.trend_4w === null || l.trend_4w === undefined) return { arrow: '→', text: 'pas de tendance' }
  if (!l.prev_n) return { arrow: '→', text: 'pas assez d’historique pour une tendance' }
  const d = l.trend_4w - l.chips_per_100
  if (Math.abs(d) < 10) return { arrow: '→', text: 'stable sur 4 semaines' }
  return d > 0 ? { arrow: '↗', text: 's’améliore sur 4 semaines' } : { arrow: '↘', text: 's’aggrave sur 4 semaines' }
}
