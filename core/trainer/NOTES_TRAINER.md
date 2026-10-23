# NOTES — entraîneur (`core/trainer/`, `knowledge/curriculum.yaml`, `tests/test_trainer.py`)

Date : 2026-10-23. Aucun commit (l'orchestrateur commite). Format : **fait / décisions / ce qui attend les autres modules**.
Références : cahier des charges §7.4 (entraîneur), §3.9 (cursus), §3.7 (solveurs, coaching), §2 principe 7 (transfert),
test V11 (SM-2, entrelacement), tables `training_items` / `training_attempts` de `db/schema.sql`.

## Fait

| Livrable | Fichier | Contenu |
|---|---|---|
| SM-2 adapté | `sm2.py` | `next_schedule(interval, ease, reps, quality, now) → (interval, ease, reps, due_at)` : 1 → 3 → 7 → 14 → 30 j, échec → 1 j, facilité [1,3 ; 2,5] ; `quality_from_attempt(correct, response_ms, borderline, ev_lost_bb)` : bonne et rapide 5 / bonne 4 / cas limite 3 / mauvaise 1 (0 si ≥ 1 BB perdue) |
| Items | `items.py` | `TrainingItem` (+ `to_row` / `from_row`), générateurs : `drill_hu_push`, `drill_hu_call`, `drill_btn_push`, `drill_btn_open`, `drill_call_vs_shove` (HU / SB à 3 / BB à 3, référence Nash ou R3), `drill_iso_vs_limp`, `drill_transition` (20 → 15 → 10 BB), `drill_unequal_stacks`, `generate_preflop_drills` ; `from_verdict(spot_row, verdict_row)` ; `from_population_freq(Freq, …)` ; `manual_item` ; façade `NashBackend` / secours `RankBackend` |
| Séances | `scheduler.py` | `build_session(items_due, items_new, n=30, max_same_node_run=3, theme, seed)`, `interleave`, `pressure_batches(items, size=3)`, `unlock_status(attempts_by_category)`, `current_level`, `load_curriculum` |
| Score | `score.py` | `ev_lost(item, answer)`, `is_correct`, `grade(attempts)` (EV perdue moyenne, note A–D, série, temps), `transfer_table(drill_attempts_by_node, real_verdicts_by_node)`, `after_drill_question(item)` |
| Persistance | `store.py` | `save_items`, `due_items`, `new_items`, `record_attempt` (SM-2 + `training_attempts` + historique), `regenerate_from_verdicts`, `daily_stats`, `attempts_by_category`, `drill_attempts_by_node`, `real_verdicts_by_node`, `count_items`, `load_item` |
| Cursus | `knowledge/curriculum.yaml` | 5 niveaux (clé, nom, description, catégories, sources, drills, prérequis), critères de déblocage, paramètres de séance ; `version`, `date`, `source`, `label` |
| Tests | `tests/test_trainer.py` | 25 tests (≈ 2 s) : V11 SM-2, entrelacement 200 items / 5 nœuds, séance (thème ≈ 40 %, mélange dus / nouveaux, aucune série > 3), pression, déblocage (90 % **et** < 0,2 BB sur 200), EV perdue (normal / RNG / population / manuel), drills avec un **stub** de `core.nash` (`RankBackend(freq_fn=…)`) + un test sur le vrai `core.nash` (sauté s'il n'importe pas), `from_verdict`, population, manuel, store sur base temporaire |

## Décisions (non couvertes ou ambiguës dans la spec)

1. **Catégories du cursus** = clés texte stables (`preflop_auto`, `hu_preflop`, `hu_postflop`, `bvb_3way`, `exploit`), niveaux 1–5
   dans `curriculum.yaml` ; chaque niveau a pour prérequis le précédent (« ordre d'étude imposé », §3.9). La colonne
   `category TEXT` du schéma reçoit la clé.
2. **Nœud mixte** : la spec dit « fréquence ≥ 0,5 → action ; 0,2–0,8 → nœud mixte avec mode RNG ». Lecture retenue : 0,2 ≤ f ≤ 0,8 →
   mode `rng` (tirage 0–99 affiché, **tirage < seuil → action**, réponse stockée `action@fréquence`, ex. `shove@0.77`) ; sinon
   mode `normal` avec action si f ≥ 0,5. Les drills « garde-fou » (R3, iso, ouverture) sont toujours en mode normal
   (réponse 0/1 par construction).
3. **Convention d'EV** : BB, **jeter = 0** (§6.5, comme `core.nash`). Table d'EV par option :
   - SB HU tapis : `ev_push(cls, S, call Nash)` ; BB HU call : `ev_call(cls, S, push Nash)` — exacts (core.nash) ;
   - **bouton à 3** (pas d'`ev_push` à 3 dans `core.nash`) : approximation documentée dans `NashBackend.ev_push_btn` : adversaires
     traités l'un après l'autre avec les ranges de call de `nash_calls3.json`, équités tête-à-tête avec retrait de cartes
     (`core.nash.limp_shove.equity_vs_call_range`), sans sur-call ; pots 2S + 1 (SB paie), 2S + 0,5 (BB paie seule), +1,5 BB si les
     deux couchent. L'item porte `ev_note` ;
   - **calls à 3** : `eq × (2S + 1) − (S − 0,5)` en SB (BB couchée), `eq × (2S + 0,5) − (S − 1)` en BB seule, face à la grille du bouton ;
   - **R3** : réponse = appartenance à la grille (228 / 502 combos ; sous 6 BB « large » → Nash) ; EV calculée face à **0,85 × la range
     Nash** (prior `rec_shove_tighter_than_nash`, mains classées par EV de tapis via `push_ranking`), hypothèse affichée « adversaire
     inconnu traité en récréatif ». La réponse Nash est gardée dans `question["nash_answer"]` ;
   - **tapis sur limp** (≤ 10 BB) : réponse = repère prudent de §6.3 (tapis si EV > 0), EV du check prise à 0 (référence du repère) ;
     `fold_to_shove` mesuré accepté en paramètre ;
   - **iso face au limp > 10 BB** : aucune grille main par main publiée → EV approchée (fold à l'iso 26 % [JOUEUR], réalisation
     d'équité 85 % hors position, équité contre une main aléatoire de `preflop_rank_169.json`) ; la réponse est l'option de
     meilleure EV approchée, R4 (top 60 % → iso 3 BB) est stocké en recoupement (`r4_says`), pas comme vérité ;
   - **ouverture du bouton ≥ 16 BB** : liste GTO Gecko 25 BB de `preflop_3max.yaml` (`range_raise`), options « relancer 2 BB /
     jeter » (zéro limp) ; EV approchée 2 BB × (39 % − part de la main) faute de valeurs publiées ;
   - **secours sans `core.nash`** (`RankBackend`) : fréquences 0/1 par seuil de part de combos (rang 169 × pourcentages §3.3),
     EV ≈ 2 BB × (part du seuil − part de la main), étiquette « secours » — jamais présenté comme une grille Nash.
4. **Transitions de niveau** (§3.2) : bouton 20 → 15 → 10 BB = raise-or-fold (liste d'ouverture) → grille tapis/jeter RangeMyHand
   (à 11–15 BB, texte « approximation : le vrai arbre mélange 2 BB et tapis ») → push/fold. Même main (mêmes couleurs), items liés
   par `question["series"]`, gardés consécutifs et dans l'ordre par l'entrelacement. `position="SB"/"BB"` donne la même main à
   trois profondeurs en tapis/jeter HU.
5. **Tapis inégaux** : les trois tapis sont affichés (`stacks_bb`), le tapis effectif = **plus petit tapis avant de poster** (comme
   `core/parser/spots.py`), la grille est lue à ce tapis ; limité aux nœuds où c'est bien défini (BTN à 3, SB / BB HU).
6. **Profondeurs tirées** par `generate_preflop_drills` : tapis SB HU 3–10 BB (au-delà, min-raise / limp est le modèle, §3.3),
   call HU 3–20, bouton tapis/jeter 3–15, ouverture 16–25, calls à 3 3–20, iso 5–25. `n` est un minimum : une série de
   transition n'est jamais coupée.
7. **Clés de nœud** des drills au format de `spots.py` (`street|players|position|facing|band|size`, bandes `≤7 / 8–12 / 13–17 /
   18–25`, seuils 7,5 / 12,5 / 17,5) pour que le tableau de transfert joigne drills et vraies mains sur la même clé.
8. **Entrelacement** : glouton (on évite le dernier nœud et la dernière catégorie, puis on sert les plus fournis), 6 mélanges
   dérivés de la graine, **réparation par échanges locaux**, on garde l'ordre avec le moins de dépassements (nœud compté 10 ×).
   Contrainte nœud dure quand elle est satisfiable (10 items du même nœud → on relâche plutôt que d'échouer), catégorie douce.
9. **Séance** : ≈ 40 % sur le thème (révisions dues du thème d'abord, puis nouveaux du thème), le reste **hors thème** (30 % de
   nouveaux, 70 % de révisions par échéance), complété par l'autre source si l'une manque. Le thème est un texte libre cherché
   dans catégorie / clé de nœud / famille de fuite / type de drill / position / rue / étiquettes.
10. **Déblocage** : fenêtre = 200 **dernières** tentatives de la catégorie (≥ 90 % de bonnes réponses **et** EV perdue moyenne
    < 0,2 BB) ; « entrelacées » est garanti par construction des séances, pas vérifié tentative par tentative. Niveau 1 toujours
    débloqué ; un niveau est débloqué quand ses prérequis sont validés.
11. **Dus / nouveaux** : « dû » = item actif déjà tenté dont `due_at` est passé ; « nouveau » = jamais tenté (`NOT IN
    training_attempts`), les erreurs réelles servies avant les drills générés.
12. **Qualité SM-2 dérivée** : cas limite = bonne réponse sur un item dont les deux meilleures options sont à < 0,3 BB (même seuil
    que `core/decision/verdict.py`), ou `borderline=True` passé par l'appelant ; « rapide » = ≤ 4 s (pression : 8 s par spot).
13. **EV perdue** : nœud mixte → 0 si le tirage est respecté, sinon l'écart entre les deux options ; population et items sans
    table d'EV → 0 ou **0,1 BB symbolique** ; option hors table → écart avec la pire option.
14. **Note de séance** A–D dérivée de l'EV perdue moyenne (< 0,10 / < 0,20 / < 0,40 / au-delà), le 0,20 étant le seuil §3.9 ; le
    taux de bonnes réponses n'est qu'une information secondaire.
15. **Population** : valeur mesurée arrondie à 5 points, options valeur ± 15 (bornées 0–100), refus sous 30 occasions
    (« peu fiable ») ; source « population n = …, IC95 » ; catégorie `exploit` par défaut.
16. **Régénération** : erreur nouvelle → item ; meilleure option (ou table d'EV) changée → item ré-étiqueté (question, réponse,
    EV, catégorie), **historique et SM-2 conservés**, `previous_answer` gardé ; spot devenu `good` / `strong` → désactivé
    (réactivé s'il redevient une erreur). Accepte `(spot_row, verdict_row)` ou un dict joint `spots ⋈ verdicts`.
17. **Mes erreurs** : mode `predecision`, source « ta main du JJ/MM » (heure de Paris, depuis `played_at` si fourni, sinon « ta main
    (spot n) ») ; catégorie déduite du spot (`reg` ou famille de typage → exploitation ; préflop tapis/jeter → niveau 1 ; HU / 3 J).
18. **Statistiques quotidiennes** groupées par jour **heure de Paris**, conseil 50–100 mains/jour en texte.

## Ce qui attend les autres modules

- **Verdicts** (`core/decision` + pipeline) : `from_verdict` / `regenerate_from_verdicts` attendent les dicts décrits dans le
  brief ; la table d'EV est lue dans `verdict_row["ev_table_json"]`, sinon `slots_json["ev_table"]`, sinon reconstruite depuis
  `delta_ev_bb`. Un champ `played_at` dans la ligne spot (ou `features_json`) donne la date « ta main du 21/10 ».
- **Pipeline d'adaptation** (`core/adapt`) : appeler `regenerate_from_verdicts` après chaque import (V12 « les items se
  régénèrent ») et, pour les drills population, `from_population_freq(PopulationLookup(...).freq(...), …)` sur les nœuds du
  thème de la semaine.
- **Coach hebdomadaire** : le thème de la semaine est passé en texte à `build_session(theme=…)` ; le tableau de transfert prend
  `drill_attempts_by_node(conn)` et `real_verdicts_by_node(conn)`.
- **API / web** : séance = `build_session(due_items(conn), new_items(conn), theme)` ; pression = `pressure_batches` ; réponse →
  `ev_lost` / `is_correct` → `record_attempt` ; après un drill équilibre → `after_drill_question` ; niveaux → `unlock_status
  (attempts_by_category(conn))`.
- **`core.nash`** : une vraie `ev_push` à 3 joueurs remplacerait l'approximation `ev_push_btn` ; une grille main par main
  « 2 BB ou tapis » à 11–15 BB remplacerait l'approximation signalée des transitions.
