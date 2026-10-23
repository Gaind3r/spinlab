/**
 * Lexique du jargon (annexe B du cahier des charges). Textes statiques, affichés au survol par `<Term k="…">`.
 * Les clés sont celles utilisées dans le code ; `label` est le mot tel qu'il s'écrit à l'écran.
 */
export interface Entree {
  label: string
  def: string
}

export const LEXIQUE = {
  CEV: { label: 'CEV', def: 'Jetons gagnés par partie, chance des tapis retirée.' },
  corrigé: { label: 'corrigé', def: 'CEV moins la chance des cartes reçues.' },
  BB: { label: 'BB', def: 'Grosse blinde.' },
  cave: { label: 'cave', def: 'Prix d’une partie.' },
  reg: { label: 'reg', def: 'Joueur régulier.' },
  récréatif: { label: 'récréatif', def: 'Joueur occasionnel.' },
  limp: { label: 'limp', def: 'Payer la blinde sans relancer.' },
  iso: { label: 'iso', def: 'Relancer un limp.' },
  'c-bet': { label: 'c-bet', def: 'Mise de continuation.' },
  Nash: { label: 'Nash', def: 'Équilibre tapis/jeter.' },
  'fold equity': { label: 'fold equity', def: 'Probabilité que l’adversaire jette.' },
  range: { label: 'range', def: 'Ensemble de mains possibles.' },
  'tapis effectif': { label: 'tapis effectif', def: 'Plus petit des tapis en jeu.' },
  SPR: { label: 'SPR', def: 'Tapis restant ÷ pot.' },
  MDF: { label: 'MDF', def: 'Fréquence de défense minimale.' },
  cooler: { label: 'cooler', def: 'Deux très fortes mains l’une contre l’autre.' },
  occasion: { label: 'occasion', def: 'Situation où une stat pouvait se produire.' },
  Wilson: { label: 'Wilson', def: 'Intervalle de confiance d’une proportion.' },
  rakeback: { label: 'rakeback', def: 'Part de la commission rendue.' },
  RTA: { label: 'RTA', def: 'Aide en temps réel, interdite.' },
  // Termes d'affichage propres à SpinLab (pas dans l'annexe B, mais utilisés par les écrans).
  'point mort': { label: 'point mort', def: 'CEV à partir duquel on gagne de l’argent après la commission (≈ +38 jetons/partie).' },
  tapis: { label: 'tapis', def: 'Être « à tapis » : avoir misé tous ses jetons.' },
  équité: { label: 'équité', def: 'Part du pot qu’une main gagne en moyenne si toutes les cartes sont distribuées.' },
  mérité: { label: 'mérité', def: 'Euros qu’aurait rapportés le niveau de jeu mesuré (CEV) avec une chance moyenne.' },
  multiplicateur: { label: 'multiplicateur', def: 'Dotation de la partie divisée par la cave (x2 = 4 € à 2 €).' },
  abattage: { label: 'abattage', def: 'Moment où les joueurs restants montrent leurs cartes.' },
  σ: { label: 'σ', def: 'Écart-type : dispersion d’une partie à l’autre (≈ 400–460 jetons pour le CEV).' },
} as const satisfies Record<string, Entree>

export type TermKey = keyof typeof LEXIQUE
