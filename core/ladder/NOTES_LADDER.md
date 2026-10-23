# NOTES — `core/ladder/` (paliers, simulateur V10, variance, Overdrive) — 23/10/2026

Format du `NOTES.md` racine : **fait / décisions / écarts chiffrés / reste**. Périmètre touché : `core/ladder/`,
`config/ladder.yaml` (compléments seulement), `knowledge/overdrive.yaml` (créé), `tests/test_v10_ladder.py`.

## Fait

- `simulator.py` : Monte Carlo vectorisé numpy (graine fixée, tirages par blocs de 256 parties) ; 4 000 trajectoires ×
  8 000 parties en ≈ 2,3 s. Modèle paramétrique (P(win) = (500 + CEV)/1500 bornée, multiplicateur tiré dans la table
  officielle datée `knowledge/stakes.yaml` version `current`, partage 80/12/8 seulement ≥ x100, P(2e) = P(3e) =
  (1 − P(win))/2, modes `places` / `winner` / `pool`, règle de descente/remontée, faillite = bankroll < cave de la plus
  petite limite) et variante
  **bootstrap** (`results_eur`, résultats € réels rééchantillonnés, mis à l'échelle de la cave jouée). `v10_checks()`
  relit les cibles V10 depuis `config/ladder.yaml` pour `spinlab validate`. `summary_lines()` : phrases prêtes (sans IA).
- `ladder.py` : lecture de `config/ladder.yaml`, `step_for`, `current_step`, `evaluate_criteria`, `move_down_status`,
  `tables_warnings`, `progress_report` (dict prêt pour l'API : palier courant / suivant, critères fait / reste avec la
  fourchette 95 % du CEV, descente, avertissements, échelle complète avec statuts, repères de variance, défauts du
  simulateur, textes). Fonctions pures, aucun accès à la base.
- `variance.py` : `ci_half_width`, `games_to_distinguish`, `evroi`, `eur_per_cev_point`, `cev_to_eur_per_game`, `landmarks`.
- `overdrive.py` + `knowledge/overdrive.yaml` (version 1, date 2026-10-01, source « page Winamax Overdrive
  [OFFICIEL + CALCUL] ») : `miles_for`, `status_for`, `cashback_rate`, `games_per_unlock`, `boost_factor`, `plan`, `example`.
- `tests/test_v10_ladder.py` : 18 tests, ≈ 11 s au total (aucun marqué `slow`).

## Chiffres obtenus

**V10** (graine 7, 4 000 × 8 000, table officielle 2 € appliquée aux deux limites) — toutes les cibles dans la tolérance
**sans aucun réglage** du modèle tel que spécifié :

| Cible | Obtenu | Spec | Tolérance |
|---|---|---|---|
| CEV +81 P(objectif 375 € avant 8 000) | **98,9 %** | ≈ 99 % | ±3 pts |
| CEV +81 médiane des parties jusqu'à l'objectif | **1 792** | ≈ 1 820 | ±15 % |
| CEV +81 quartiles 25–75 % | **1 121 – 2 728** | 1 160 – 2 830 | ±15 % |
| CEV +81 P(retour à 1 € au moins une fois) | **29,0 %** | ≈ 31 % | ±3 pts |
| CEV +62 P(objectif avant 8 000) | **72,5 %** | ≈ 72 % | ±3 pts |
| CEV +62 médiane | **2 760** | ≈ 2 880 | ±15 % |
| CEV +62 P(faillite) | **10,4 %** | ≈ 9,5 % | ±3 pts |

Stabilité selon la graine (1, 2, 3, 11) : P(objectif) 98,7–99,2 % / 71,4–72,6 % ; médianes 1 777–1 785 / 2 739–2 796 ;
retour à 1 € 28,3–29,3 % ; faillite 10,2–11,1 %. Les écarts résiduels à la spec (médianes ≈ −2 % et −4 %, retour à 1 €
−2 pts, faillite +1 pt) sont tous inférieurs à la moitié de la tolérance.

Variantes essayées (2 000 trajectoires, graine 7), pour situer le simulateur de référence des bilans :

| Hypothèse | +81 : P / médiane / 25–75 % / retour 1 € | +62 : P / médiane / faillite |
|---|---|---|
| spec (`places`, 80/12/8 dès x100) | 99,0 % / 1 811 / 1 132–2 757 / 30,2 % | 73,3 % / 2 762 / 9,2 % |
| `pool` : tout le pool au vainqueur (bilan 8) | 98,7 % / **1 820** / 1 145–2 844 / **31,3 %** | 71,6 % / 2 800 / 10,4 % |
| `winner` : 80 % au vainqueur, places à 0 | 98,7 % / 1 858 / 1 154–2 882 / 31,3 % | 70,3 % / 2 802 / 10,4 % |
| remontée à 2 € dès 100 € (sans hystérésis) | 99,1 % / 1 752 / 1 109–2 648 / 30,2 % | 74,2 % / 2 652 / 11,6 % |
| P(victoire) non bornée | identique à la spec (p < 1 à ces CEV) | identique |

Le mode `pool` (celui du bilan 8, d'où viennent +81 et +62) retombe presque exactement sur les chiffres de la spec
(médiane 1 820, retour à 1 € 31,3 %) ; le modèle demandé (`places`) reste dans la tolérance partout. On **garde `places`
par défaut** (c'est le mode de paiement de référence de 6.2 et de l'énoncé) et on expose `payout_mode="pool" | "winner"`
pour reproduire les bilans. L'hystérésis de remontée (150 €) est conservée : la spec la demande explicitement.

**Overdrive**, exemple de l'annexe A : 1 000 parties/mois à 2 € → rake 140,00 € → 280 Miles de base → **Bronze**
(×1,25 → 350 Miles) → **4,67 €** de bonus (≈ 4,7) ; **9,33 €** avec Boost +100 % (≈ 9,3). Cashbacks recalculés depuis
les barèmes : Chrome 1,67 %, Aluminium 2,50 %, Bronze 3,33 %, Silver 4,29 %, Gold 5,56 %, Platinum 6,67 % — écart ≤ 0,1
point avec les ≈ 1,7 / 3,3 / 4,3 / 5,6 de la spec (tolérance ±0,3). Parties par déblocage de 24 h à 2 € : Chrome 42,9,
Aluminium 142,9, Bronze 214,3, Silver 333, Gold 643, Platinum 1 071 (la spec cite « ≈ 43–215 » = Chrome → Bronze).

**Variance** : ±26,7 / ±18,8 / ±15,4 / ±8,4 à 1 000 / 2 000 / 3 000 / 10 000 parties (σ = 430) ;
`games_to_distinguish(10)` = 7 104 ; EVROI +0,44 / +2,30 / +4,16 / +7,88 % pour +40 / +50 / +60 / +80 ;
1 point de CEV = 0,0037 / 0,0093 / 0,0186 € à 2 / 5 / 10 €.

## Décisions

1. **Table unique** : la table 2 € est appliquée aux deux limites (1 € et 2 €), comme dans `core/luck` (détail fin des
   tables 1 / 5 / 10 € non publié, même moyenne 2,79). La version de table est celle de `load_stakes()` (`current`) ;
   l'étiquette datée est renvoyée dans `params.table`.
2. **Ordre des opérations** : la règle de limite est appliquée **après** chaque partie sur les trajectoires encore en
   cours ; la partie suivante se joue à la nouvelle limite. L'objectif et la faillite sont testés avant la règle de
   limite (une trajectoire ≥ 375 € s'arrête, une trajectoire < 1 € est en faillite même si elle était à 2 €).
3. **Faillite** = bankroll < une cave de la plus petite limite (1 €), paramètre `bust_below_eur` exposé. Une trajectoire
   à 2 € qui tombe entre 1 et 2 € descend à 1 € (elle est sous 100 €) et continue.
4. **Mode de paiement** `payout_mode` : `places` par défaut (P(2e) = P(3e) = (1 − P(win))/2, 80/12/8 dès x100),
   `winner` (80 % au vainqueur dès x100, places à 0), `pool` (tout le pool au vainqueur, bilan 8) ; `ev_eur_per_game`
   suit le même mode (points morts 38,0 / 40,7 / 37,6 : V7).
5. **CEV identique aux deux limites** sauf `cev_by_stake={cave: CEV}` ; les tirages (victoire, multiplicateur, place)
   sont les mêmes variables uniformes quelle que soit la limite, ce qui rend les comparaisons entre hypothèses moins
   bruitées à graine égale.
6. **Limite de repli** par défaut lue dans `config/ladder.yaml` (palier dont la cave = `start_stake` → `move_down.stake`),
   sinon la moitié de la cave ; paramètre `down_stake` pour forcer.
7. **Bootstrap** : `results_eur` sont des résultats nets € par partie à la cave `results_stake` (défaut `start_stake`) ;
   ils sont multipliés par `cave jouée / results_stake` quand la trajectoire change de limite (hypothèse : même jeu aux
   deux limites, comme le modèle paramétrique). Test : un échantillon de 100 000 parties tiré du modèle redonne le
   paramétrique à ≤ 3 points (sur 20 000 parties, l'écart atteignait 3,2 points : c'est le bruit de la dérive de
   l'échantillon, ±0,02 €/partie, pas un défaut du simulateur).
8. **`config/ladder.yaml` complété, rien contredit** : `reference_tables: 2`, `tables_warning_min_games: 5`,
   `tables_min: 3` au palier 4 (« 5 € à 3 puis 4 tables »), `simulator.down_stake`, `seed`, `bust_rule`, cibles V10 et
   tolérances (`v10_targets`, `v10_tolerance`, source section 8). **Un seul ajout de règle** : le palier 3 (5 € à 2 tables)
   n'avait aucun critère pour passer à 3–4 tables (la spec ne le dit pas) ; on lui donne celui des paliers 1–2
   (1 000 parties, CEV corrigé ≥ +55, 0 infraction R1), réglable (`criterion: {}` pour ne garder que la bankroll).
9. **Palier courant** : cave + nombre de tables → palier dont `tables_min`/`tables` est le plus grand ≤ tables jouées
   (2 € à 4 tables → palier 2 avec avertissement « 4 tables jouées : le palier prévoit 3 tables au plus ») ; cave égale à
   la limite de repli d'un palier (1 €) → mode `descente` de ce palier (`action` : rester / remonter) ; cave hors échelle
   (0,50 €) → `current = None`, premier palier en `next`. En mode `descente`, `ready_for_next` est toujours False.
10. **Critères** : les parties comptées sont celles de `stats_by_stake[cave du palier]`, c'est-à-dire la fenêtre
   courante à cette cave (le pipeline d'adaptation remet la fenêtre à zéro au changement de limite, V12) — en descente
   à 1 €, les parties à 1 € ne comptent pas pour « 1 000 parties à 2 € ». Le critère CEV n'est `done` que si le nombre de
   parties requis est atteint. `cev` brut est accepté à défaut de `cev_corrected` et signalé (`corrected: False`).
   La bankroll requise par le prochain palier et la date cible (informative) sont ajoutées aux critères.
11. **Avertissement multi-tables** : texte exactement « CEV à N tables inférieur de X à 2 tables (n = …) », émis pour
    chaque N > 2 dont le CEV est plus bas que la référence, si n ≥ `tables_warning_min_games` (5) ; clés `3`, `4` ou
    `"3-4"` acceptées (bilan 9 : « CEV à 3–4 tables inférieur de 127 à 2 tables (n = 7) »). Le `n` de la référence est
    dans le dict (`reference_games`), pas dans le texte, pour coller au gabarit de la spec.
12. **Overdrive** : statut déterminé par les Miles **de base** (2/€ de rake) ; le multiplicateur de statut s'applique aux
    Miles crédités ; bonus = Miles × prix / coût (fractionnaire : 4,67 €, la spec dit ≈ 4,7). Boost : +25 % par déblocage
    consécutif (toutes les 24 h) plafonné à +100 %, modélisé comme un facteur sur les Miles ; « Boost permanent » = ×2.
    `plan()` signale `boost_sustainable` = le volume permet ≥ 1 déblocage par 24 h — à 2 €, ce n'est jamais le cas à
    volume humain (1 déblocage tous les 6,4 jours à 1 000 parties/mois) : `bonus_eur_month_expected` reste le non boosté,
    le boosté est donné à titre indicatif. « 48 h cumulées max » est stocké (`boost.max_cumulated_hours`) mais n'entre
    pas dans le calcul (interprétation incertaine, sans effet sur les montants mensuels).
13. **σ par défaut** lu dans `config/ladder.yaml` (`cev_sigma_default: 430`) ; `eur_per_cev_point` utilise le rake de la
    cave depuis `stakes.yaml` (0,92 à 0,25/0,50 €, 0,93 ailleurs).

## Écarts chiffrés

- `ci_half_width(10 000, 430)` = **8,4** et non 9 : avec σ = 430, 1,96 × 430/100 = 8,43 ; le ±9 de la spec correspond à
  σ ≥ 445 (haut de la fourchette 400–460). Test à ±1.
- V10 : aucun écart hors tolérance (voir tableau) ; écarts maximaux −4 % sur la médiane à +62, −2 pts sur le retour à 1 €.
- Overdrive : « ≈ 43–215 parties par déblocage selon le statut » n'est vrai que de Chrome à Bronze ; Silver/Gold/Platinum
  demandent 333 / 643 / 1 071 parties à 2 € (chiffres exposés dans `plan()["games_per_unlock_by_status"]`).

## Reste

- Brancher `v10_checks()` dans `core/validate.py` (hors périmètre de ce lot) et `progress_report` / `simulate` /
  `plan` dans l'API et l'écran « Progression et paliers » (M7).
- Une table de multiplicateurs par cave (1 €, 5 €, 10 €) dès que Winamax publie le détail : ajouter les clés dans
  `stakes.yaml`, le simulateur les prendra via `distribution(stake)` (aujourd'hui `_payout_arrays` est construit sur la
  table de la cave de départ, identique pour toutes les caves).
