/**
 * Routes « table » de l'API locale : état d'une main avant une action, item d'entraînement avec sa table,
 * séance d'entraînement typée avec `table`. Même style que `api.ts` (un seul `call()`, `ApiError` avec le `detail`).
 */
import { ApiError, type TrainerItem, type TrainerSession } from './api'
import type { TableState } from './tableTypes'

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

/** Item d'entraînement tel que servi depuis l'ajout de la table (`table` null pour les drills population). */
export type TrainerItemT = TrainerItem & { table?: TableState | null }
export type TrainerSessionT = Omit<TrainerSession, 'items' | 'batches'> & {
  items: TrainerItemT[]
  batches?: (NonNullable<TrainerSession['batches']>[number] & { items: TrainerItemT[] })[]
}

/** La table d'un item, ou null (drill population, ancien item sans table). */
export function itemTable(item: TrainerItem | TrainerItemT): TableState | null {
  const t = (item as TrainerItemT).table
  return t && Array.isArray(t.seats) && t.seats.length > 0 ? t : null
}

export const apiTable = {
  /** État juste avant l'action d'indice `ord` ; sans `ord` : état final (cartes montrées comprises). */
  handState: (handId: string, ord?: number | null) =>
    call<TableState>(`/api/hands/${encodeURIComponent(handId)}/state${ord === undefined || ord === null ? '' : `?ord=${ord}`}`),
  trainerItem: (id: number) => call<TrainerItemT>(`/api/trainer/items/${id}`),
  trainerSession: (p: { n?: number; mode?: string; category?: string; seed?: number; solid?: number } = {}) => {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(p)) if (v !== undefined && v !== null && v !== '') q.set(k, String(v))
    const s = q.toString()
    return call<TrainerSessionT>(`/api/trainer/session${s ? `?${s}` : ''}`)
  },
}
