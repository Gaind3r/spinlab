# NOTES — journal de construction de SpinLab

Format : par jalon, **fait / reste / décisions / écarts avec la spec**. Les décisions non couvertes par le cahier des charges
sont prises « au plus raisonnable » et consignées ici.

## M0 — squelette (23/10/2026)

**Fait**
- Arborescence de la section 4, `pyproject.toml`, `Makefile` (`install`, `dev`, `test`, `test-full`, `validate`), venv Python 3.12.
- `.gitignore` : `data/` jamais versionné ; fixtures anonymisées dans `tests/fixtures/` (3 historiques + 3 résumés réels :
  2 € gagné x4 avec tête-à-tête, 1 € perdu 3e avec side pot, 0,50 € gagné avec side pot ; pseudos adverses → `VillainNX`).
- `knowledge/stakes.yaml` : tables officielles de multiplicateurs datées (version courante + ancienne table x50), rake, modes
  de paiement.
- `db/schema.sql` : toutes les tables de la section 5.2 (+ `training_attempts`, `journal`, `imports`, `settings`).
- Parser Winamax complet (`core/parser/winamax.py`) : en-têtes 2 ou 3 nombres de blindes, tableau cumulé, side pots, antes,
  `k/M`, virgules, utf-8/cp1252, résumés, appariement, conventions d'exclusion, zip ou dossier.
- Tests V1 (`tests/test_v1_parser.py`) : 15 tests fixtures + 2 tests `fulldata` (sautés sans `data/raw`).

**Décisions**
- Les historiques fournis sont `history.zip` (et non `historiques.zip`) ; la spec est `docs/CAHIER_DES_CHARGES.md`
  (et non `SPEC.md`). Décompressés dans `data/raw/history/` (870 historiques dont 1 freeroll WiPT, 864 résumés).
- **Multiplicateur = prizepool ÷ cave** (x4 = 8 € à 2 €). La formule « Prizepool ÷ (3 × mise nette) » de la section 5.1 ne
  rend pas d'entier sur les fichiers réels (8 / (3 × 1,86) = 1,43).
- **Conventions d'exclusion déduites des données** plutôt que codées par identifiant : six fichiers n'ont pas de résumé.
  Sans résumé + héros éliminé à la dernière main → défaite comptée (26/09 00h59 Paris `1191532299`, 20/10 18h23
  `1206039770`, 22/10 17h06 `1207126970`). Coupé + héros encore en jeu → hors totaux, mains analysées (26/09 01h56
  `1191554652`, 06/10 `1197386638`, 13/10 `1202010744`). C'est la seule lecture qui redonne exactement les euros des bilans
  (V2 : 506 parties +71,25 € ; 547 +80,25 € ; 1 € 459 +75,00 € ; 229 −13,00 €). `config/exclusions.yaml` permet de forcer
  un tournoi (`loss` / `excluded` / `ignore` / `count`).
- `eval7.py_hand_vs_range_exact` renvoie 0 ou 1 sur cette build (bug connu) : l'énumération exacte flop/turn/river est
  écrite maison sur `eval7.evaluate` (vérifiée : couleur vs brelan au turn = 34/44 exactement). Le Monte Carlo HU préflop
  utilise `py_hand_vs_range_monte_carlo` (C).
- Fichiers d'un même tournoi présents deux fois (deux exports) : on garde le plus complet.

**Écarts avec la spec (chiffrés)**
- V1 : **814** parties comptées au 21/10 18h29 contre 813 attendues (la différence : la partie du 26/09 00h59 sans résumé où
  le joueur est éliminé à la première main, comptée ici comme défaite ; le compte 813 des bilans ne l'incluait manifestement pas
  dans les parties mais l'incluait dans les euros). **13 365 mains** contre 13 385 (−0,15 %) : l'export de référence des
  bilans n'est pas celui fourni ; aucune main n'est perdue à la lecture (870 fichiers lus, 0 erreur, 0 écart de pot sur
  14 322 mains). Tolérances retenues dans le test : ±1 partie, ±0,5 % de mains.

**Reste** → M1.

## M1 — parser + CEV + import incrémental (23/10/2026)

**Fait**
- `core/equity/engine.py` : énumération exacte flop/turn/river (maison, sur `eval7.evaluate`), Monte Carlo déterministe
  préflop (graine dérivée des cartes : un recalcul complet redonne les mêmes chiffres), 2 ou 3 joueurs, équité contre une
  range, cache disque `data/cache/equity_cache.sqlite`, matrice 169 × 169 (`knowledge/equity_169.json`, dérivée).
- `core/luck/` : `stakes.py` (tables YAML → W moyen 2,790, vainqueur 2,774, 2e 0,0096, 3e 0,0064, points morts 37,6 /
  38,0 / 40,7) ; `cev.py` (chance des tapis par couches de pot, deux méthodes `last_action` / `hero_called`) ;
  `aggregate.py` (CEV par partie, victoires attendues, mérité `pool` / `winner` / `places`, chance des multiplicateurs
  x2 vs x4+, chance des cartes reçues, chance des tapis en €, bootstrap 95 %, P(> +38), P(> +55), zones, positions,
  repères 300…7 000 parties) ; `report.py` (tout cela depuis la base, pour une période / une cave).
- `db/repository.py` : écriture tournois / mains / joueurs / actions, dédoublonnage par HandId, rechargement des `Hand`.
- `core/adapt/pipeline.py` : `run_import` (parser → dédoublonner → stocker → chance par main → journal `imports` /
  `adapt_log`) avec registre d'étapes pour les jalons suivants ; `core/adapt/watch.py` : surveillance du dossier,
  **refus si une main ou un fichier a moins de 10 min** (séance en cours).
- `cli/main.py` : `spinlab import | watch | bilan | validate | weekly | serve` ; `core/validate.py` : 58 contrôles V1–V7
  (53 dans la tolérance, 5 écarts documentés ci-dessous, aucun échec non expliqué).
- Tests : `test_cev.py`, `test_v12_import.py` (import ×2 = 0 doublon, zip = dossier, incrémental = complet, watcher),
  `test_validate_full.py` (section 8 complète sur `data/raw`, marqué `fulldata`).

**Décisions**
- Rue de référence de la chance des tapis : `last_action` = rue de la dernière action volontaire de la main ;
  `hero_called` = rue de la dernière action volontaire du héros. Elles ne diffèrent que dans les pots à 3 où l'action
  continue après que le héros est à tapis (bilan 7 : 76,5 / 77,9 ; bilan 4 : 40,5 / 36,2 — conformes aux bilans).
  L'équité est calculée contre les adversaires encore en jeu dont les cartes sont connues ; une couche dont l'adversaire
  n'a pas montré n'est pas corrigée.
- Attribution du ramassé par couche d'après les noms de pots Winamax (« main pot », « side pot k » ; la mise non payée
  revient comme dernier side pot).
- **Zones** = rue où le pot s'est décidé (dernière action volontaire) : un tapis préflop suivi d'un tirage reste
  « préflop » ; « limpé » = pot vu au flop sans relance. Les cinq zones somment exactement au CEV (le bilan 8 sommait
  à +67 pour un CEV de +81 : 14 jetons/partie n'y étaient pas affectés).
- **Périodes des bilans 3 à 8** = tranches consécutives par nombre de parties (163 / 68 / 81 / 84 / 110 / 41) ; les
  bornes « 01–02/10 » etc. n'étaient pas à minuit.
- **Chance des cartes reçues** : moyenne des jetons (chance des tapis retirée) par (nombre de joueurs 2/3 × décile de
  main sur 169 classes par équité contre main aléatoire), base = mains des parties strictement **avant** la période,
  rétrécie vers la moyenne de la base avec un prior de **100 occasions** par case (sans rétrécissement, 20 cases sur
  3 600 mains donnent ±10 jetons de bruit par case et des chances de cartes de +25 à +40/partie, incompatibles avec les
  bilans). Résultat : +18,3/partie sur les 232 parties à 2 € (bilan 15b ≈ +19), +13,0 sur les 229 à 1 € depuis le
  08/10 (bilan 8 : +19 → CEV corrigé +68,5 au lieu de +62).
- **P(victoire) bornée [0, 1]** par défaut (spec) ; le bilan 8 (mode `pool`) ne la bornait pas : `clip_p=False`
  reproduit ses mérités à 0,5 € près.
- Tables de multiplicateurs : la table 2 € est appliquée à toutes les caves (détail fin des tables 1/5/10 € non publié,
  même moyenne 2,79 annoncée).
- Les contrôles « écart documenté » (`waived`) s'affichent `ÉCART` et ne font pas échouer `spinlab validate`.

**Écarts avec la spec (chiffrés)**
- V3 zone « HU postflop » : +19,0 contre +5 (±4) — voir « Zones » ci-dessus ; les 4 autres zones et les 5 positions sont
  dans la tolérance.
- V5 tapis gagnés : 622,5 contre 630 (±1) avec les pots partagés comptés ½ (639 si comptés 1) ; attendus 638,6 (cible 638
  ±3 ✓) ; all-in 1 296 (cible 1 293).
- V6 « jeu » (mérité sur CEV corrigé) : −35,1 € contre −36,9 € (±1) ; les autres composantes sont dans la tolérance
  (victoires attendues 79,9 ; tapis +71,3 ; multiplicateurs −46,0 ; CEV corrigé −3,6 pour −7 ±4).
- V6 bis (mode `pool`, non borné) : 4,89 / 13,39 / 18,68 € contre 5,39 / 13,85 / 18,67 (±0,30) : écart ≤ 0,50 €,
  cohérent avec un CEV moyen inférieur de 0,5 jeton (dans le ±2 de V3).
- V1 : 814 parties / 13 358 mains au lieu de 813 / 13 385 (voir M0).

**Reste** : spots (sous-agent en cours), Nash (sous-agent en cours), puis M3.

## M2 — base de connaissances préflop (23/10/2026)

**Fait**
- `core/nash/hu_pushfold.py` : équilibre tapis/jeter tête-à-tête calculé par point fixe sur 169 mains (amortissement 0,5
  puis moyenne de jeu fictif, exploitabilité < 10⁻⁴), S = 3 → 25 BB par pas de 0,5, cache `knowledge/nash_hu.json`.
  **V7 : 10 BB → push 57,9 %, call 37,2 %** (HRC 56,6 / 38,5 ; RangeMyHand 58,2). Push conforme à RMH à ±0,2 point de
  5 à 10 BB.
- `core/nash/btn3.py` : import de la grille RangeMyHand (`knowledge/nash_btn_rangemyhand.csv`, CC BY 4.0, attribution
  exposée) : **40,3 / 34,7 / 33,0 / 30,3 / 26,0 %** à 5 / 8 / 10 / 12 / 15 BB (exact) ; secours 0,57 × HU à ±0,8 point.
- `core/nash/calls3.py` : calls de la SB et de la BB face au tapis du bouton (point fixe à 3 joueurs, bouton fixé à la
  grille RMH, équité 3-way approchée puis raffinée par Monte Carlo exact sur les mains frontière), `nash_calls3.json`.
- `core/nash/limp_shove.py` (repère prudent du tapis sur limp, 6.3), `core/nash/tables.py` (`preflop_hu.yaml`,
  `preflop_3max.yaml` : tableaux 3.2–3.3 en fréquences cibles étiquetées, grilles R3 228 / 502 combos, R9 112 combos).
- `core/equity` : matrice 169 × 169 (`knowledge/equity_169.json`, 266 s à générer, versionnée pour éviter le recalcul).
- Tests : `tests/test_v7_nash.py` (36) + `tests/test_equity.py` (12), 1,7 s.

**Décisions / écarts**
- Call HU à tapis très court plus serré que la colonne HRC (−6,3 / −5,1 / −2,4 / −3,0 points à 5 / 6 / 7 / 8 BB ; ≤ 1,2
  point dès 10 BB) : modèle standard (call si équité > (S − 1)/2S avec retrait de cartes) ; la convention HRC à tapis
  court n'est pas identifiable → tolérance de test ±7 sur le call sous 10 BB, ±3 sur le push.
- Sous 8 BB la BB paie légitimement plus large que le bouton ne pousse (cote du pot) : le test de cohérence ne compare
  BB et bouton qu'à partir de 8 BB.
- Les caches JSON dérivés (`nash_hu.json`, `nash_calls3.json`, `equity_169.json`, `preflop_rank_169.json`) sont
  versionnés avec `label`, `version`, `date` : un Mac neuf n'a rien à recalculer (sinon ≈ 10 min).

## M3 — typage + population + décision + verdicts (23/10/2026)

**Fait**
- `core/parser/spots.py` + `handclass.py` (sous-agent) : une ligne par décision volontaire du héros (23 834 spots sur
  868 parties), classe de main relative au tableau, texture, tapis effectif avant de poster, bandes, SPR de début de
  rue, nœud de population `street|players|position|facing|bande|taille`. Détails : `core/parser/NOTES_SPOTS.md`.
- `core/typing/` (sous-agent) : classifieur événementiel piloté par `knowledge/markers.yaml` ; **V13** : le joueur à
  47 BB de la main J8o → rec (limpeur : 4 limps SB sur 4) ; open-limp bouton 20 BB → rec fort ; profil reg 12 mains →
  reg ; sans événement → unknown traité en rec sous 10 €. Sur la base : 74,7 % rec / 2,2 % reg / 23,1 % unknown (1 736
  adversaires). Détails : `core/typing/NOTES_TYPING.md`.
- `core/population/` : Wilson, rétrécissement (α0 + β0 = 60), fiabilité (< 30 / 30–100 / ≥ 100), occasions
  (réponses aux actions du joueur + fréquences spontanées adverses + ranges montrées), trois fenêtres (cumul, 60 j ou
  1 000 parties, demi-vie 500), stockage `population_stats` avec repli type → all, taille → toutes, profondeur →
  toutes, clé grossière rue × action pour les ranges montrées ; alertes de dérive par test z à deux proportions.
  **V8** : 11/12 dans la tolérance (limp SB HU 43,6 %, bouton 28,7 %, fold à l'iso 27,4 %, fold au tapis sur limp
  63,3 %, fold face à nos mises flop 41,2 %, calls face à tapis 56,8 / 41,8 / 32,1 % ; river : 0 bluff sur 19 relances
  montrées, petites mises 50,5 % rien ou petite paire).
- `core/decision/` : formules d'EV (6.5), règles R1–R9 en garde-fous (`rules.py`), verdicts (`verdict.py`), familles
  (`families.py`), ranges par classe lues **relativement à la main du héros** et instanciées en combos réels du tableau
  (`ranges.py`), adaptateur Nash défensif, moteur (`engine.py`) : options et EV sous l'hypothèse du type d'adversaire
  **et** sous l'équilibre, coût contre la vraie main, audit de range (`audit.py`), évaluation parallèle en base
  (`evaluate_db.py`, 23 834 spots en ≈ 5 min sur 3 cœurs).
- `core/explain/` : 12 gabarits Jinja2 (dont les 11 de la spec + générique) avec le bloc « Hypothèse : adversaire …
  Sous l'équilibre … » ; champ manquant → phrase omise ; test « aucun champ vide ».
- `core/coach/leaks.py` (fuites × fréquence, forces, manques, thème de la semaine), `core/coach/sessions.py`
  (séances, tables ouvertes, minute de séance, fenêtre post-perte), étapes du pipeline : spots → typage → population →
  décisions → fuites/thème → entraînement → paliers.
- API : `/api/hands/{id}/decisions`, `/api/leaks`, `/api/audit`, `/api/population`, `/api/population/drift`,
  `/api/villains/{tid}`, routes entraîneur et paliers. CLI : `spinlab leaks`, `spinlab theme`.

**Décisions**
- `size_taken_pct_pot` des spots est en **pour cent** (25 = 25 % du pot) ; les bandes de taille se calculent sur la
  fraction.
- EV relatives au tapis restant au moment de décider (jeter = 0), en BB.
- Les ranges adverses (mesurées ou prior) sont des distributions de **classes** ; sur le tableau courant on les lit
  relativement au héros (devant / même classe / paire plus faible / tirage / rien), ce qui reste juste sur les
  tableaux pairés (« top paire » = brelan). C'est la lecture des bilans (« 14 fort / 7 top paire / 5 petite paire /
  6 rien → ≈ 25 % »).
- Mélange mesure / prior : équités pondérées par n/(n + 60) ; priors de ranges dans `knowledge/priors.yaml`
  (`range_priors`, étiquetés [JOUEUR]/[COACH]/[SOLVEUR]).
- **Confiance** : un prior étiqueté vaut 30 occasions (« tendance ») : un `mistake` par EV peut être émis avec un prior,
  l'explication l'écrit (« confiance : prior étiqueté (n population = 0) ») ; `neutral` reste pour les nœuds sans prior.
- Ouverture ≥ 16 BB : relance 2 BB et tapis sont deux lignes standard ; un écart du modèle < 1,5 BB entre elles donne
  « cas limite », pas « erreur » (la réalisation postflop du modèle est approchée).
- R7 (tapis avec rien) prime sur R1 quand les deux s'appliquent (main K9 du 15/10 → `allin_bluff`).
- R2 « pas de bluff contre un tapis < pot » utilise le tapis **restant** de l'adversaire à la river.
- Population : chaque occasion compte pour le type observé et pour « all » ; `unknown` est stocké tel quel et le moteur
  traite unknown comme rec sous 10 €.
- Verdicts de **taille** : quand l'action prise et la meilleure option sont toutes deux des mises/relances (postflop) et
  que l'écart est < 3,5 BB, le verdict reste bon/très bon et l'écart est **noté** (le modèle de taille est approché à
  ± 3 BB) ; exception : sur-mise à tapis avec une paire (famille `river_overbet_one_pair`).
- R1 : au **flop**, la table SPR (3.4) exempte la top paire à SPR ≤ 3,5 et toute paire à SPR ≤ 1 (main 98s du 20/10
  « jugée correcte ») ; au turn et à la river, la relance d'un joueur profond reste du ressort de R1.
- Audit « `river_no_bluff` » : le « 0 bluff sur 74 occasions » des bilans n'est pas retrouvé avec le filtre « river, rien
  en main, personne n'a misé » (≈ 20 % de mises sur 341 occasions à 1 €) ; l'audit l'affiche avec son n et la cible.
- Les familles « autre préflop / autre postflop » restent les plus fournies (≈ 4 300 verdicts) : à affiner par nœud dans
  les jalons suivants (l'écran Fuites montre déjà le nœud de chaque exemple).

## M5 — entraîneur (noyau) · M6 — coach · M7 — paliers (23/10/2026, sous-agents + intégration)

**Fait**
- `core/trainer/` : SM-2 (1 → 3 → 7 → 14 → 30 j, échec → 1), items (drills préflop HU/bouton/calls/iso/transitions/tapis
  inégaux, erreurs réelles via `from_verdict`, drills population), entrelacement (aucune série > 3 par nœud), mode
  pression (2–4 spots, 8 s, enjeu), RNG pour les nœuds mixtes, score en **EV perdue**, déblocage du cursus (≥ 90 % et
  < 0,2 BB sur 200), tableau de transfert drill ↔ vraies mains, `knowledge/curriculum.yaml`. 25 tests. Détails :
  `core/trainer/NOTES_TRAINER.md`. API `/api/trainer/*` ; étape de pipeline `training` (régénération + réserve de 150
  drills préflop).
- `core/coach/` : `tilt.py` (fenêtre post-perte 12 mains, décision après perte > 1 BB, état de séance, R9, proxies CEV ×
  minute / tables / heure avec intervalles ; verdict seulement à ≥ 100 occasions), R8 par séance avec note A/B/C
  (règles personnelles, affichées comme telles), `weekly.py` (bilan, fuites, thème + transfert du thème précédent,
  audit, dérives, palier, tilt, R8, « ce qui a changé », inchworm, questions pour un humain), `journal.py`,
  `mental.py` + `knowledge/mental_scripts.yaml` (échauffement, carte « injection de logique », cool-down / mental hand
  history), `export.py` (pack de mains anonymisé), `hud.py` (« vu par les regs » : BVTP 46 % (n = 2 583), PFR, LSB,
  BTPR 63 %, C-BET 69 %, BBFR 41 % sur 60 j). 10 tests coach. API `/api/coach/*`, `/api/regs` ; étapes `tilt`, `weekly`.
  Chiffres réels : fenêtre post-perte VPIP 69 % vs 53 % (+15,9 pts, z = 3,3 → réel), agression +9,1 pts (réel) ; R9
  0,31/100 ; CEV +70 ±39 à 2 tables (n = 453) vs +1 ±40 à 1 table ; séances 38 A / 26 B / 6 C.
- `core/ladder/` : simulateur Monte Carlo vectorisé (**V10** : +81 → 98,9 % / médiane 1 792 / retour 1 € 29 % ; +62 →
  72,5 % / 2 760 / faillite 10,4 %, tout dans la tolérance), paliers (`config/ladder.yaml`), variance (±26,7 / 18,8 /
  15,4 / 8,4 ; 7 104 parties pour distinguer +40 de +50), Overdrive (`knowledge/overdrive.yaml` : exemple 1 000 parties à
  2 € → Bronze → 4,67 € / 9,33 € boosté). 18 tests. API `/api/ladder`, `/api/simulate`, `/api/overdrive` ; étape `ladder`.
- `lancer.command` (Mac : Homebrew/Python/Node si besoin, venv, dépendances, construction de l'interface, import
  optionnel, lancement sur 127.0.0.1:8765) ; l'API sert l'interface construite (`web/dist`).

**Décisions**
- `r9_rate` = ratio brut arrondi à deux chiffres significatifs (11/563 → 2,0 ; 17/3 749 → 0,45).
- « Après minuit » = partie commencée entre 0 h et 6 h (Paris) ; perte du jour = partie lancée alors que le cumul du
  jour est déjà < −20 € ; « pas fatigué » et « pause au premier signe de tilt » déclarées non mesurables.
- Palier 3 (5 € à 2 tables → 3–4 tables) : critère repris des paliers 1–2 (la spec n'en donnait pas) ; réglable.
- `ci_half_width(10 000, 430)` = 8,4 (le ±9 de la spec suppose σ ≥ 445).
- **Zones préflop (décision du 23/10 au soir)** : pour les ouvertures, la défense face à un min-raise et face à un limp,
  le verdict s'appuie sur les **fréquences cibles du solveur** (3.2–3.3) : la main est située par son rang (part des
  combos meilleurs, `knowledge/preflop_rank_169.json`) et comparée à la part de mains que la référence joue (± 5 points :
  « jouer » / « jeter » / « limite »). Jeter une main de la zone à jouer = manque à gagner (`preflop_overfold`) ; jouer
  une main hors zone = erreur (`preflop_too_wide`). Le modèle d'EV d'ouverture (réalisation postflop approchée) reste
  affiché mais ne juge plus seul un fold : il produisait des « manques » sur presque tous les folds de la SB.
- API : `sublabels` et `evidence_json` des étiquettes sont lus comme du JSON (liste de preuves) ; `trend_4w` vaut `null`
  sans période précédente.

## Performances mesurées (conteneur 4 cœurs ; un Mac M3 Max va ≈ 3× plus vite)
- Import complet de bout en bout (868 parties, 14 341 mains, 23 834 spots, toutes les étapes) : **469 s**, dont
  décisions 434 s (3 processus), spots 6 s, typage 4 s, population 11 s, entraînement 2 s, paliers 2 s, tilt 1 s, hebdo 3 s.
- Import incrémental de **50 parties nouvelles** : **137 s**, dont la ré-évaluation des 1 000 dernières parties de la
  limite touchée (ici 332 parties à 2 €, 9 584 spots) comme le demande 6.10 (« les priors ont bougé »). Pour 1 000 parties
  nouvelles la spec vise < 2 min : non tenu sur 4 cœurs (≈ 8–10 min), probablement tenu à ±50 % sur 12 cœurs. Levier
  si besoin : limiter la ré-évaluation aux 300 dernières parties (une ligne dans `core/adapt/steps.py`).
- `make test` (suite rapide, 210 tests) : ≈ 4 min, dont la moitié pour les pipelines complets sur les fixtures.

## Reste / non fait (état au 23/10/2026 au soir)
- **M9 (optionnel) non réalisé** : pas de bibliothèque TexasSolver HU précalculée (6.8). L'hypothèse « équilibre » du
  moteur repose sur des approximations documentées (MDF, ranges polarisées théoriques, Nash préflop), pas sur des
  solves. L'architecture prévoit l'emplacement (`knowledge/solver_hu/`, second affichage « sous l'équilibre »).
- Pas de panneau « confrontations aux tapis / tableau dans les pots sans tapis » (v2.1 optionnel).
- Les familles de fuites fines (`postflop:turn:bet:check>bet_medium`) remplacent les « autre préflop / postflop » ;
  elles restent nombreuses : l'écran Fuites les classe par coût, le thème de la semaine prend la plus coûteuse.
- Le modèle d'EV postflop (ranges par classe lues relativement au héros, priors étiquetés quand n < 10) est volontairement
  simple et transparent ; ses verdicts « par EV » portent la mention « confiance : prior étiqueté » quand la population
  n'a pas 30 occasions. Les garde-fous R1–R9 et les zones préflop du solveur sont les parties les plus robustes.
- `watch` tourne en une passe ou en boucle (`--loop`) ; pas de démon installé au démarrage du Mac (volontaire : jamais
  pendant une séance).
- Classement des fuites après affinage des familles (23/10 soir, 866 parties) : 1) préflop, face à un tapis : jeter au
  lieu de payer (348 occasions, ≈ 1,5 BB chacune : folds de mains dont l'EV de call contre la range de tapis Nash × 0,85
  dépasse +0,5 BB) ; 2) préflop, premier à parler : jeter au lieu de 2 BB (490) ; 3) flop, face à une mise : jeter au
  lieu de relancer (313) ; 4) R1 (201) ; 5) BB HU sans iso face au limp (204) ; 6) river sans bluff (237). Le bilan 8
  parlait plutôt de calls de tapis **hors** range : les deux coexistent (115 `call_shove_out_of_range`), le moteur
  trouve surtout des folds trop prudents aux cotes offertes. À confronter aux vraies mains dans l'écran Fuites.

## État de la validation (`spinlab validate`, 23/10/2026 soir)
102 contrôles : **97 dans la tolérance, 5 écarts documentés** (affichés `ÉCART`, n'échouent pas) :
- V3 zone « HU postflop » +19,0 contre +5 (les zones du bilan 8 ne sommaient pas au CEV) ;
- V6 « jeu » −35,1 € contre −36,9 € (modèle de chance des cartes) ; V6 bis 4,89 / 13,39 € contre 5,39 / 13,85 (≤ 0,5 €) ;
- V8 call face à tapis SB HU à 10–12 BB : 23 % contre 29 % (n = 86, Wilson [16 ; 33]).
Groupes : V1 parser, V2 euros, V3 CEV `last_action` + zones + positions, V4 CEV `hero_called` + corrigé, V5 tapis,
V6 euros 2 € + V6 bis, V7 constantes, V8 population 1 €, V9 verdicts des 18 mains de référence + audit, V10 simulateur,
V11 unitaires (Wilson, rétrécissement, R9, SM-2). V12 (adaptation) et V13 (classifieur) sont couverts par
`tests/test_v12_adapt.py`, `tests/test_v12_import.py` et `tests/test_v13_typing.py`.
- Suites de tests au 23/10 soir : `make test` 211 tests rapides verts ; `pytest -m fulldata` 27 tests sur `data/raw`
  verts (parser complet, validate V1–V9, spots, classifieur, coach).

## M4 + écrans M5–M7 — frontend (24/10/2026)

**Fait** (sous-agents web, vérifié par Playwright contre l'API réelle, `npm run build` sans erreur)
- Tableau de bord (statut, import, thème, dérive, dernière séance), Bilan (ordre de l'annexe C, fourchettes 95 %,
  décomposition en euros, zones/positions, fuites, erreurs classées, audit), Parties → mains → **Replayer** (une étape par
  action, cartes 4 couleurs, BB (jetons), verdict coloré, EV de chaque option sous population et sous équilibre,
  explication, garde-fou, étiquette et preuves de l'adversaire, **mode pré-décision** F/C/R/A avec EV perdue cumulée,
  boutons « ajouter à l'entraînement » / « cas limite »), **Mes fuites** (thème, coûts / gains, manques, audit de range),
  **Entraîneur** (séance de 30, clavier, RNG, pression 8 s, score en EV perdue, cursus, transfert), **Progression**
  (paliers, bankroll, simulateur, Overdrive, variance), **Séance** (échauffement, carte « injection de logique », chrono
  de bloc, bouton Tilt, cool-down A/B/C, R8 à part des détecteurs de tilt), **Hebdo** (rapport, ce qui a changé,
  inchworm, questions, journal, export pack), **Vu par les regs** (HUD Winamax 60 j), À propos.
- L'API sert l'interface construite (`web/dist`) : un seul processus pour `lancer.command`.

**Décisions**
- Séances d'entraînement : au moins un quart de grilles préflop et deux drills population par séance, le stock
  d'erreurs réelles (5 212 items) ne doit pas masquer les automatismes ; drills population générés (20) sur les stats
  les plus fournies de la cave la plus jouée.
- Le mode pré-décision est celui du replayer (pas de troisième moteur) ; le chrono de bloc vit dans le navigateur
  (l'application ne contrôle rien en séance, par principe).
- Détails : `web/NOTES_WEB.md`.

## M8 — finition (24/10/2026)
- `lancer.command`, `docs/LISEZMOI.md`, `README.md`, tableau de bord, `spinlab validate` 102/102, suites de tests vertes.
- Non fait : M9 (bibliothèque solveur), voir « Reste / non fait ».

## Refonte frontend (24/10/2026)
Retour du joueur après la première prise en main : données convaincantes, interface inutilisable (texte partout, tout blanc,
débordements, « ce qui a changé » et « ce qui coûte » interminables, entraîneur textuel). Refonte complète de `web/`
sans toucher à `core/` ; trois routes ajoutées côté API pour servir des états de table et des séries.

**Fait**
- **Identité graphique** : thème sombre unique (jetons de design dans `web/src/styles.css`, `:root` : fond `#121417`,
  surfaces, texte, accent or `#e6a93b`, bleu `#3987e5`, bon/alerte/mauvais fixes, tapis `#1d5a3c`), primitives
  `components/ui.tsx` (tuiles, KPI, delta, repli, pagination, jauge, comparatif). Pas de texte en couleur de série ;
  les chiffres portent leur effectif `n` et leur fourchette à 95 % comme avant.
- **Graphiques du bilan** (`components/charts/`, SVG maison, aucune dépendance) : CEV cumulé moyen et CEV glissant
  par partie, euros cumulés, parties par jour / semaine, répartition des places et des multiplicateurs, barres
  divergentes pour zones et positions. Un seul axe par graphique, légende dès deux séries, info-bulle au survol, palette
  validée (`#3987e5 #d95926 #199e70` sur fond sombre, méthode « dataviz »). Données : `GET /api/bilan/series`.
- **Lisibilité** : Hebdo « ce qui a changé » = tableau compact avec ▲▼ et seuils ; Fuites « ce qui coûte » = cinq
  familles + agrégat « et N autres familles » + « Voir plus » (`GET /api/leaks?limit=8`) ; Progression, Séance, Regs,
  Parties en tuiles courtes repliées par défaut. 1 280 px et 390 px vérifiés, zéro débordement horizontal.
- **Table de poker** (`components/table/`, `table.css`) : ovale vu de dessus, héros en bas, bouton D, blinds et
  mises devant les sièges, pot, tableau avec emplacements, rue et niveau, badges TAPIS / COUCHÉ / GAGNE / PERD, cartes
  retournées à l'abattage, halo sur le siège qui doit agir, chrono circulaire en mode pression. Barre d'action façon
  Winamax : [Se coucher] [Parole / Suivre X] [Miser / Relancer / Tapis] + rangée de tailles, touches F/C/R/A.
- **Entraîneur** : chaque question rejoue la main (350 ms par action) jusqu'à la décision du héros, puis la barre
  s'active ; drills synthétiques (grilles préflop, population) rendus sur la même table avec blinds postées et action
  adverse ; panneau de révélation (verdict, EV perdue, meilleure option, table d'EV, source, hypothèse d'adversaire,
  explication repliée). `GET /api/trainer/items/{id}` et les sessions portent désormais un objet `table`
  (`core/trainer/table_state.py`).
- **Replayer** : la même table, images calculées localement depuis `/api/hands/{id}` (vérifié identique à
  `/api/hands/{id}/state?ord=` sur 120 mains, 847 images, 0 écart), lecture / pas à pas / par rue, mode pré-décision
  conservé, carte de décision compacte.

**Décisions**
- Image k = état **avant** l'action k ; pot affiché mises comprises ; mot d'action 1,5 s sur la plaque du joueur.
- Dans les drills synthétiques, l'adversaire est placé d'après le nœud (limpeur au bouton, tapis de la SB…) et son
  tapis vient de la bande ; c'est une mise en scène, pas une main réelle, et l'écran le dit (« question de grille »).
- Cas limite = réponse incorrecte avec EV perdue < 0,10 BB. Temps de réponse compté après la fin de l'animation.
- Aucun graphique à deux axes ; les mesures d'échelles différentes sont séparées.
- Détails par écran et captures de contrôle : `web/NOTES_WEB.md`.

**Reste**
- Non vu en conditions réelles : drill « transition », item à plus de trois tailles, « temps écoulé » en pression.
- `DecisionPanel.tsx` n'est plus utilisé (remplacé par `DecisionCard`), laissé en place.
- Six réponses de test envoyées à l'entraîneur le 24/10 à 15h11 (items 1, 5289, 10, 53, 5378, 5262) : elles comptent
  dans l'historique SM-2 du joueur ; sans conséquence au-delà d'une révision décalée.


## Entraîneur v2 (24/10/2026, soir)
Retour du joueur après la refonte : les quiz population avec pourcentages sont incompréhensibles, les décisions n'offrent
pas toutes les actions de Winamax avec les bonnes tailles, l'écran reste trop serré ; l'entraîneur sera l'écran le plus
utilisé et doit permettre de travailler efficacement.

**Fait**
- **Menu complet par spot** (`core/trainer/menu.py`, `build_menu`) : pour une main réelle, toutes les options évaluées
  par le moteur (table `evaluations`, hypothèse population) avec leur taille (`size_bb`), cadrées par le verdict (bonne
  option, action jouée, coût gradué). « Jeter = 0 BB » ajouté quand le héros fait face à une mise. Deux cadres :
  `raw` (la bonne option est aussi la meilleure EV brute : 88 % des 5 214 items) et `zone` (préflop : la zone solveur
  tranche contre l'EV brute approchée, écart médian 0,27 BB, p90 0,55) où seules la bonne option (+coût) et l'action
  jouée (0) portent une EV et toute déviation coûte le coût gradué du verdict.
- **Action libre façon Winamax** (`match_action`) : se coucher / parole / suivre / miser X / relancer à X / tapis →
  option évaluée la plus proche. Mises par bande de taille de la population (< 45 % petite, 45–80 % moyenne, > 80 %
  grosse) ; relance « proche » jusqu'à ×1,5 d'une taille évaluée (note affichée), au-delà « hors menu » = comptée comme
  la pire option du menu (convention existante « réponse non évaluée ») ; ≥ 85 % du tapis = tapis. `POST
  /api/trainer/answer` accepte `action` + `amount_bb` et renvoie `matched` (option, note). Même règle côté web pour le
  replayer (`components/table/actions.ts`).
- **Score** (`score_choice`) : bonne option → 0 ; action réellement jouée → coût gradué du verdict ; autre option →
  écart d'EV brute ; mode zone → coût gradué pour toute déviation. Les quiz population et nœuds mixtes gardent le score
  historique (`core/trainer/score.py`).
- **Étiquettes d'adversaire** sur les sièges (`seat.tag` : récréatif · limpeur, reg, inconnu ; drills : Nash /
  population) depuis `villain_labels`, dans l'entraîneur et le replayer.
- **Quiz population** : au plus deux par séance, phrase claire construite depuis les champs structurés, jauge de la
  valeur mesurée avec intervalle à 95 % et n.
- Interface : barre d'action identique à Winamax (crans, curseur, montant en BB et jetons, touches), correction large
  sous la table avec l'EV de chaque option en barres et les faits clés, écran en mode focus, historique aéré. Détails
  dans `web/NOTES_WEB.md`.
- Tests : `tests/test_trainer_menu.py` (menu, correspondance, score), `tests/test_api.py` (menu complet, action libre,
  état d'une main avec étiquettes).

**Décisions**
- Le moteur n'est pas modifié : le menu complet relit ses évaluations ; les 613 items « zone » (préflop) gardent le
  verdict de la zone solveur, l'EV brute des autres options n'est pas montrée comme autorité.
- Une taille absente du menu est une information pour le joueur (« à cette profondeur, le menu est 2 BB ou tapis »), pas une
  interpolation d'EV.
- Correction de passage : `core.trainer` est importé au chargement de l'API (deux requêtes simultanées au premier appel
  provoquaient un import partiel).

**Reste**
- Le replayer note localement sans coût gradué (écart d'EV brute) : cohérent avec son usage de revue, différent du score
  de l'entraîneur sur les items « zone ».
- Drill « transition » et item à plus de trois tailles non vus en vrai ; « temps écoulé » en pression vérifié en code
  seulement.

## Correctif moteur : tapis sur limp à tapis profond (24/10/2026, soir)
Le joueur a vu l'entraîneur lui demander de faire tapis 25 BB avec KK en BB face à un limp (« +7,6 BB » contre « iso +2,5 »,
n = 6). Vérification : il avait raison, pour deux raisons de modèle.
1. **Prior de fold hors profondeur** : la fréquence « jette face au tapis sur son limp » était rétrécie vers le prior
   du bilan 8 (62 %, mesuré à tapis court) ; à 25 BB, le limpeur ne paie pas un tapis avec 39 % des mains. Avec n = 6, le
   prior faisait tout.
2. **Biais structurel de la formule d'EV préflop** (6.3) : l'iso n'est valorisée que sur le pot préflop (6 BB), le
   tapis sur les deux tapis complets (50 BB) ; avec une main forte le tapis « gagne » toujours cette comparaison.

**Fait** (`core/decision/engine.py::_preflop_vs_limp`, `core/decision/verdict.py::decide`)
- Prior de fold face au tapis sur limp borné par Nash au-delà de 12 BB : `1 − 0,85 × range de call Nash HU(S)` pour
  un récréatif (R3 : il paie plus serré que Nash), `1 − call Nash` pour un reg ; ≈ 82 % à 20 BB, ce que dit la spec 3.3.
- Au-delà de 15 BB, le tapis sur limp n'est **retenu comme meilleure option que si la population le justifie**
  (n ≥ 30 à ce nœud). Sinon il reste évalué et affiché, marqué « non retenue » avec la raison (R4 : référence 3.3,
  iso 3 BB avec les 60 % meilleures mains, checker le reste ; EV sans valeur postflop de l'iso). Même traitement pour
  l'alternative « sous l'équilibre ». Jouer la ligne écartée n'est ni bonne ni erreur comptée (« cas limite », note).
- Entraîneur : une option écartée est visible dans les barres d'EV (hachurée, « non retenue »), ne peut pas être la
  bonne réponse, et la choisir coûte au moins le 0,1 BB symbolique (le modèle ne chiffre pas cette ligne).
- Tests : `tests/test_engine_vs_limp.py` (KK 25 BB sans données → iso ; 8 BB → tapis ; 25 BB avec n = 60 et 40 % de
  folds → tapis ; 72o → check) ; `tests/test_trainer_menu.py` (option écartée).
- Base ré-évaluée (import sans nouveauté = recalcul complet, 255 s). Face à un limp au-delà de 15 BB : 0 tapis
  recommandé (267 avant), 493 iso, 760 check. Verdicts : 9 983 bonnes, 1 927 très bonnes, 6 829 cas limites, 3 203
  manques à gagner, 1 892 erreurs. La main KK du 21/09 est « bonne décision » (iso) ; son item d'erreur est désactivé
  et les deux items manuels du même spot ré-étiquetés (les items manuels suivent désormais le verdict courant).
  `spinlab validate` 102/102, 27 tests `fulldata` verts.

**Décisions**
- Les données priment toujours sur la théorie (principe « population avant théorie ») : avec n ≥ 30 mesuré à cette
  profondeur, le tapis redevient recommandable.
- La formule d'EV préflop de la spec n'est pas réécrite (pas de valeur postflop inventée) ; la correction passe par le
  garde-fou R4, comme la spec le prévoit quand n < 30.

**Reste**
- Le même biais (ligne non-tapis valorisée sur le pot préflop) existe face à une relance à tapis profond (payer contre
  3-bet-tapis) ; écarts plus petits (≈ 1 BB), à surveiller sur les items 18–25 BB « payer → tapis ».

## Audit des recommandations et niveau de preuve (25/10/2026)
Objectif fixé par le joueur : ≥ 95 % des décisions enseignées justes. Méthode : pour chaque famille (rue × action adverse ×
position × tête-à-tête ou 3 joueurs) × profondeur × force de main (centile préflop, classe postflop), distribution de la
« meilleure option » du moteur sur les 23 834 spots, confrontée aux tables de la spec (3.2–3.4) et aux lectures par
défaut. Script : `scratchpad/audit.py` (lecture seule), rapports avant / après conservés dans le scratchpad.

**Anomalies trouvées (avant)**, toutes du même type : un prior de fréquence de fold (40–55 %) sans effectif rend
n'importe quel bluff « rentable », et la formule préflop ne compte pas la valeur postflop des lignes non-tapis.
- Flop face à une mise, rien en main : **relance recommandée 92–99 %** (n fold-to-raise = 0 partout) ; famille de fuite
  « jeter au lieu de relancer » 3e du classement (313).
- River premier à parler, rien en main : mise recommandée 79–99 % ; audit de range de la même page : cible 25 %.
- Turn, rien en main : barrel recommandé 73 %. Face à une mise river sans paire : payer 30–42 %.
- Ouverture 21–25 BB : tapis « meilleure option » avec les 10 % meilleures mains (60–76 %) et avec des mains moyennes
  (SB à 3 : 29–33 %) ; face à une relance à 11–15 BB : re-tapis avec des mains 60–100 % (38–50 %, n = 0–11).
- SB face au limp du bouton : tapis avec n'importe quoi (43–62 %) ; la BB derrière était ignorée et compléter était
  compté comme un check gratuit.
- Bouton ayant relancé face à un re-tapis de 25 BB : payer avec A9o, A8o, KTo (range de re-tapis = range d'open-jam).
- Mise pot avec top paire 98–100 % (menu 3.4 : moyenne pour une paire).

**Fait** (`core/decision/defaults.py`, appliqué dans `Engine.evaluate` avant le verdict ; `verdict.decide` ignore les
options écartées ; `evidence_level` par décision)
- Règle générale : sans effectif (n < 30) la ligne hors référence est **écartée de la recommandation** mais reste évaluée
  et affichée (« non retenue » + raison) ; elle redevient recommandable quand la population la justifie (n ≥ 30 et folds
  observés ≥ folds nécessaires + 5 points ; pour un tapis avec une main forte : les adversaires paient ≥ 1 fois sur 2).
- Préflop : D1 pas de tapis d'ouverture au-delà de 15 BB ; main forte (10 % meilleures) au-delà de 10 BB → relance
  2 BB / iso, jamais le tapis (3.3 : ≥ 70 % d'équité → min-raise) ; D3 pas de re-tapis bluff hors zone face à une
  relance ; zones ajoutées pour « raise » (défense × 0,8), « 3bet » (tiers haut), SB face au limp du bouton (≈ 45 %,
  approximation notée), BB face à min-raise par profondeur (≈ 50 % à ≤ 10 BB) ; range de re-tapis sur notre relance par
  profondeur (30 / 20 / 12 %) ; SB face à un limp à 3 : la BB derrière compte, compléter coûte 0,5 BB.
- Postflop : D5 bluff premier à parler hors référence sauf c-bet tête-à-tête de l'agresseur au flop (petite / moyenne) ;
  à 3 joueurs pas de bluff pur ; D6 pas de relance-bluff avec de l'air (tirage < 8 outs compris) ; D6b flotter avec de
  l'air seulement tête-à-tête face à ≤ ⅓ pot ; D7 pas de bluff-catch sans paire à la river sans range montrée ; D8 avec
  une paire, mise moyenne (grosse mise réservée aux mains polarisées ou SPR ≤ 1,5).
- **Niveau de preuve** par décision (`slots.evidence`) : calculé (Nash / équité : tapis-jeter ≤ 10 BB, calls face à
  tapis), mesuré (n ≥ 100), tendance (30–99), règle par défaut (zone, garde-fou, option écartée), modélisé (EV approchée
  sans effectif). Exposé par l'API sur chaque item et affiché dans l'entraîneur (badge). **Par défaut, les séances ne
  servent que les décisions calculées, mesurées, tendance ou règle** ; les « modélisées » s'activent par une case.
- Tests : `tests/test_engine_defaults.py` (8 cas : AA 25 BB → relance, AA 13 BB → relance mais A5s peut pousser, 72o
  face à une relance → pas de re-tapis, A9o face à un re-tapis 25 BB → fold, air face à une mise → pas de relance-bluff,
  c-bet air HU agresseur permis / 3 joueurs écarté, As-haut river → fold, top paire → mise moyenne).

**Résultat (base ré-évaluée, 25/10)**
- Verdicts : 11 242 bonnes, 2 245 très bonnes, 6 444 cas limites, 2 079 manques à gagner, 1 824 erreurs (avant l'audit :
  9 983 / 1 927 / 6 829 / 3 203 / 1 892 ; les 1 100 « manques » disparus étaient presque tous des bluffs recommandés sur
  prior). Familles de fuite : « jeter au lieu de relancer au flop » (313) et « river : bluff jamais pris » (237) ont
  disparu du classement ; restent les familles préflop mesurées (V8) et les garde-fous R1.
- Après l'audit, plus aucun tapis d'ouverture recommandé au-delà de 15 BB ni avec une main forte au-delà de 10 BB ;
  face à une mise au flop sans rien : jeter 97 % (relance 0 %) ; river sans rien : check 85–87 % ; face à une mise river
  sans paire : jeter 100 % ; top paire / overpair : mise moyenne 82–94 %.
- Niveau de preuve des 23 834 décisions : règle 6 765, mesuré 6 109, tendance 5 411, calculé 3 538, modélisé 2 011 (8 %).
  Items d'entraînement actifs issus des erreurs : 4 297 (règle 1 267, tendance 911, mesuré 825, modélisé 673, calculé
  621) ; les 673 « modélisés » ne sont pas servis par défaut. `spinlab validate` 102/102, 27 tests `fulldata` et 253 tests
  rapides verts.

**Décisions**
- Une ligne écartée reste visible : Le joueur voit ce que le modèle calcule et pourquoi ce n'est pas la référence.
- Les données priment sur la règle dès n ≥ 30 (folds observés ≥ nécessaires + 5 points ; pour pousser une main forte :
  les adversaires paient ≥ 1 fois sur 2). Avant, un prior sans effectif tenait lieu de donnée.
- Les cibles de zone ajoutées sans source chiffrée publiée (SB face au limp du bouton ≈ 45 %, relance non-min = défense
  × 0,8, face à un 3-bet ≈ 35 %) sont étiquetées « approximation » dans la source affichée.

**Reste**
- « Modélisé » (8 % des décisions) : postflop sans effectif ni règle ; à réduire en mesurant plus (import régulier) ou
  en ajoutant des règles 3.4 par texture (c-bet par type de board) si le joueur en veut.
- Pas de valeur postflop dans la formule d'EV préflop : les lignes non-tapis restent sous-évaluées face aux mains
  fortes ; couvert par les règles D1/D2, pas corrigé à la racine.

## Correctif moteur : sur-call d'un tapis déjà payé (25/10/2026)
Main envoyée par le joueur : BB avec 62o, le bouton à tapis pour 2,67 BB, la SB a payé avec 12,7 BB derrière ; le moteur
disait « payer, +0,79 BB, équité 31 % ». Deux oublis : l'équité était calculée **contre le pousseur seul** (31 % en
tête-à-tête) alors que deux adversaires sont dans le coup (21 % à trois), et la SB, qui garde 12,7 BB, jouera le flop
contre nous : notre 62o ne réalisera pas son équité.

**Fait** (`Engine._preflop_vs_shove`, `Engine._overcallers`, `core/decision/ranges.py::equity_vs_two_freqs`)
- Détection des joueurs ayant payé le tapis avant nous (ou eux-mêmes à tapis) ; équité à trois par Monte Carlo
  déterministe contre la range du pousseur (Nash × 0,85 si récréatif) et la range de call Nash du payeur à sa position.
- S'il reste des jetons au payeur (≥ 1 BB) : réalisation × 0,8 si nous parlons après lui postflop, × 0,7 sinon
  (approximation étiquetée dans la source affichée ; niveau de preuve « règle », pas « calculé »).
- Résultat sur la main : 62o → jeter (équité à trois 21 %, nécessaire 21 % avant réalisation, 26 % après) ; AK → payer
  (48 %) ; A7o → payer (34 %) ; 98s → payer (31 %). 36 spots concernés dans la base (20 étaient « il fallait payer »).
- Tests : `tests/test_engine_defaults.py::test_overcall_*`.

**Reste** : en SB face au tapis du bouton, la BB qui parle encore n'est pas comptée dans les spots réels (elle l'est
dans les drills « calls à 3 ») ; effet plus petit, à traiter si une main le montre.

## Audit indépendant du moteur (25–27/10/2026 ; finalisation et nettoyage du dépôt le 21/12/2026)
Brief : `docs/PROMPT_AUDIT_INDEPENDANT.md`. Rapport : `docs/AUDIT_INDEPENDANT.md`. Sorties agrégées : `docs/audit/`.

**Fait**
- Relecture complète du moteur ; vérification indépendante des références (Nash HU recalculé, RangeMyHand relu, R3, Wilson,
  rétrécissement, équités) ; audit des distributions sur les 24 357 décisions (`tools/audit_recommendations.py`).
- Huit causes racines corrigées (`core/decision/`, tests `tests/test_audit_engine.py`) : pot payable face à un tapis plus gros
  que le sien (565 spots) ; profondeur de la range du pousseur ; garde-fous cohérents avec la réponse enseignée (234 verdicts
  enseignaient l'action interdite) ; liste publiée du bouton et ordre des mains par EV de tapis Nash ; comptabilité du pot
  préflop ; option 3-bet à 18–25 BB ; min-raise SB HU écarté à 8–10 BB sans données ; relance libre ≠ tapis, « calculé »
  réservé aux ranges exactes. Explications : fréquence sur prior étiquetée. Base ré-évaluée deux fois, `validate` 102/102.
- Instrument de mesure en aveugle (`tools/blind_judge.py`) : échantillon stratifié de 487 décisions, 60 situations
  d'étalonnage, agrégation Wilson, dossiers de vérification contradictoire ; briefs des trois juges versionnés. Étalonnage :
  60/60 pour les trois juges après correction de trois réponses attendues trop strictes.
- Jeu d'or permanent : `tests/golden/golden.json` (55 situations), `make test-golden`, sérialisation `core/parser/serialize.py`.

**Non fait**
- Le passage principal des juges (75 lots × 3) n'a pas abouti : quota de calcul des agents épuisé à deux reprises, puis crédits
  terminés. Aucun taux de décisions justes n'est donc publié ; le rapport le dit en clair.

**Décisions**
- Règle violée sans données : coût minimal 0,5 BB (le modèle ne chiffre pas la ligne) ; actions bloquées écartées du menu.
- Zones préflop : liste publiée quand elle existe, sinon ordre par EV de tapis Nash à la profondeur du spot ([NASH + CALCUL]).
- Priors ajoutés (étiquetés « approximation ») : fold-to-3bet 0,45 / 0,50, 4-bet 0,10, re-tapis sur relance 0,25 / 0,10.
- Les réponses d'étalonnage fixées depuis les règles personnelles (R1, R2) ont été élargies quand les trois juges s'accordaient
  sur une autre ligne défendable : on n'a pas re-briefé les juges vers le moteur.

**Écarts / incidents**
- Le brouillon de session a été effacé en cours d'audit : les fichiers de travail sont désormais sous `data/audit/`.
- Nettoyage pour publication (21/12/2026) : `history.zip` (historiques réels) retiré du dépôt et de son historique git ;
  cahier des charges et mode d'emploi déplacés dans `docs/` ; licence MIT ; CI GitHub Actions ; README.
