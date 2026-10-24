/**
 * Outils communs des graphiques SVG maison (aucune bibliothèque) : mesure de largeur, graduations « rondes »,
 * couleurs par rôle. Une seule échelle par graphique ; les textes restent en couleur de texte.
 */
import { useLayoutEffect, useRef, useState, type RefObject } from 'react'

/** Couleurs par rôle (mêmes valeurs que les jetons de styles.css ; validées sur la surface sombre). */
export const SERIES = ['var(--s1)', 'var(--s2)', 'var(--s3)'] as const
export const POS = 'var(--pos)'
export const NEG = 'var(--neg)'
export const ACCENT = 'var(--accent)'

/** Largeur réelle du conteneur (ResizeObserver), pour dessiner le SVG à la bonne taille. */
export function useWidth<T extends HTMLElement>(fallback = 600): [RefObject<T>, number] {
  const ref = useRef<T>(null)
  const [w, setW] = useState(fallback)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const apply = (px: number) => setW(Math.max(120, Math.floor(px)))
    apply(el.clientWidth || fallback)
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver((entries) => {
      const e = entries[0]
      if (e) apply(e.contentRect.width)
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [fallback])
  return [ref, w]
}

/** Graduations rondes (1, 2, 2,5, 5 × 10ⁿ) couvrant [lo ; hi]. */
export function niceTicks(lo: number, hi: number, count = 4): number[] {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return [0]
  if (lo === hi) {
    const pad = Math.abs(lo) || 1
    lo -= pad
    hi += pad
  }
  const span = hi - lo
  const raw = span / Math.max(1, count)
  const mag = Math.pow(10, Math.floor(Math.log10(raw)))
  const norm = raw / mag
  const step = (norm >= 5 ? 10 : norm >= 2.5 ? 5 : norm >= 2 ? 2.5 : norm >= 1 ? 2 : 1) * mag
  const start = Math.ceil(lo / step) * step
  const out: number[] = []
  for (let v = start; v <= hi + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : Number(v.toFixed(10)))
  return out
}

/** Étendue [min ; max] d'une liste avec des trous, en incluant éventuellement des valeurs imposées (0, repères). */
export function extent(lists: (number | null | undefined)[][], include: number[] = []): [number, number] {
  let lo = Infinity
  let hi = -Infinity
  for (const l of lists) for (const v of l) if (v !== null && v !== undefined && Number.isFinite(v)) (lo = Math.min(lo, v)), (hi = Math.max(hi, v))
  for (const v of include) (lo = Math.min(lo, v)), (hi = Math.max(hi, v))
  if (lo === Infinity) return [0, 1]
  if (lo === hi) return [lo - 1, hi + 1]
  return [lo, hi]
}

/** Chemin SVG d'une barre à bout arrondi (4 px côté données, carré à la base). */
export function barPath(x: number, y: number, w: number, h: number, r: number, up: boolean): string {
  const rr = Math.min(r, w / 2, Math.abs(h))
  if (h <= 0) return ''
  if (up) {
    // y = sommet, base en y + h
    return `M${x},${y + h} V${y + rr} Q${x},${y} ${x + rr},${y} H${x + w - rr} Q${x + w},${y} ${x + w},${y + rr} V${y + h} Z`
  }
  // barre vers le bas : y = base, bout arrondi en y + h
  return `M${x},${y} V${y + h - rr} Q${x},${y + h} ${x + rr},${y + h} H${x + w - rr} Q${x + w},${y + h} ${x + w},${y + h - rr} V${y} Z`
}

/** Indices régulièrement espacés pour les étiquettes d'abscisse (≈ `max` étiquettes). */
export function pickIndices(n: number, max: number): number[] {
  if (n <= max) return Array.from({ length: n }, (_, i) => i)
  const step = (n - 1) / (max - 1)
  const out = new Set<number>()
  for (let k = 0; k < max; k++) out.add(Math.round(k * step))
  return [...out]
}

/** Position d'une info-bulle qui reste dans le cadre (bascule à gauche près du bord droit). */
export function tipStyle(px: number, py: number, width: number, tipW = 180): { left: number; top: number } {
  const left = px + 14 + tipW > width ? Math.max(0, px - tipW - 14) : px + 14
  return { left, top: Math.max(0, py - 10) }
}
