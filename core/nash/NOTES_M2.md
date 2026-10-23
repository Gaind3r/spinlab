# NOTES M2 — base de connaissances préflop (`core/nash/`, `knowledge/preflop_*.yaml`)

Format du journal : **fait / décisions / écarts chiffrés**. Date : 2026-10-23. Aucun commit : l'orchestrateur commite.

## Fait

| Livrable | Fichier | Contenu |
|---|---|---|
| Nash HU tapis/jeter calculé | `core/nash/hu_pushfold.py` → `knowledge/nash_hu.json` | point fixe 169 mains, S = 3..25 par 0,5 (45 profondeurs), `nash_hu(S)`, `ev_push`, `ev_call`, `hu_push_freq`, `hu_call_freq` (interpolés), exploitabilité par profondeur |
| Bouton à 3 (RangeMyHand) | `core/nash/btn3.py` | import du CSV, `btn_push_freq`, `btn_push_range`, `btn_push_pct`, `sb_hu_push_freq_rmh`, `ATTRIBUTION`, secours `btn_push_fallback` = 0,57 × HU |
| Calls à 3 | `core/nash/calls3.py` → `knowledge/nash_calls3.json` | SB vs tapis BTN (BB derrière), BB vs tapis seul, BB over-call ; S = 3..25 par 1 ; `source_used()` |
| Tapis sur limp | `core/nash/limp_shove.py` | `shove_over_limp_ev(cls, S, fold_to_shove=None)`, repère prudent + ajustement mesuré |
| Tables encodées | `knowledge/preflop_hu.yaml`, `knowledge/preflop_3max.yaml`, `core/nash/tables.py` | §3.2 / §3.3 en fréquences cibles par bande, table Nash de référence (HRC + RMH), R3 / R9, ratio de secours ; `target_frequencies(spot, S)`, `r3_call_range`, `r9_deep_shove_range` |
| Partagé | `core/nash/removal.py` | poids de retrait de cartes 169² et 169³ (W3 : 3,8 s, 19 Mo, calculé à la demande) |
| Tests | `tests/test_v7_nash.py` (29 tests), `tests/test_equity.py` (12 tests) | V7 Nash HU, RMH ±0,1, R3 228/502, cohérence calls à 3, tapis sur limp, YAML ; équité AA/KK, AKs/22, 34/44, `hand_class` |

Régénération des caches : `.venv/bin/python -m core.equity.engine` (matrice 169×169, **266 s**), `.venv/bin/python -m
core.nash.hu_pushfold` (**2,5 s**), `.venv/bin/python -m core.nash.calls3` (**343 s**). Les tests ne recalculent rien :
`pytest tests/test_v7_nash.py tests/test_equity.py` tourne en quelques secondes une fois les trois JSON présents.
(`python -m core.nash.calls3` affiche un `RuntimeWarning` de `runpy` parce que `core/nash/__init__.py` ré-exporte le module :
sans effet, le second exemplaire du module exécute `build_cache`.)

## Résultats chiffrés

### Nash HU calculé vs HRC (§3.3) — push / call en % des combos

| BB | calculé | HRC | écart | RMH (push) |
|---|---|---|---|---|
| 5 | 72,1 / 62,3 | 74,1 / 68,6 | −2,0 / **−6,3** | 72,2 |
| 6 | 68,9 / 54,5 | 70,1 / 59,6 | −1,2 / **−5,1** | 68,7 |
| 7 | 65,8 / 48,4 | 66,2 / 50,8 | −0,4 / −2,4 | 66,2 |
| 8 | 62,0 / 45,4 | 62,6 / 48,4 | −0,6 / −3,0 | 62,5 |
| 10 | **57,9 / 37,2** | 56,6 / 38,5 | +1,3 / −1,2 | 58,2 |
| 12 | 53,1 / 33,0 | 51,4 / 33,0 | +1,7 / 0,0 | 51,7 |
| 15 | 45,4 / 28,8 | 45,7 / 28,4 | −0,3 / +0,4 | 45,4 |
| 18 | 42,0 / 23,8 | 42,1 / 23,8 | −0,1 / 0,0 | 42,0 |
| 20 | 40,0 / 21,7 | 40,9 / 21,7 | −0,9 / 0,0 | 40,4 |
| 25 | 36,3 / 17,3 | — | — | 35,3 |

- **V7 (10 BB : push 58 ± 2, call 37 ± 2) : 57,9 / 37,2 → OK.** Le push calculé suit la colonne RangeMyHand à ±0,2 point
  de 5 à 10 BB (même convention de tapis), ce qui confirme le modèle.
- Exploitabilité maximale de l'équilibre : 0,0014 BB par main distribuée (S = 23) ; < 0,0001 sur la plupart des profondeurs.

### RangeMyHand bouton à 3 (pondéré par combos) : 40,3 / 38,5 / 36,2 / 34,7 / 33,0 / 30,3 / 26,0 / 22,3 / 19,8 / 16,1 % à
5 / 6 / 7 / 8 / 10 / 12 / 15 / 18 / 20 / 25 BB — exactement les valeurs de la spec (test ±0,1). Secours 0,57 × HU :
41,1 / 35,4 / 33,2 / 30,1 / 26,0 % à 5 / 8 / 10 / 12 / 15 BB, soit ±0,8 point de la vraie grille.

### Calls à 3 face au tapis du bouton (chip EV, tapis égaux ; % des combos) — génération **342,6 s** (23 profondeurs,
raffinement Monte Carlo compris ; sans raffinement ≈ 3 s par profondeur), gain max par déviation unilatérale = 0

| BB | BTN pousse (RMH) | SB paie (BB derrière) | BB paie, SB couchée | BB over-call | mains raffinées SB + BB |
|---|---|---|---|---|---|
| 3 | 55,4 | 54,4 | 97,3 | 86,4 | 120 + 82 |
| 5 | 40,3 | 31,5 | 45,7 | 39,1 | 67 + 117 |
| 8 | 34,7 | 22,5 | 29,4 | 17,8 | 29 + 69 |
| 10 | 33,0 | 18,4 | 24,3 | 13,1 | 24 + 47 |
| 12 | 30,3 | 16,1 | 19,9 | 11,2 | 18 + 30 |
| 15 | 26,0 | 13,0 | 16,4 | 6,9 | 14 + 22 |
| 20 | 19,8 | 9,2 | 11,2 | 5,6 | 7 + 11 |
| 25 | 16,1 | 7,5 | 8,3 | 4,2 | 4 + 6 |

À 10 BB : SB paie 22+, A2s+, A7o+, KTs+, KJo+, QTs+ ; BB seule ajoute A2s–A6o, K9s, KTo, QJo, JTs ; BB over-call = 44+,
A9s+, ATo+, KTs+, KQo, QTs+, JTs, T9s. **Sous 8 BB la BB paie plus large que le bouton ne pousse** (45,7 % contre 40,3 % à
5 BB, 97 % à 3 BB) : c'est la cote du pot (2S + 0,5 à gagner pour S − 1 à risquer), pas une anomalie ; le test de
cohérence `test_calls3_coherence` ne compare donc call BB et push BTN qu'à partir de 8 BB (la SB, avec la BB derrière,
reste plus serrée que le bouton à toutes les profondeurs).

### Tapis sur limp à 8 BB (repère prudent, le limpeur paie avec le call Nash HU 45,4 %) : AA +3,5 BB, KK +3,1, A5o +1,1,
K7o +0,7, T9s +0,5, 72o −0,45 ; avec fold-to-shove mesuré 0,3 : 72o −1,68 (test), K7o −0,09.

## Décisions (non couvertes ou ambiguës dans la spec)

1. **Point fixe HU** : « amortissement 0,5 » appliqué tel quel pendant 60 itérations, mais à pas constant les mains
   indifférentes oscillent en cycle de période 2 (ex. 84s à 10 BB) : on enchaîne une **moyenne de jeu fictif** (pas 1/k)
   jusqu'à exploitabilité < 1e-4 BB/main, puis un polissage (|EV| > 0,003 BB → stratégie pure). Les mains mixées
   restantes sont celles d'EV ≈ 0 (à 10 BB : 84s 39 %, Q7o 98 %, T7o 25 %, 43s 30 %).
2. **Convention d'EV** : toutes les EV de `core/nash` sont en BB **relatives au jet** (jeter = 0, on pousse/paie si EV > 0),
   conformément à §6.5 (« jeter : 0 »). `ev_push` inclut donc le +0,5 BB de la blinde sauvée, `ev_call` le +1 BB.
3. **Équité à 3 joueurs (calls3)** : le calcul exact des 169³ triplets est hors de portée en Python pur (≈ 800 000 triplets
   utiles × Monte Carlo). Choix : approximation fermée depuis la matrice HU + **raffinement Monte Carlo exact à la
   frontière** :
   - candidats comparés à 900 triplets exacts (Monte Carlo 25 000 tirages, 2 combos par triplet) : produit normalisé
     RMSE 7,9 points ; « équité HU moyenne × ⅔ » 6,4 ; produit^0,6 5,3 ; formule « union » retenue
     (P(a gagne) = 1 − l_b − l_c + P(perd contre les deux), P(perd contre les deux) interpolée entre indépendance l_b·l_c
     et borne comonotone min(l_b, l_c) avec λ = ((l_b + l_c)/2)^0,5, parts normalisées à 1) **RMSE 4,6 points**, erreur
     maximale 23 points sur les triplets dominés du type A8s / T6s / T6o.
   - erreur **agrégée** sur des ranges réelles (S = 10, héros vs grille BTN RMH 33 % ∧ range de call 37 %) : AA +0,5,
     QQ −1,1, 88 0,0, 55 +0,1, AKs +0,3, AJo +1,0, A8s +0,5, KQo −1,6, KTs −1,9, QJs −3,2, T9s −3,5, 76s −2,8, J8o −1,1,
     K9o −0,1 point : biais négatif sur les connecteurs / broadways assortis.
   - d'où le raffinement : pour les mains à moins de 0,6 BB (SB) ou 0,045 × 3S BB (BB) de la frontière, équité exacte par
     Monte Carlo (16 000 tirages, graine fixe, σ ≈ 0,4 point) contre les deux ranges courantes, puis nouveau point fixe
     avec la correction d'équité. À 10 BB : 24 mains SB + 47 mains BB raffinées ; SB call 18,1 → 18,4 %, BB over-call
     11,6 → 13,1 % (les connecteurs assortis rentrent dans l'over-call).
   - précision finale : mains frontière exactes au bruit Monte Carlo près (±0,4 point d'équité ≈ ±0,12 BB à 10 BB,
     ±0,3 BB à 25 BB) ; mains loin de la frontière : approximation (sans conséquence sur la décision).
4. **Modèle des calls à 3** : tapis égaux S (pas de side pot), bouton = grille RMH figée (fréquences mixtes comprises),
   BB seule conditionnée au fold de la SB (retrait de cartes inclus), BB over-call conditionnée au call de la SB, SB
   conditionnée au tapis du bouton. Pots : SB payée + BB couchée = 2S + 1 ; BB seule = 2S + 0,5 ; trois à tapis = 3S.
   Le re-tapis de la SB est identique au call (tapis égaux).
5. **Tapis sur limp** : formule de la spec reprise littéralement (`EV = fold × 2 BB + (1 − fold) × (équité × 2S − S)`).
   Elle mélange deux références (gain du pot entier sur fold, résultat compté depuis le tapis avant de poster sur call :
   1 BB plus pessimiste que l'EV de décision exacte sur la branche call) : c'est bien un **repère prudent**, documenté dans
   la docstring. `fold` par défaut = 1 − P(call | notre main) avec la range de call Nash HU et le retrait de cartes.
6. **YAML** : bandes `[stack_min, stack_max[` ; la bande la plus étroite qui contient S l'emporte, ce qui permet d'encoder
   les points « 13 BB », « 15 BB », « 8,5 BB » dans leur bande générique. Lecture de « 8,5 BB : 36,2 / 44,3 / 19,5 » comme
   limp 44,3 / tapis 36,2 / fold 19,5 (seule lecture compatible avec « limp 45–60 / tapis 22–36 / fold 15–20 »). La
   cellule « ≈ ⅓ des mains jouées » de la SB à 20–25 BB est ambiguë : encodée `fold: 33` avec le texte source en note.
7. **R3 / R9 et ratio 0,57** placés dans `knowledge/preflop_3max.yaml` (`guardrails`, `btn_pushfold`) plutôt que dans
   `config/rules.yaml` (dossier d'un autre agent) ; `tables.r3_call_range(villain_bb)` rend `None` sous 6 BB (« large »,
   pas de grille fixe). Bornes : > 10 BB → 228 combos ; 6 ≤ BB ≤ 10 → 502.
8. **Interpolation** : linéaire entre pas (0,5 BB pour le HU, 1 BB pour RMH et calls3), bornage en dehors des grilles
   (S < 3 → 3 ; S > 25 → 25 ; RMH 1..25).
9. `knowledge/equity_169.json`, `nash_hu.json`, `nash_calls3.json` sont des fichiers **dérivés** (étiquette
   `[CALCUL]` / `[NASH + CALCUL]`, `version`, `date`, `method`) versionnés pour que `make test` reste rapide.

## Écarts avec la spec (chiffrés)

- **Call HU à tapis court plus serré que HRC** : −6,3 / −5,1 / −2,4 / −3,0 points à 5 / 6 / 7 / 8 BB (push dans ±2).
  Le modèle (call si équité > (S − 1)/(2S) face à la range de tapis, retrait de cartes, équités Monte Carlo 20 000
  tirages) est le modèle standard et redonne exactement la colonne RangeMyHand pour le push ; la colonne « BB HU paie »
  HRC de la spec vient d'une table dont la convention à tapis court n'est pas identifiable (tapis après blindes ou antes
  changeraient le seuil). Dès 10 BB l'écart est ≤ 1,2 point. Le test `test_nash_hu_trend_vs_hrc` applique ±3 au push
  partout et ±7 au call sous 10 BB, ±3 au-dessus.
- Push HU à 10–12 BB **plus large** que HRC de +1,3 / +1,7 (identique à RangeMyHand à ±0,2 / ±1,4) : dans la tolérance.
- Pas de ranges de call RMH : les calls à 3 sont du calcul propre (`source_used()` l'affiche) ; comparaison au calculateur
  HRC gratuit non faite (hors ligne).
