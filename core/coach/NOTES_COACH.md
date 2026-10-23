# NOTES — coach (tilt, R8, hebdo, journal, mental, export) — 23/10/2026

Modules : `core/coach/tilt.py`, `weekly.py`, `journal.py`, `mental.py`, `export.py`, `knowledge/mental_scripts.yaml`,
tests `tests/test_coach.py` (10 tests, < 5 s hors `fulldata`). Rien de modifié ailleurs (`__init__.py` : exports ajoutés
sans retirer ceux qui existaient). Aucun commit.

## Décisions

### Détecteurs de tilt (`tilt_report`, 6.6) — [SCIENCE], séparés de R8
- **Deux blocs distincts** : `tilt_report` (littérature + R9 + proxies, étiquette `[SCIENCE]`) et `r8_report` (règles
  personnelles, étiquette `[COACH] … règles personnelles, pas de la science`). Le rapport hebdo les affiche dans deux
  sections séparées.
- **Verdict seulement à ≥ 100 occasions poolées** (`MIN_POOLED`) ; en dessous, le texte dit « pas de verdict (n < 100) »
  et donne quand même les chiffres avec leurs n. Pour l'état de séance (deux groupes), il faut en plus ≥ 30 parties de
  chaque côté (règle « peu fiable sous 30 »).
- (a) **Fenêtre post-perte** : colonne `spots.post_loss_window` telle qu'elle est remplie à l'import (12 mains après une
  main perdue ≥ 20 BB, **dans la même partie** : la liste `prev` est remise à zéro par tournoi dans `step_spots`). Sur la
  base réelle cela donne 146 spots / 108 mains : la plupart des pertes ≥ 20 BB sont des éliminations (79 mains, dont 27
  seulement suivies d'autres mains). VPIP = par main (au moins une action volontaire préflop parmi call/limp/complete/
  relance/tapis) ; agression = bet/raise (`bet, raise, minraise, 3bet, iso, shove, checkraise, donk`) parmi toutes les
  décisions volontaires ; taux de tapis d'ouverture = `shove` parmi les spots préflop `facing ∈ {nothing, limp}`. Test z
  à deux proportions (erreur-type poolée), « écart réel » si |z| > 1,96.
- (b) **Décision suivant une main perdue > 1 BB** (Haaf et al.) : la **première** décision de la main qui suit (même
  partie, `idx − 1`), comparée à la première décision des autres mains ; part de `mistake` (z) et delta_ev moyen (±1,96 σ/√n).
- (c) **État de séance** (Eil & Lien) : séances = `build_sessions` (écart > 45 min) ; cumul € **avant** la partie
  → « en perte » / « à zéro » (première partie) / « en gain » ; CEV = Σ(`hero_result_chips − luck_hero_called`) des mains
  du tournoi. Différence de moyennes avec erreur-type combinée, pas de lecture causale. « Arrêt après un gain/une perte » =
  dernière partie de chaque séance gagnée ou non, comparée au taux de victoire général (n = nombre de séances).
- (d) **R9** : spots préflop, `facing ∈ {nothing, limp}`, `action_taken = shove`, `eff_stack_bb > 15`, classe 169 hors
  `77+, AJs+, AJo+, KQs, KQo` (`core.decision.rules.in_range`). Dénominateur = **toutes les mains** des tournois du
  périmètre (c'est le ratio brut des bilans : 11/563). `r9_rate` rend le ratio arrondi à **deux chiffres significatifs**,
  comme le cahier des charges l'écrit (11/563 → 2,0 ; 17/3 749 → 0,45) ; un arrondi « à 0,05 près » donnerait 1,95.
  Signal par séance seulement si ≥ 100 mains dans la séance et taux ≥ 2,0/100 ; « base » = toute la base (toutes caves,
  toutes dates) en plus des deux repères de `config/rules.yaml`.
- (e) **Proxies** : unité = la partie (σ ≈ 430) ; tranche de minute = minute de séance **au début de la partie** ;
  tables = max de `spots.tables_open` sur la partie ; heure = heure de Paris du début. Intervalle ±1,96 σ/√n avec σ
  estimé sur le groupe ; « réel » seulement si la moyenne générale est hors de l'intervalle du groupe **et** n ≥ 10.
  Rappel σ ≈ 430 affiché dans tous les blocs.

### R8 (`r8_report`, `store_sessions`)
- Séances reconstruites par `build_sessions` sur tous les tournois non ignorés (les parties coupées comptent pour la durée
  et les tables, pas pour € / CEV).
- « Pas après minuit » = partie **commencée** entre 0 h et 6 h Paris (même convention que `spots.after_midnight`).
- « Perte du jour > 20 € » : cumul € par date de Paris ; la séance est en infraction si une partie a été **lancée alors
  que le cumul du jour était déjà sous −20 €** (continuer après le plafond, pas l'atteindre). Jamais atteint sur la base
  réelle (pire journée : −12 €, 10/10).
- « Deux éliminations sur coolers en < 10 min » ≈ deux parties perdues dont la dernière main est un tapis perdu avec
  équité ≥ 60 % (`hands.allin_equity`, `allin_won = 0`), séparées de ≤ 10 min, **suivies d'une partie lancée moins de
  10 min après la seconde** (la règle demande une pause ; avec deux tables ouvertes, la partie suivante démarre dans la
  minute, donc la règle est stricte : 10 séances sur 70 la cassent).
- Note A/B/C = nombre de **règles distinctes** enfreintes (0 / 1 / ≥ 2), pas d'occurrences. « Pas fatigué » et « pause au
  premier signe de tilt » ne sont pas mesurables et sont listées comme telles.
- `store_sessions` : clé = `start_at` (ISO) ; met à jour `rules_json`, `tilt_signals_json`, `grade`, conserve `note` et
  `mental_json` ; idempotent.

### Rapport hebdomadaire (`weekly_report`, `save_weekly`, `last_weekly`)
- Semaine ISO en **heure de Paris** (lundi 00:00 → dimanche 23:59:59) ; défaut = dernière semaine complète ;
  `"courante"` / `"current"` = semaine en cours.
- Thème : si le pipeline a écrit `settings.theme_current` (étape `leaks_theme`, avec `since`, `previous`,
  `previous_since`), on le reprend ; sinon `choose_theme` avec le thème du dernier rapport comme `previous`.
- **Transfert** (`transfer_report`) : filtre de **situation** par famille (`FAMILY_FILTERS`, toutes les occasions du
  nœud, pas seulement les erreurs) ; familles sans filtre → nœuds (`node_key`) où la famille a déjà été attribuée.
  Avant = les 56 jours précédant le début du thème ; après = depuis le début. Mesures : erreurs de la famille pour 100
  parties et delta_ev moyen par occasion, n des deux côtés ; « mesurable » si ≥ 10 occasions de chaque côté.
- Audit de range sur les 8 semaines glissantes (il faut n ≥ 30 par nœud), dérives sur la cave la plus jouée de la
  semaine, palier via `core.ladder.progress_report` avec les 1 000 dernières parties de chaque cave et les tables des
  proxies ; bankroll lue dans `settings.bankroll_eur`, sinon 150 € (valeur du simulateur) avec une note explicite.
- **« Ce qui a changé »** = diff avec le dernier rapport stocké (quel que soit sa semaine) : fuites apparues/disparues
  et variation en jetons/100 (seuil d'affichage 0,5), part rec/reg par cave (`villain_labels`, toute la base), CEV cumulé
  et fenêtre 60 j (corrigés des cartes). Premier rapport → listes vides et `note = « premier rapport : rien à comparer »`.
- Inchworm : séances des 30 jours avant la fin de la semaine, 3 pires / 3 meilleures en CEV total, avec note et
  infractions R8 ; rappel σ ≈ 430.
- Trois questions par gabarit, chacune avec un n ; candidates dans l'ordre : stat de population (fold) du nœud du thème
  (n ≥ 30), audit hors cible, dérive, pire séance du mois, tables, fuite la plus chère, volume.
- Aucun `None` dans les textes : `_fmt`/`_pct` rendent « — » ; test qui parcourt toutes les chaînes du rapport.

### Journal, mental, export
- `journal` : genres `hypothese / drill / relance / mental / note` ; `theme_timeline` prend le début du thème dans
  `theme_current`, sinon la première entrée du thème, sinon 28 jours, et appelle `transfer_report`.
- `mental` : scripts dans `knowledge/mental_scripts.yaml` (version, date, `[COACH]`, sources Tendler & Carter, Roe, bitB,
  détecteurs `[SCIENCE]`). « Fuites corrigées » = familles dont `trend_4w > 0` avec des erreurs dans la fenêtre
  précédente (deux fenêtres de 28 jours nécessaires). Rappel = familles/nœuds des items d'entraînement actifs (par
  échéance), complétés par les familles de fuites ; jamais les items eux-mêmes. Carte de logique : `settings.logic_card`,
  défaut du YAML ; `save_cooldown` écrit `sessions.mental_json` (réponses, note, historique des 20 derniers), crée la
  séance si absente (la note R8 n'est écrasée que dans ce cas).
- `export_pack` : sélection = pires erreurs (`delta_ev_bb` max par main), par famille si donnée ; anonymisation par
  siège (« Héros », « Joueur 1/2 ») y compris dans `explanation_text` et `evidence_fr` ; cartes telles que stockées
  (`Ah Kd`) ; question ouverte par famille, sinon par rue.

## Chiffres sur la base réelle (868 tournois, 23 834 spots, lecture seule, recalcul en cours en arrière-plan)
- Fenêtre post-perte : 146 spots / 108 mains. VPIP 69 % (n = 108) vs 53 % (n = 12 923), +15,9 points, z = 3,29 → réel ;
  agression 47 % (n = 146) vs 38 % (n = 23 688), +9,1 points, z = 2,26 → réel ; tapis d'ouverture 48 % (n = 82) vs 22 %
  → pas de verdict (< 100).
- Décision après une main perdue > 1 BB : 6 % d'erreurs (n = 2 060) vs 6 % (n = 10 971), z = −0,8 → rien.
- État de séance : CEV +72 en perte (n = 376) vs +9 en gain (n = 334), écart +63 → hors intervalle (à lire comme une
  différence de moyennes, pas une cause). Arrêt après gain : 26 % (n = 68 séances) vs 36 % de victoires → pas de verdict.
- R9 : 45 / 14 315 = 0,31 / 100 (normal) ; 1 séance ≥ 2,0 / 100 sur ≥ 100 mains (22/09 : 4/178 = 2,2).
- Proxies : CEV +1 ±40 à 1 table (n = 391), +70 ±39 à 2 tables (n = 453), +105 ±168 à 3–4 tables (n = 22) ; aucun écart
  hors intervalle (moyenne +40 ±28, n = 866).
- R8 : 70 séances, 38 A / 26 B / 6 C ; infractions : après minuit 15, pause coolers 10, durée 10, tables 3, perte du jour 0.

## Reste / limites
- La fenêtre post-perte ne traverse pas les parties (choix de `step_spots`) : une variante « séance entière » serait
  plus fidèle à Smith et al. mais demanderait de recalculer la colonne ; non fait pour ne pas toucher `steps.py`.
- Les erreurs des étapes `leaks_theme` / `training` / `ladder` vues pendant les tests (`timezone` non importé dans
  `core/adapt/steps.py`, en cours de modification par un autre agent) ne sont pas de ce périmètre ; `weekly_report` ne
  dépend pas de ces étapes (il recalcule le thème si `theme_current` est absent).
- `cli/main.py weekly` et les routes API ne sont pas branchés ici (hors périmètre de fichiers) : `format_weekly(report)`
  est prêt pour le CLI.
