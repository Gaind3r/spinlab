import { DivergingBars } from './charts/DivergingBars'

export interface BarDatum {
  label: string
  value: number
  n?: number
}

/**
 * Barres horizontales pour des écarts signés (vert à droite du zéro, rouge à gauche). Même API qu'avant ;
 * le rendu passe par `charts/DivergingBars` (HTML, libellés qui passent à la ligne, effectif sous la valeur).
 */
export function Bars({ data, unit = 'jetons/partie', title }: { data: BarDatum[]; unit?: string; title: string }) {
  if (data.length === 0) return <p className="muted">Aucune donnée.</p>
  return <DivergingBars data={data} unit={unit} ariaLabel={`${title}, en ${unit}`} caption={`${unit} ; à droite du trait : gain, à gauche : perte.`} />
}
