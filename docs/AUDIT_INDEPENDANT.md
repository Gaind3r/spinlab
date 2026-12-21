# Audit indépendant du moteur de décision SpinLab (octobre 2026)

Audit réalisé par un agent indépendant de l'auteur du logiciel, à partir du brief `docs/PROMPT_AUDIT_INDEPENDANT.md`.
Données : 890 Expresso (14 678 mains, 24 357 décisions) importés le 25/10/2026. Toutes les commandes sont rejouables (§6).

## 1. Synthèse (une page)

**Ce que l'audit a établi.**
- Les **références exactes** du moteur sont justes : grille Nash tête-à-tête recalculée indépendamment (identique à 0,5
  point), grille bouton RangeMyHand relue dans le fichier source (exacte), grilles R3, intervalle de Wilson, rétrécissement,
  équités (écart 0 avec une énumération eval7 directe). 150 exercices de grille tirés au hasard : 150/150 identiques à un
  recalcul indépendant ; 20 quiz de population : 20/20 exacts.
- **Huit causes racines d'erreurs systématiques** ont été trouvées en relisant le code et en auditant la distribution des
  24 357 décisions, puis corrigées avec un test de non-régression chacune (§4). Deux étaient graves pour l'apprentissage :
  face à un tapis plus gros que ton propre tapis, le moteur comptait le pot entier (565 décisions ; c'était le thème n° 1 de
  l'entraîneur), et dans 234 décisions il enseignait « payer » alors que sa propre règle (R1, R3) disait « jeter ».
- Après correction et ré-évaluation complète : 0 contradiction entre règle et réponse enseignée (234 avant), le thème de la
  semaine a changé, `make test` (278 tests) et `make validate` (102/102 contrôles des bilans) restent verts, et un **jeu d'or**
  de 55 situations à réponse prouvable (`tests/golden/`) est rejoué à chaque modification (`make test-golden`).

**Ce que l'audit n'a pas pu établir.** La mesure prévue au brief — plus de 300 décisions servies par l'entraîneur, chacune
jugée en aveugle par trois juges indépendants — n'a pas été menée à terme. L'instrument est prêt et étalonné (60 situations
à réponse connue : **60/60 pour les trois juges** après correction de trois réponses d'étalonnage trop strictes), l'échantillon
de 487 décisions est tiré (`tools/blind_judge.py sample`, graine 1), mais le passage des 75 lots de jugement a été interrompu
par l'épuisement du quota de calcul disponible pour les agents. **Je ne donne donc pas de taux « 95 % » : il n'est pas
mesuré.** Ce que je peux dire, famille par famille, repose sur la lecture du code, les distributions et les corrections (§3).

Les trois phrases à retenir :

1. **Sûr à apprendre** : tapis / jeter et calls face à tapis à ≤ 10 BB (Nash calculé, revérifié), grille d'ouverture du bouton
   (liste publiée), quiz de population (fréquences mesurées avec effectif), et, depuis les corrections, les calls face à un
   tapis (pot payable, range à la bonne profondeur).
2. **Pas encore sûr** : tout ce qui repose sur un prior sans effectif après le flop (exclu des séances par défaut, niveau
   « modélisé »), les règles personnelles strictes (R1 « une paire → jeter » : dans l'étalonnage, les trois juges préfèrent
   payer dans deux mains sur deux), la petite blinde face au limp du bouton (cible ≈ 45 % notée « approximation »), et les
   familles au niveau « tendance » (30 à 99 occasions).
3. **Ce que j'ai changé** : huit corrections du moteur, les explications (une fréquence issue d'un prior le dit désormais), un
   jeu d'or permanent et des outils de mesure versionnés pour finir la mesure en aveugle quand le calcul sera disponible.

## 2. Méthode

### 2.1 Ce qui a été fait, dans l'ordre
1. Lecture complète du moteur (`core/decision/`), des tables de connaissance, de l'entraîneur et de la spec ; cartographie
   « famille → nombres → provenance → risque » (annexe A).
2. Vérification indépendante des références exactes (annexe B).
3. Audit des distributions sur les 24 357 décisions (`tools/audit_recommendations.py`) : pour chaque famille × tapis × force
   de main, ce que le moteur recommande majoritairement, confronté aux tables de la spec (annexe C).
4. Corrections avec tests, ré-évaluation complète de la base, nouvelles distributions.
5. Étalonnage de l'instrument de mesure en aveugle (§2.2) ; le passage principal n'a pas abouti (voir §1).

### 2.2 Le juge en aveugle (instrument prêt, étalonné)
- **Échantillon** : 487 décisions servies par défaut (niveau de preuve calculé / mesuré / tendance / règle), tirées avec une
  graine fixe, stratifiées par famille (30 par famille) et par source (390 mains réelles du joueur, 97 exercices de grille).
- **Trois juges indépendants** par décision (agents distincts, trois lentilles : théorie du solveur à tapis court, exploitation
  des récréatifs aux micro-limites, mathématiques du spot). Chaque juge voit la situation complète (positions, tapis, blindes,
  actions déjà jouées, cartes, tableau, pot, à payer, étiquette de l'adversaire), **jamais la réponse du moteur**, et rend : action
  et taille, confiance, justification chiffrée, actions acceptables, frontière. Briefs versionnés : `tools/audit_judges/prompts/`.
- **Étalonnage** : 60 situations à réponse prouvable (tapis/jeter Nash loin des frontières, calls face à tapis, calls à 3,
  sur-call à trois, 12 mains de référence des bilans). Résultat brut : solveur 57/60, exploitation 58/60, maths 58/60 ; les cinq
  « erreurs » portaient sur trois mains de référence dont j'avais fixé une réponse unique trop stricte (payer une mini-relance
  à 7 contre 1 avec 99 sur J-J-8 ; payer au turn avec AJ top paire face à une range de relance mesurée à 44 % de deux paires ou
  mieux ; miser 1 BB en pot limpé avec une paire moyenne contre un passif). Après correction de l'instrument : **60/60 pour les
  trois juges** (`docs/audit/etalonnage_resultat.json`). Les juges n'ont pas été re-briefés pour suivre les règles personnelles
  du joueur : cela aurait biaisé la mesure vers le moteur.
- **Comparaison prévue** : *accord* = la majorité des juges donne la réponse du moteur ; *acceptable* = la réponse du moteur
  figure dans les actions acceptables d'au moins deux juges ; *frontière* = deux options à moins de 0,3 BB, main à la limite
  d'une range, nœud mixte (jamais compté en désaccord, signalé si le moteur présente la décision comme une « erreur ») ;
  *désaccord* sinon ; intervalle de Wilson à 95 % ; vérification contradictoire de chaque désaccord par deux agents avec le
  dossier complet (`tools/blind_judge.py dossiers`). Tout est codé dans `tools/blind_judge.py aggregate`.

## 3. État par famille (sans taux mesuré)

Part servie = part des questions d'une séance par défaut (20 séances de 30, graines 0–19, mesurées avant corrections).

| Famille | Part servie | Niveau de preuve | État après audit | Conseil |
|---|---|---|---|---|
| Exercices de grille : tapis/jeter HU, calls HU, bouton, calls à 3, tapis inégaux, transitions | ≈ 25 % | calculé (Nash revérifié) | 150/150 recalculés identiques ; limite : « tapis ou jeter » à 8–10 BB en SB HU alors que la référence est limp / tapis (le drill n'offre pas le limp) | apprends par cœur (≤ 7 BB) ; repère à 8–10 BB |
| Quiz de population | ≈ 7 % | mesuré (n ≥ 100) | 20/20 exacts (valeur, effectif, intervalle) | apprends par cœur |
| Préflop, face à un tapis (payer / jeter) | ≈ 14 % | calculé | **corrigé** (pot payable, profondeur de la range, R3 au tapis effectif) ; famille « jeter au lieu de payer » 310 → 131 | repère : à rejuger en aveugle |
| Bouton à 3, ouverture | ≈ 10 % | mesuré / règle | **corrigé** (liste publiée, 22 et 65s ne sont plus des « erreurs ») | apprends la liste |
| SB tête-à-tête, premier à parler | ≈ 2 % | mesuré | **corrigé** à 8–10 BB (min-raise écarté sans données) ; comptabilité du pot corrigée | repère |
| BB face à un limp (HU et 3 joueurs) | ≈ 5 % | tendance / règle | inchangé : iso 3 BB / tapis selon R4 ; range du limpeur = hypothèse non sourcée | repère |
| SB à 3 face au limp du bouton | ≈ 2 % | tendance | cible ≈ 45 % notée « approximation » ; « compléter » recommandé avec des mains moyennes | à éviter pour l'instant |
| Préflop, face à une relance | ≈ 5 % | règle | **corrigé** : 3-bet ≈ 3× à 20–25 BB au lieu du tapis avec les mains fortes | repère |
| Flop / turn / river, premier à parler | ≈ 12 % | tendance / mesuré | mises de value et c-bets appuyés sur des folds mesurés ; bluffs sur prior écartés (D5) | repère |
| Postflop, face à une mise | ≈ 3 % | règle / modélisé | pot payable corrigé ; priors de ranges par classe non mesurables par nœud | à éviter pour l'instant (hors « règle ») |
| Postflop, face à une relance ou un tapis | ≈ 3 % | règle | R1 par défaut (une paire → jeter) : réponse enseignée cohérente depuis la correction, mais R1 est une règle personnelle que les juges d'étalonnage n'appliquent pas toujours | repère : décision du joueur |

## 4. Corrections (une entrée par cause racine)

Toutes dans `core/decision/` (commit « Moteur : corrections de l'audit indépendant »), chacune avec un test dans
`tests/test_audit_engine.py` ; `make test` (278 tests) et `make validate` (102/102) restent verts.

### 4.1 Pot payable face à un tapis plus gros que le tien — grave
- **Symptôme** : K4s à 22 BB face à un tapis de 52 BB : « payer, +16 BB, 28 % d'équité requise ». Un joueur à 2 BB face à un
  tapis de 26 BB : « payer, +10,7 BB, 3 % requis ». 565 décisions concernées ; thème n° 1 de l'entraîneur (« préflop, face à
  un tapis : jeter au lieu de payer », 310 verdicts, 173 avec une main hors de la grille R3).
- **Cause** : le pot utilisé contenait la totalité du tapis adverse, y compris la part que tu ne peux pas payer et qui te
  serait rendue. Équité requise = à payer ÷ (pot + à payer) était calculée sur un pot fictif.
- **Correction** : `playable_pot_bb` plafonne chaque mise adverse à ce que tu peux payer (préflop et postflop).
- **Tests** : `test_call_vs_shove_bigger_than_hero_stack_uses_playable_pot` (10 BB face à 30 BB → 45 % requis, K4s jette) ;
  `test_call_vs_shove_short_hero_very_short_still_calls` (2 BB face à 26 BB → 25 % requis, J6o paie).
- **Effet** : famille « face à un tapis : jeter au lieu de payer » 310 → 131 verdicts ; le thème de la semaine a changé.

### 4.2 Profondeur de la range du pousseur
- **Symptôme** : un troisième joueur à 1 BB encore dans le coup faisait lire la range d'un tapis de 52 BB dans tes 22 BB comme
  une range « à 1 BB » (78 % des mains) : 101 décisions.
- **Correction** : `shover_depth_bb` lit la range à la profondeur pousseur / plus gros tapis en jeu quand il a poussé.
  `test_shove_range_depth_is_hero_vs_villain_not_table_minimum`.

### 4.3 Garde-fous cohérents avec la réponse enseignée — grave pour l'apprentissage
- **Symptôme** : 234 décisions où une règle (R1 : 120, R3 : 79, R2 : 27, R6 : 6, R5 : 2) marquait ton action « erreur », mais où
  la « bonne réponse » de l'entraîneur était exactement l'action interdite (« payer » avec K4o face à un tapis, « payer » un
  re-tapis avec une petite paire…) : la meilleure option restait celle de l'EV brute sur prior, et répondre comme la règle
  l'interdit rapportait 0 BB perdue.
- **Correction** : une règle qui s'applique sans données (n < 30), ou violée sans données contraires, écarte ses actions
  bloquées ; la bonne réponse est l'action de la règle ; coût minimal d'une règle violée : 0,5 BB. R3 se lit au tapis effectif
  héros / pousseur (un tapis de 26 BB dans tes 2 BB est un tapis de 2 BB).
- **Tests** : `test_r3_violation_teaches_fold_and_excludes_call`, `test_r1_violation_teaches_fold`,
  `test_r2_weak_pair_river_bet_teaches_check`, `test_r3_in_grid_hand_is_not_blocked`.
- **Effet** : 0 contradiction sur 454 règles violées après ré-évaluation (234 avant).

### 4.4 Zone d'ouverture du bouton et ordre des mains
- **Symptôme** : les mains étaient classées par équité contre une main aléatoire ; 22 (48e centile) et 65s (72e) étaient
  « hors zone » au bouton à 25 BB (cible 39 %) alors que la liste publiée GTO Gecko les ouvre. Ouvrir 22 était compté
  « erreur », jeter 65s « bonne décision ».
- **Correction** : la liste publiée tranche pour le bouton (≥ 16 BB), avec une liste « limite » étiquetée dans
  `knowledge/preflop_3max.yaml` ; ailleurs les mains sont classées par EV de tapis Nash à la profondeur du spot
  (`core.nash.push_ranking`, [NASH + CALCUL]) : 22 passe au 17e centile à 20 BB, 65s au 34e. Une ligne de référence jouée dans
  la zone est la bonne réponse. Les familles « main jetée dans la zone » / « main jouée hors zone » sont maintenant réellement
  attribuées (elles ne l'étaient jamais : bug de la fonction de famille).
- **Tests** : `test_btn_open_published_list_small_pair_and_suited_connector_are_opens`, `..._offsuit_junk_is_a_fold`.

### 4.5 Comptabilité du pot préflop premier à parler
- **Symptôme** : la blinde postée par le héros n'était jamais comptée, le pot d'une relance 2 BB payée valait 5,5 BB au lieu
  de 4 tête-à-tête, le tapis payé était lu à 2 × (tapis − 1) : la relance 2 BB était favorisée de 0,4 à 0,6 BB ; le re-tapis
  adverse sur ta relance était fixé à 10 % quel que soit le tapis (mesuré : 20 % à 8–12 BB).
- **Correction** : blinde comptée, pot payé = 2 + 2 + argent mort, tapis payé = 2 × tapis effectif, re-tapis adverse pris dans
  la population (`v_3bet_shove_rate`) avec un prior solveur par profondeur. `test_preflop_open_pot_accounting_hu`.

### 4.6 Face à une relance à 20–25 BB : 3-bet, pas tapis
- **Symptôme** : avec AA, KK, 99 ou AK face à un min-raise à 25 BB, le moteur recommandait le tapis (37 décisions sur 37 avec
  une main des 10 % meilleures) : pas de 3-bet dans le menu, et l'EV de « payer » ne compte pas le postflop. La spec (3.2) dit :
  3-bet ≈ 6 BB, 4-bet = tapis ; 3-bet = tapis seulement vers 18 BB.
- **Correction** : option « 3-bet ≈ 3× l'ouverture » dès 18 BB (priors étiquetés `fold_to_3bet_rec/reg`, `raise_vs_3bet_rate`,
  remplacés par la mesure `fold_to_3bet` dès n ≥ 30) ; à ≥ 20 BB le tapis direct n'est pas la référence sans données.
  `test_facing_minraise_25bb_strong_hand_3bets_not_shove`, `test_facing_minraise_16bb_strong_hand_shoves`.

### 4.7 SB tête-à-tête à 8–10 BB : limp ou tapis, pas min-raise
- **Symptôme** : min-raise recommandé 94–99 % des mains jouées à 8–12 BB, alors que la spec (3.3) dit « pas de min-raise »
  à 8–10 BB et que la règle R5 l'interdit sous 12 BB.
- **Correction** : à 8–10 BB, le min-raise n'est retenu que si la population jette assez face à 2 BB (n ≥ 30, folds ≥ 55 %).
  `test_sb_hu_9bb_minraise_not_reference_without_data`.

### 4.8 Divers
- Une relance libre (3 BB) premier à parler était jugée comme un tapis (`test_free_raise_first_in_is_judged_as_a_raise_not_a_shove`).
- « Calculé » n'est plus attribué aux calls face à un re-tapis dont la range est une approximation (≈ 12–30 %, 3.2).
- Explications : une fréquence issue d'un prior est toujours écrite « (prior, aucune occasion mesurée) » — 19 explications sur
  300 servies citaient « il jette 85 % » sans effectif.

## 5. Ce qui reste

- **La mesure en aveugle** (§2.2) : à lancer quand un budget d'agents est disponible (≈ 75 lots de 20 décisions × 3 juges, puis
  la vérification contradictoire des désaccords, puis un second tour après corrections). Tout est prêt : échantillon, briefs,
  agrégation, dossiers, jeu d'or.
- **Formule d'EV préflop sans valeur postflop** pour les lignes non-tapis (iso, relance, call) : couverte par des règles
  (D1–D4, 3-bet), pas corrigée à la racine. Lever la limite demanderait une bibliothèque de solves tête-à-tête (jalon M9).
- **Priors de ranges postflop** par classe de main : plausibles, non mesurables par nœud ; les décisions qui n'en dépendent que
  restent « modélisées » et hors séance par défaut.
- **SB face au tapis du bouton avec la BB derrière** : la BB qui parle encore n'est pas comptée (effet petit, à traiter si une
  main le montre).
- **R1 strict** (« une paire → jeter face à une relance d'un joueur ≥ 15 BB ») : c'est une règle du joueur fondée sur ses bilans ;
  les juges d'étalonnage préfèrent payer dans les deux mains de référence du flop / turn. À trancher par le joueur, et à remesurer.
- **Risque pour le joueur s'il apprend quand même** les décisions « modélisées » ou de la petite blinde face au limp du bouton :
  il apprendrait des priors, pas des mesures.

## 6. Reproductibilité

```
make install                                            # environnement
.venv/bin/python -m cli.main import data/raw/history    # import (sans nouveauté = recalcul complet des verdicts)
make test ; make validate ; make test-golden            # 278 tests, 102 contrôles des bilans, jeu d'or (55 situations)
.venv/bin/python tools/audit_recommendations.py         # distributions des recommandations (docs/audit/distrib_*.md)
.venv/bin/python tools/blind_judge.py nash              # solveur Nash HU indépendant vs moteur vs HRC
.venv/bin/python tools/blind_judge.py drills --n 150 --seed 1
.venv/bin/python tools/blind_judge.py population
.venv/bin/python tools/blind_judge.py calibration --seed 1 --out data/audit/cal_cards.json --answers data/audit/cal_answers.json
.venv/bin/python tools/blind_judge.py sample --seed 1 --per-family 30 --drills 100 --prefix r1 --out data/audit/r1_cards.json --answers data/audit/r1_answers.json
.venv/bin/python tools/blind_judge.py aggregate --cards … --answers … --judgments data/audit/judgments_r1 --out data/audit/r1_report.json
.venv/bin/python tools/blind_judge.py golden --answers data/audit/cal_answers.json      # ajoute les situations au jeu d'or
```
Les juges sont des agents : leurs briefs sont versionnés (`tools/audit_judges/prompts/`), les sorties agrégées aussi
(`docs/audit/` : cartes et réponses d'étalonnage, résultat de l'étalonnage, distributions avant / après), pas les transcriptions.
Jeu d'or : `tests/golden/golden.json` (55 situations : 43 exercices de grille et 12 mains de référence anonymisées, avec la
population utilisée), rejoué par `make test-golden` ; il échoue si le moteur recommande une action hors des acceptables sur
plus de 5 % du jeu ou sur une seule situation « calculée ».

## 7. Ce que cet audit ne prouve pas

- Il ne donne **pas de taux mesuré** de décisions justes (voir §1) : les corrections sont prouvées par des tests et des
  distributions, pas par un jugement extérieur de chaque décision servie.
- Un consensus de trois juges n'est pas un solveur : une décision « juste » serait une décision qu'un très bon joueur pourrait
  prendre, pas une sortie d'équilibre à 0,01 BB près.
- Des erreurs isolées restent possibles sur des situations rares (pots à 3 joueurs après le flop, tapis très inégaux).
- Les règles personnelles (R1–R9) sont des choix du joueur ; l'audit vérifie que le logiciel les applique de façon cohérente,
  pas qu'elles sont optimales.
- Ce que le joueur doit continuer à faire : signaler toute main qui lui paraît fausse ; chaque cas devient une entrée du jeu d'or.

## Annexe A — Cartographie : famille → nombres → provenance → risque

| Famille (méthode du moteur) | Nombres utilisés | Provenance | Risque relevé |
|---|---|---|---|
| Premier à parler préflop (`_preflop_open`) | fold-to-shove, fold-to-minraise, re-tapis adverse, réalisation 0,85, range de call Nash | population (rétrécie vers Nash / prior [COACH] 0,55 BB récréative), `nash_hu.json`, `nash_calls3.json` ; zone solveur par liste / centile | pot mal compté (corrigé 4.5), ordre des mains (4.4), min-raise à 8–10 BB (4.7) |
| Face à un limp (`_preflop_vs_limp`) | fold-to-iso 0,26 [JOUEUR], fold-to-shove-over-limp 0,62 [JOUEUR] borné par Nash au-delà de 12 BB, range du limpeur 8e–75e centile (hypothèse non sourcée), réalisation 0,85 | population, priors.yaml, R4 | range du limpeur arbitraire ; iso valorisée sur le pot préflop seulement (biais structurel documenté) |
| Face à une relance (`_preflop_vs_raise`) | range d'ouverture 40 % / 30 % (constantes), fold-to-3bet-shove 0,55 [COACH], 3-bet : fold-to-3bet 0,45/0,50 et 4-bet 0,10 (priors étiquetés, audit) | population, priors.yaml, zones 3.2 | constantes d'ouverture codées en dur ; EV de « payer » sans postflop ; 3-bet ajouté (4.6) |
| Face à un tapis (`_preflop_vs_shove`) | range Nash (HU ou bouton) × 0,85 récréatif, range montrée (n ≥ 10), re-tapis 30/20/12 %, équité à 3 (Monte Carlo), réalisation 0,8/0,7 du sur-call | `nash_hu.json`, RangeMyHand, population, R3 | pot payable (4.1), profondeur (4.2), R3 au tapis effectif (4.3) ; SB face au tapis du bouton avec la BB derrière : BB ignorée (reste) |
| Premier à parler postflop (`_postflop_open`) | fold-to-bet par taille (prior 0,40 [JOUEUR] ; 0,45 river), ranges de payeurs par classe (priors [SOLVEUR]/[COACH]), réalisation 0,95 hors position | population, priors.yaml, D5/D8 | priors de ranges non mesurables par nœud ; garde-fous D5/D8 neutralisent les bluffs sur prior |
| Face à une mise (`_postflop_vs_bet`) | range de mise montrée ou prior (flop_bet, turn_bet, river_small/big_bet), fold-to-raise 0,45 [SOLVEUR], réalisation 0,9 | population, priors.yaml, R1/R2, D6/D7 | pot payable (4.1) ; relance valorisée sur un prior (écartée par D6 sans données) |
| Face à une relance / tapis (`_postflop_vs_raise`) | range de relance montrée ou prior (flop_raise, turn_raise_deep, river_raise [JOUEUR]), fold-to-shove-post 0,25 [COACH] | population, priors.yaml, R1 | R1 par défaut strict (une paire → jeter) : règle personnelle |
| Verdict (`verdict.py`, `evaluate`) | seuils 0,5 / 0,3 / 1,0 BB, n_conf = max(n, 30), tolérance de taille 3,5 BB, coût gradué de zone 0,5 + 2 × écart | choix d'ingénierie documentés | contradiction règle / réponse (4.3, corrigée) ; relance libre (4.8) |
| Drills (`trainer/items.py`) | grilles Nash HU, RangeMyHand, calls à 3, R3, liste bouton, repère tapis sur limp, formule iso vs check (fold 26 %, réalisation 0,85) | `nash_hu.json`, CSV RangeMyHand, `nash_calls3.json`, yaml | drill « tapis ou jeter » SB HU à 8–10 BB alors que la référence est limp / tapis |

## Annexe B — Références exactes revérifiées

| Référence | Méthode indépendante | Résultat |
|---|---|---|
| Nash HU tapis/jeter (push / call %) | solveur réécrit pour l'audit (169 classes, matrice d'équité, retrait de cartes) | identique au moteur à 0,5 point ; écart avec HRC ≤ 2 points sur le push, call plus serré de 3 à 6 points sous 8 BB (même convention de tapis « avant de poster » des deux côtés) |
| Grille bouton RangeMyHand | relecture directe du CSV | 40,3 / 34,7 / 33,0 / 30,3 / 26,0 % exacts ; exemples de la spec (A2o 56 %, K6s 85 %, T9o 77 %, 96s 46 %, 54s 66 % à 10 BB ; A7o 17 %, QJo 87 %, QTo 82 %, 65s 65 % à 15 BB) exacts |
| Grilles R3 | parseur propre | 228 et 502 combos |
| Wilson, rétrécissement | recalcul | 4/10 → [0,17 ; 0,69] ; 4/10 prior 0,259 force 60 → 0,279 |
| Équités flop / turn / river | énumération eval7 directe sur 10 mains aléatoires | écart 0 |
| Matrice 169 × 169 préflop | Monte Carlo eval7 direct (200 000 tirages) | AA/KK 0,820 vs 0,818 ; AKs/22 0,502 vs 0,500 ; A5s/KQo 0,605 vs 0,603 |
| Cotes, folds nécessaires | formules | 11,5 dans 13,5 → 46 % ; s = ½ → 33 % ; s = 1 → 50 % |
| Calls à 3 (point fixe à 3 joueurs) | non recalculés indépendamment (comparés seulement) | SB 18 %, BB seule 24 %, sur-call 13 % à 10 BB : plausibles face au bouton 33 % |
| Drills préflop (150 tirés au hasard) | recalcul indépendant (solveur de l'audit, CSV, grilles, formules) | 150/150 identiques |
| Quiz population (20) | recompte direct dans la base | 20/20 exacts (valeur, n, intervalle) |

## Annexe C — Distributions des recommandations

Avant corrections (rapport complet : `docs/audit/distrib_before.md`) :
- face à un tapis, « payer » recommandé jusqu'à +16 BB avec des mains comme K4s, K3o, 52o face à des tapis de 45–52 BB
  (pot fictif, 4.1) ;
- face à une relance à 18–25 BB avec les 10 % meilleures mains : tapis 100 % (4.6) ;
- SB tête-à-tête 8–12 BB, mains des 25–65 % : min-raise 94–99 % (4.7) ;
- bouton 18–25 BB : jeter 100 % des mains des 45–65 % par équité, dont 22, 65s, 76s, 86s (4.4) ;
- flop premier à parler avec rien, tête-à-tête BB à 13–17 BB : mise ⅓ pot 94 % (n = 140), portée par 40–45 % de folds mesurés
  (cohérent avec « 1 BB en pot limpé » 3.4 ; verdicts presque tous « cas limite ») ;
- river, rien en main, premier à parler : check 55–100 % ; face à une mise sans paire : jeter 100 % (garde-fous D5/D7).

Après corrections (`docs/audit/distrib_after.md`) : verdicts 13 331 bonnes, 2 146 très bonnes, 5 350 cas limites, 2 042 manques
à gagner, 1 491 erreurs (avant : 11 482 / 2 282 / 6 552 / 2 120 / 1 859) ; niveau de preuve : règle 7 470, mesuré 5 692,
tendance 5 514, calculé 3 896, modélisé 1 788 (7 %). Items d'entraînement actifs issus des erreurs : 3 808 (601 « modélisés »
non servis par défaut).
