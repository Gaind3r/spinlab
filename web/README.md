# SpinLab — interface web

Interface locale de SpinLab : React 18 + Vite + TypeScript, CSS maison (pas de framework de composants, pas de
bibliothèque de graphiques), thème sombre unique, aucune IA à l'exécution. Elle ne fait qu'afficher ce que l'API
FastAPI (`api/`) calcule.

## Lancer

```bash
# depuis la racine du dépôt
make install-web          # = cd web && npm install (Node 22)
make dev                  # API sur http://127.0.0.1:8765 + web sur http://127.0.0.1:5173
```

Ou séparément : `make api` dans un terminal, `cd web && npm run dev` dans un autre. En développement comme en
`npm run preview`, Vite relaie `/api/*` vers `127.0.0.1:8765` : le navigateur ne parle qu'à un seul hôte.

```bash
npm run build             # vérification TypeScript stricte + bundle dans web/dist/
npm run preview           # sert web/dist/ sur le port 5173 (avec le relais /api)
npm run typecheck         # TypeScript seul
```

## Écrans

| Route | Écran | État |
|---|---|---|
| `/` | Tableau de bord : état de la base, thème de la semaine, dérive de population, import (dossier ou zip), raccourcis | servi |
| `/bilan` | Bilan : niveau de jeu chance retirée, résultat, victoires/tapis, zones et positions, fuites, erreurs classées, audit de range | servi (règles, tilt, CEV glissant réservés) |
| `/parties`, `/parties/:id` | Liste des parties, puis liste des mains d'une partie | servi |
| `/main/:handId` | Replayer pas à pas, explication à chaque décision (verdict, EV, adversaire, garde-fou), mode pré-décision, chance des tapis | servi |
| `/fuites` | Mes fuites, mes forces : thème de la semaine, coûts / gains par famille, manques, audit de range | servi |
| `/a-propos` | Limites, ce que le logiciel ne remplace pas, attribution RangeMyHand | servi |
| `/entraineur` | Entraîneur : séance normale ou pression, cartes, tapis, RNG, EV perdue, table d'EV, source ; onglets Cursus et Transfert | servi |
| `/progression` | Paliers, bankroll, critères, simulateur Monte Carlo, Overdrive, repères de variance | servi |
| `/seance` | Coach de séance : objectifs, échauffement, carte de logique, chrono de bloc + Tilt, cool-down, séances R8, détecteurs de tilt | servi |
| `/hebdo` | Rapport de la semaine, ce qui a changé, inchworm, questions, journal, export d'un pack de mains | servi |
| `/regs` | Les stats du HUD Winamax calculées sur toi, définitions au survol, ce qu'un reg en déduit | servi |

## Clavier dans le replayer

`←` `→` étape précédente / suivante · `Home` `End` · `N` prochaine décision du héros · en mode pré-décision :
`F` jeter, `C` checker ou payer, `R` relancer ou miser, `A` tapis, `Échap` passer.

Dans l'entraîneur : `F` jeter, `C` checker / payer, `R` relancer / miser, `A` tapis, `L` limper, `1`…`9` n-ième option
(drills population), `Entrée` question suivante, `Échap` passer.

## Identité graphique

Thème sombre unique « salle de poker » : fond neutre sombre, surfaces un peu plus claires, accent ambre pour les
actions et le repère principal, vert tapis réservé à la table de l'entraîneur / du replayer et aux gains. Tous les
jetons de design sont sur `:root` dans `src/styles.css` (`--bg`, `--surface`, `--surface-2`, `--border`, `--text`,
`--text-2`, `--muted`, `--accent`, `--accent-2`, `--good`, `--warn`, `--bad`, `--felt`, `--felt-edge`, `--chip`,
`--radius`, `--radius-sm`, `--font`, `--mono`, plus les couleurs de séries `--s1/--s2/--s3` et de statuts
`--st-*`) ; tout le reste s'y réfère.

Principes de lisibilité : un titre par page, un chiffre héros par section, deux à trois tuiles par rangée, grille de
8 px, au plus deux phrases visibles par bloc (le reste derrière « Voir le détail »), effectif et intervalle en petit et
gris sous le chiffre, listes longues coupées à 5–8 éléments puis « Voir plus », tables à défilement horizontal
encapsulé, nombres alignés à droite en chasse fixe.

## Graphiques (`src/components/charts/`, SVG maison, aucune bibliothèque)

- `LineChart` : courbes (2 px) avec bande optionnelle (±1,96 σ/√n), repères horizontaux, étiquette de fin de série,
  réticule + info-bulle au survol (← → au clavier), légende dès deux séries.
- `BarChart` : colonnes ≤ 24 px arrondies côté données, 2 px d'espace, polarité gain / perte ou une seule couleur,
  info-bulle par barre, étiquettes directes sélectives.
- `DivergingBars` : barres horizontales divergentes en HTML (zéro au centre, libellés qui passent à la ligne, n sous
  la valeur) ; `Bars.tsx` en est un alias à l'ancienne API.
- `Sparkline`, `StackBar` (barre de probabilité empilée).
- Couleurs par rôle : série principale `#3987e5`, seconde `#d95926`, troisième `#199e70` (validées sur la surface
  sombre avec le validateur de palette) ; polarité vert `#0ca30c` / rouge `#e66767` ; statuts fixes avec icône +
  libellé (`Status`). Le texte des graphiques reste en couleur de texte. Une seule échelle par graphique.
- Données : `GET /api/bilan/series?since&until&stake&window&method` (par partie, par jour, par semaine,
  multiplicateurs) ; `GET /api/leaks?limit=` renvoie `others` (agrégat du reste) et `total_families`.

## Repères dans le code

- `src/api.ts` : client typé et types de toutes les routes (dont `bilanSeries`, `leaks({ limit })`).
- `src/format.ts` : nombres à la française, BB (jetons), fourchettes, dates en heure de Paris, Wilson, `fmtWeek`,
  `fmtDayKey`, `fmtCompact`, `parisDaysAgo`.
- `src/lexique.ts` : définitions du jargon (annexe B) affichées au survol par `<Term k="…">`.
- `src/decisionText.ts` : libellés français des options, verdicts, étiquettes d'adversaire, preuves, nœuds.
- `src/preDecision.ts` : touches → options, EV perdue, compteur de séance (`sessionStorage`).
- `src/trainerText.ts` : libellés de l'entraîneur, touches → options, tirage RNG, résumé de séance (EV perdue, note A–D).
- `src/components/` : `ui.tsx` (Tile, Tiles, Kpi, StatN, Delta, Badge, Pct, BB, Term, Hint, Section, Fold, MoreRow /
  `usePaged`, Status, Gauge, Compare, Seg, Progress…), `Cards.tsx` (Card, Board, HandCards, 4 couleurs),
  `charts/` (voir ci-dessus), `Bars.tsx`, `DecisionPanel.tsx`, `Layout.tsx`, `table/` (table de poker de
  l'entraîneur et du replayer, avec `table.css`).
- `src/pages/` : un fichier par écran ; `AVenir.tsx` ne garde que la page introuvable ; `Filters.tsx` les filtres
  d'URL (`FilterBar`, `PeriodFields` avec préréglages 7 / 30 / 60 / 90 jours, `StakeField`).
- `NOTES_WEB.md` : décisions prises, points ouverts et bugs API constatés.

Règle d'affichage : montants en BB avec les jetons entre parenthèses, chaque pourcentage avec son effectif et son
intervalle, chaque CEV avec sa fourchette à 95 % et sa méthode, chaque verdict avec son hypothèse d'adversaire.
