import { Link } from 'react-router-dom'
import { Placeholder } from '../components/ui'

/* Écrans de la section 7 non encore servis par l'API : un gabarit par écran, texte tiré du cahier des charges. */

export function Entraineur() {
  return (
    <Placeholder
      title="Entraîneur"
      what="Drills préflop (grilles tête-à-tête et bouton à 3, calls, iso, transitions de niveau, tapis inégaux) et drills sur mes propres erreurs, avec répétition espacée (1, 3, 7, 14, 30 jours ; échec → 1)."
      items={[
        'Entrelacement obligatoire dès qu’un spot est acquis ; mode pression (2–4 spots simultanés, 8 s).',
        'Mode RNG pour les nœuds mixtes ; drills population (« face à ta mise ⅓ pot au flop, la population jette : 25 / 40 / 55 % ? »).',
        'Score en EV perdue, jamais en « bonnes réponses » seules ; 50–100 mains/jour, séances de 15 min ≈ 30 décisions.',
        'Tableau de transfert : drill vs vraies mains.',
      ]}
    />
  )
}

export function Progression() {
  return (
    <Placeholder
      title="Progression et paliers"
      what="Les paliers de montée (2 € à 2 tables → 2 € à 3 tables → 5 € → 10 €) avec leurs critères chiffrés : CEV corrigé ≥ +55 sur 1 000 parties, 0 infraction au garde-fou R1, règles de retour."
      items={[
        'Simulateur Monte Carlo : P(gagner) à partir du CEV, table officielle des multiplicateurs, règle de retour ; variante bootstrap.',
        'Avertissement « CEV à N tables inférieur de X à 2 tables (n = …) ».',
        'CEV glissant avec sa fourchette à 95 % et les repères d’échantillon.',
      ]}
    />
  )
}

export function Seance() {
  return (
    <Placeholder
      title="Coach de séance"
      what="Avant la séance : échauffement de 2–3 min (thème, dernières fuites corrigées, 10 questions de rappel, respiration, téléphone) et carte « injection de logique ». Pendant : chrono de bloc 60–90 min avec pause forcée et bouton « tilt » (arrêt, pause 10 min) — sans rien lire du jeu. Après : cool-down (mental hand history, note A/B/C)."
      items={[
        'Détection des infractions R8 et des signaux de tilt après import, objectifs de process du jour.',
        'Planificateur Overdrive / Challenge (bonus par 24 h, Miles, Challenge Expresso).',
      ]}
    />
  )
}

export function Hebdo() {
  return (
    <Placeholder
      title="Coach hebdomadaire"
      what="Rapport automatique de la semaine : fuites classées, transfert du thème précédent, audit de range, dérives de population, palier."
      items={[
        'Journal « hypothèse → drill → relance du filtre » ; vue inchworm.',
        'Export d’un pack de mains (texte + explications) pour un Discord ou un coach humain.',
      ]}
    />
  )
}

export function Regs() {
  return (
    <Placeholder
      title="Vu par les regs"
      what="Exactement les stats du HUD Winamax calculées sur le joueur, 60 jours glissants, avec le commentaire « ce qu’un reg en déduit »."
      items={[
        'À 3 joueurs : BVTP (VPIP volontaire depuis le bouton), PFR, LSB (complète la SB sans relancer après fold du bouton), MAINS.',
        'Tête-à-tête : BTPR (relance préflop depuis le bouton), C-BET, BBFR (BB couchée face à une relance du bouton), MAINS.',
      ]}
    />
  )
}

export function Introuvable() {
  return (
    <div className="page">
      <h1>Page introuvable</h1>
      <p>
        Retour au <Link to="/">tableau de bord</Link>.
      </p>
    </div>
  )
}
