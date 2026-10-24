/**
 * Lecture image par image d'une main : index courant, lecture automatique (≈ 350 ms par action, pause plus longue
 * quand une rue tombe), vitesse mémorisée dans le navigateur. Purement visuel : rien n'est décidé ici.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import type { TableFrame } from '../../tableTypes'

const SPEED_KEY = 'spinlab.table.speed'
export const SPEEDS: { value: number; label: string }[] = [
  { value: 0.5, label: 'lent' },
  { value: 1, label: 'normal' },
  { value: 2, label: 'rapide' },
]
const STEP_MS = 350
const STREET_MS = 800

export function loadSpeed(): number {
  try {
    const v = Number(localStorage.getItem(SPEED_KEY))
    return SPEEDS.some((s) => s.value === v) ? v : 1
  } catch {
    return 1
  }
}
function saveSpeed(v: number) {
  try {
    localStorage.setItem(SPEED_KEY, String(v))
  } catch {
    /* stockage indisponible : la vitesse ne survit pas au rechargement */
  }
}

export interface Timeline {
  index: number
  frame: TableFrame
  end: number
  atEnd: boolean
  playing: boolean
  speed: number
  setIndex: (i: number) => void
  setPlaying: (p: boolean) => void
  toggle: () => void
  next: () => void
  prev: () => void
  skipToEnd: () => void
  setSpeed: (v: number) => void
}

/**
 * `start` : image de départ ; `autoplay` : lecture dès le montage ; `stopAt(i)` : la lecture s'arrête sur cette image
 * (décision du héros en pré-décision) ; `blockAt(i)` : avancer manuellement au-delà est interdit (réponse attendue).
 */
export function useTimeline(frames: TableFrame[], opts: { start?: number; autoplay?: boolean; stopAt?: (i: number) => boolean; speedBoost?: number } = {}): Timeline {
  const end = Math.max(0, frames.length - 1)
  const [index, setIndexRaw] = useState(() => Math.min(end, Math.max(0, opts.start ?? 0)))
  const [playing, setPlaying] = useState(!!opts.autoplay)
  const [speed, setSpeedState] = useState(loadSpeed)
  const boost = opts.speedBoost ?? 1

  const setIndex = useCallback((i: number) => setIndexRaw(Math.min(end, Math.max(0, i))), [end])

  useEffect(() => {
    if (!playing) return
    if (index >= end) {
      setPlaying(false)
      return
    }
    const cur = frames[index]
    const nxt = frames[index + 1]
    const delay = ((nxt && cur && nxt.street !== cur.street) || (nxt && nxt.reveal) ? STREET_MS : STEP_MS) / (speed * boost)
    const t = setTimeout(() => {
      const ni = Math.min(end, index + 1)
      setIndexRaw(ni)
      if (ni >= end || opts.stopAt?.(ni)) setPlaying(false)
    }, delay)
    return () => clearTimeout(t)
  }, [playing, index, end, frames, speed, boost, opts])

  const setSpeed = useCallback((v: number) => {
    setSpeedState(v)
    saveSpeed(v)
  }, [])

  return useMemo<Timeline>(
    () => ({
      index,
      frame: frames[Math.min(index, end)]!,
      end,
      atEnd: index >= end,
      playing,
      speed,
      setIndex,
      setPlaying,
      toggle: () => setPlaying((p) => !p),
      next: () => setIndexRaw((i) => Math.min(end, i + 1)),
      prev: () => setIndexRaw((i) => Math.max(0, i - 1)),
      skipToEnd: () => {
        setPlaying(false)
        setIndexRaw(end)
      },
      setSpeed,
    }),
    [index, frames, end, playing, speed, setIndex, setSpeed],
  )
}
