# SPINLAB — Cahier des charges v2 (22 octobre 2026)

Plateforme personnelle d'analyse et d'entraînement pour l'Expresso Winamax (Spin & Go à 3 joueurs, 500 jetons, 25 BB de départ). Ce document est écrit pour l'agent Claude Code qui va construire l'application. Il remplace la v1.1 et tout brief oral. Lis-le en entier avant d'écrire une ligne de code.

La v2 intègre deux recherches documentaires (« Apprentissage des pros Expresso » et « Ce qui fait gagner en Expresso », 2 rapports, ~250 sources) et quinze analyses des historiques du joueur (bilans 3 à 15b). Chaque chiffre de stratégie porte son étiquette : [NASH] équilibre tapis/jeter calculé ; [SOLVEUR] sortie de solveur publiée ; [COACH] avis de pro ; [MARKETING] page de vente ; [SCIENCE] étude publiée ; [OFFICIEL] page Winamax ; [JOUEUR] mesuré sur les mains du joueur ; [CALCUL] arithmétique vérifiée ici.

---

## 0. Pour l'agent : lis ça d'abord

**Qui est l'utilisateur.** Le joueur, étudiant ingénieur (data/IA), Mac M3 Max, joue les Expresso sur Winamax sous un pseudo (anonymisé ici), aux caves de 1 € et 2 €, sur 2 tables, 1 à 2 h par jour. Bankroll : non publiée. Au 21/10 : 813 Expresso et 13 385 mains depuis le 20/07/2026, analysés quinze fois par Claude ; ces chiffres servent de **tests de validation** (section 8).

**L'enjeu.** Le joueur veut monter de limite le plus vite possible : 5 € d'ici fin janvier 2027, puis 10 € sur 4 tables. Il n'a pas de coach et n'en veut pas. Cette plateforme doit faire ce qu'un stable fait pour ses joueurs : lui montrer, chiffres à l'appui, ce qui lui fait perdre et gagner des jetons ; l'entraîner dessus jusqu'à ce que les bonnes décisions soient automatiques ; décider quand il monte ; et **continuer à apprendre toute seule à chaque nouvel import de parties**. Il a 250 € de crédits Claude qui expirent dans 14 jours : tout doit être livré, testé et utilisable dans ce délai.

**Les cinq contraintes dures.**
1. **Zéro IA à l'exécution.** Pas d'appel à un modèle de langage dans l'application. Les explications sont des gabarits remplis avec des chiffres calculés. Tout tourne hors ligne, sur Mac, après la fin des crédits.
2. **Jamais pendant le jeu.** Aucune fonction ne lit l'écran, le client Winamax ou les fichiers pendant une séance. Winamax traite l'aide en temps réel (RTA) comme une fraude : fermeture définitive du compte et saisie du solde (cas documenté en 2023, ≈ 39 000 € saisis, détection par recoupement avec GTO Wizard) [OFFICIEL/FORUM]. L'application sert **avant** (échauffement, entraînement) et **après** (import, bilan, revue).
3. **Tout chiffre est calculé, traçable et accompagné de son effectif.** Chaque recommandation affiche sa source (équité, stat de population avec `n`, référence Nash/solveur, règle), l'EV de chaque option et l'hypothèse d'adversaire utilisée. Jamais « c'est une erreur » sans chiffre, jamais `fold 61 %` sans `(n = 18)`.
4. **Validé contre les bilans existants** (section 8). Sans ça, rien n'est « fini ».
5. **Adaptatif par construction.** Toute statistique, tout prior, tout seuil est recalculé à chaque import, par limite, par bande de tapis effectif et par type d'adversaire. Rien n'est codé en dur qui devrait venir des données (section 6.10).

**Première action.** Demander au joueur le zip de tous ses historiques Winamax (depuis le 20/07/2026) et l'emplacement du dossier d'export sur son Mac. Lire trois fichiers d'historique et trois fichiers de résumé à la main avant d'écrire le parser (section 5.1).

**Comment travailler.** Un jalon à la fois (section 9), tests d'abord, commit à chaque jalon, pas de refonte globale. Blocage > 2 h : noter dans `NOTES.md`, contourner, continuer.

---

## 1. Contexte et objectif

### 1.1 Où en est le joueur (données au 21/10/2026)

| Mesure | Valeur | Source |
|---|---|---|
| CEV à 1 € depuis le 08/10 (229 parties) | +81 brut (fourchette 95 % : +24 à +138) ; +62 corrigé des cartes reçues | bilan 8 [JOUEUR] |
| CEV à 2 € (292 parties) | +10 corrigé ; ±23 = un écart-type (≈ ±46 à 95 %) | bilan 15b [JOUEUR] |
| Point mort Expresso, toutes limites 1 € → 250 € | **+38 jetons/partie** (variantes +37,6 / +38,0 / +40,7, annexe A) | [OFFICIEL + CALCUL] |
| Tapis : gagnés / attendus (au 15/10) | 630 / 638 sur 1 293 all-in | bilan 8 [JOUEUR] |
| Adversaires distincts (au 15/10) | 979, dont 889 vus une seule fois | bilan 8 [JOUEUR] |
| Effet du nombre de tables (15/10) | 2 tables : CEV +35 (26 parties) ; 3–4 tables : −92 (7 parties) | bilan 9 [JOUEUR] |
| Zones depuis le 08/10 (jetons/partie) | HU préflop +41 ; 3J postflop +26 ; 3J préflop +6 ; HU postflop +5 ; pots limpés −11 | bilan 8 [JOUEUR] |
| Règles de séance en vigueur | 2 tables max ; 2 h max ; pas après minuit ; pas fatigué ; plafond −20 €/jour ; pause au premier signe de tilt ; 10 min de pause après deux éliminations sur coolers en < 10 min | bilans 9, 15 [JOUEUR] |

Deux conventions à connaître. Les bilans 3 à 8 donnent des fourchettes à 95 % ; les bilans 12 à 15b donnent un écart-type (« ±23 », « se 30 »). L'application affiche toujours la fourchette à **95 %** et l'écrit. Et **on joue contre une population, pas contre des individus** : 889 adversaires sur 979 vus une seule fois ; les notes par joueur ne servent que pour les regs récurrents (section 6.9).

### 1.2 Ce que la plateforme doit permettre

1. Importer un export Winamax (ou surveiller le dossier d'export) et produire en moins d'une minute le bilan complet : niveau de jeu chance retirée, résultat, décomposition de la chance, forces, fuites, erreurs classées par jetons perdus, respect des règles, signal de tilt.
2. Pour chaque décision du joueur, dire si elle était bonne, mauvaise ou un manque à gagner, **en jetons, contre l'adversaire réel tel qu'il a été typé**, avec une explication chiffrée sans IA.
3. L'entraîner comme un stable le ferait : spots filtrés, pré-décision, répétition espacée, entrelacement, pression, score en EV perdue, un thème par semaine, vérification du transfert dans les vraies mains.
4. Mesurer sa progression avec des intervalles honnêtes et appliquer des paliers de montée chiffrés.
5. **S'adapter seule** : chaque import recalcule la population, les priors, les fuites, les items d'entraînement et le rapport hebdomadaire.
6. Rester juste quand la limite monte : stratégie recalculée sur les mains de la limite jouée, curseur exploitation ↔ équilibre déplacé avec la limite.

### 1.3 Ce que la plateforme ne pourra pas faire (à écrire dans l'interface)

- Prouver un niveau plus vite que la variance : écart-type du CEV ≈ 400–460 jetons par partie (mesures indépendantes 2+2 : 433, 414, 400, 440 ; sur les mains du joueur : 390–455) → fourchette 95 % ±27 à 1 000 parties, ±19 à 2 000, ±15 à 3 000, ±9 à 10 000. Distinguer +40 de +50 demande ≈ 7 000 parties [FORUM mesuré + CALCUL].
- Remplacer le volume, un humain qui voit les angles morts, le staking, la cause racine du tilt (annexe D).
- Mesurer le temps de réflexion : un seul horodatage par main dans les historiques Winamax [OFFICIEL/FPDB].
- Garantir un résultat à 25–50 €, où les adversaires sont des regs et où les exploits rétrécissent ; l'architecture prévoit cette montée (couche solveur, prior GTO), la v2 vise 1 € → 10 €.

---

## 2. Principes non négociables

1. **Population avant théorie aux petites limites.** Les données du joueur : 0 bluff sur 14 relances au river montrées (1 €) ; 26 relances au river sur 31 montrées avec au moins deux paires (joueurs profonds, 2 €) ; relances au turn de joueurs ≥ 15 BB montrées : 14 deux paires+, 7 top paire, 5 petite paire, 6 rien (n = 32) ; 40–45 % de folds face à une mise au flop [JOUEUR]. Les pros du cash mesurent la même chose : les rivers sont bluffées 6 à 12 points de moins que l'équilibre selon la taille [COACH données]. Toute recommandation = EV contre la population mesurée, avec un prior théorique quand `n` est faible.
2. **L'étiquette de l'adversaire inverse le sens de l'ajustement.** Face à un c-bet demi-pot, coucher 33 % est correct contre un reg et 50 % contre un récréatif [SOLVEUR] ; se tromper d'étiquette fait faire exactement l'erreur inverse. Sous 10 €, l'a priori est **« inconnu = récréatif »** ; on ne bascule en « reg » que sur marqueurs positifs (section 6.9).
3. **Tout par bande de tapis effectif.** Les fréquences changent de 5 à 10 points entre 15, 13 et 8,5 BB [SOLVEUR] ; une stat sans profondeur ne veut rien dire. Bandes : ≤ 7 / 8–12 / 13–17 / 18–25 BB.
4. **Mesurer les gains autant que les pertes.** Chaque décision est comparée à toutes les options. Un outil qui ne montre que les erreurs pousse à jouer trop serré ; un empilement de « non-erreurs » (bluffs à 0 EV jamais pris) devient une fuite de range [COACH Galfond] → audit au niveau de la range (6.6).
5. **Chance retirée, toujours.** On juge l'EV au moment de la décision. Les deux violations de la règle 1 du 21/10 (99, J8) ont gagné : c'est ce qui entretient la fuite [JOUEUR].
6. **Une stat se juge sur ses occasions, pas sur ses mains**, avec un intervalle de Wilson : ≈ 100 occasions pour ±10 points, 384 pour ±5, 1 067 pour ±3 [CALCUL].
7. **Une correction à la fois, vérifiée par transfert.** Une fuite est « corrigée » quand l'EV perdue sur ce spot en drill reste proche de zéro sur des séances espacées de 2–4 semaines **et** que le même filtre sur les vraies mains a bougé dans le bon sens sur les ≈ 2 000 parties suivantes [COACH + SCIENCE].
8. **Les règles d'horloge sont des règles personnelles, pas de la science.** « Pas après minuit », « 2 h max » restent des règles du joueur (R8) ; les détecteurs de tilt fondés sur la littérature (6.6) sont affichés à part.

---

## 3. Le cerveau : la stratégie de référence

C'est la partie « meilleur joueur du monde à côté de toi ». Elle est faite de tables encodées (sorties de solveurs et de Nash publiées), de règles postflop courtes, d'un classifieur d'adversaire et d'une couche d'exploitation paramétrée. Tout est stocké dans `knowledge/*.yaml` avec étiquette et source, jamais dans le code.

### 3.1 Trois couches, un curseur

| Couche | Ce qu'elle fournit | Source | Domine |
|---|---|---|---|
| **A. Référence** | Nash tapis/jeter (HU et bouton à 3), fréquences et tailles solveur par profondeur (3.2, 3.3), règles postflop (3.4) | `knowledge/preflop_*.yaml`, `knowledge/postflop_rules.yaml` | toujours comme repère |
| **B. Population** | Fréquences et ranges montrées par nœud × profondeur × type d'adversaire, mesurées sur les mains du joueur à la limite jouée | base de données (6.4) | 1 € → 10 € |
| **C. Équilibre postflop** | Bibliothèque TexasSolver tête-à-tête précalculée (6.8, optionnelle) | `knowledge/solver_hu/` | ≥ 25 € et contre les regs |

`exploit_weight` par limite (valeur initiale, réglable) : 1 € 0,9 ; 2 € 0,85 ; 5 € 0,75 ; 10 € 0,6 ; 25 € 0,4 ; 50 € 0,25. Il pondère B contre A/C dans l'EV. Contre un adversaire **étiqueté reg**, la couche A/C prend le dessus quelle que soit la limite (bitB : « forcer un VPIP très élevé contre les regs est une fuite, pas un exploit » [MARKETING]).

### 3.2 Préflop à 3 joueurs, par tapis effectif

Consensus des solveurs publiés (GTO Wizard, GTO Gecko, SimpleGTO) [SOLVEUR]. Les pourcentages exacts case par case restent dans des bibliothèques payantes ; l'application encode ce tableau comme **fréquences cibles** et importe les grilles Nash (3.3) pour les tapis.

| Tapis effectif | Bouton | SB quand le bouton couche | BB |
|---|---|---|---|
| 20–25 BB | Min-raise **2 BB sur 38–40 %, zéro limp** (liste GTO Gecko à 25 BB : 22+, A2s+, K4s+, Q6s+, J7s+, T7s+, 97s+, 86s+, 75s+, 65s, A2o+ mixés bas, K8o+, Q9o+, J9o+, T9o) | Relance ~3 BB polarisée + limp large (AA inclus) + fold du tiers bas ; ≈ ⅓ des mains jouées | Vs min-raise BTN : défend **65–70 %**, 3-bet **10–14 % à ≈ 6 BB** (3× l'ouverture ; SB 2,75× / BB 3,25× ou tapis ; 4-bet = tapis) ; vs limp SB : relance 3–4 BB large (« checker l'option est une fuite ») |
| 16–19 BB | Min-raise 2 BB ; 3-bets = tapis vers 18 BB | Mix relance ~3× / limp large | 3-bet = tapis à ≤ 18 BB |
| 15 BB | Arbre « 2 BB ou tapis », main par main | **Tapis 19,6 / relance 2,5× 23,3 / limp 19,5 / fold 37,7 %** (GTO Wizard via bitB) | Vs min-raise : fold ou tapis dominent |
| 13 BB | Idem | Sans limp : tapis 24,6 / relance 2× 29,8 / fold 45,6 % | — |
| 11–15 BB | Min-raise + open-jam des As assortis et paires moyennes | Limp-jam ou open-jam, presque pas de raise-fold | Vs tapis : ranges de call Nash, resserrées vs récréatifs |
| 7–10 BB | **Open-jam ≈ un tiers des mains** (Nash BTN 33,0 % à 10 BB, 34,7 % à 8 BB) ; min-raise le haut | Limp-jam / open-jam | Vs tapis BTN : call Nash à 3 (à générer, 6.3) |
| ≤ 6 BB | Push/fold pur, **38–40 %** [NASH] | Push/fold HU : 70–74 % [NASH] | Call Nash HU : 69 % à 5 BB, 60 % à 6 BB [NASH] |

Règles fixes : le bouton ouvre toujours à 2 BB et **ne limpe jamais** ; la décision se prend sur le **tapis effectif** (plus petit tapis avant de poster), pas sur le niveau ; chaque niveau dure 3–5 mains, donc l'entraînement porte sur les **transitions** (raise-or-fold → mix raise/jam → push/fold), pas sur un 25 BB statique ; les tapis inégaux changent la stratégie (GTO Wizard vend 187 configurations) → toujours afficher les trois tapis.

### 3.3 Préflop en tête-à-tête, par tapis effectif

| Tapis effectif | Petite blinde (bouton) | Grosse blinde |
|---|---|---|
| ≤ 7 BB | Push/fold Nash : pousse 66–74 % [NASH] | Paie 51–69 % vs un tapis Nash [NASH] ; vs un récréatif qui pousse serré, resserrer nettement [SOLVEUR] |
| 8–10 BB | **Limp 45–60 % / tapis 22–36 % / fold 15–20 %, pas de min-raise** (8,5 BB : 36,2 / 44,3 / 19,5) ; mains fortes et faibles limpent, moyennes poussent [SOLVEUR GTO Wizard] ; vs récréatifs : VPIP ≈ 100 % [COACH] | Vs tapis : call Nash (38,5 % à 10 BB) [NASH] ; vs limp : iso **2,5 BB / 4 BB / tapis** [SOLVEUR] |
| 11–20 BB | Min-raise 2 BB ou limp, **70–90 % des mains** ; à 20 BB : ≥ 70 % d'équité → min-raise, 50–70 % → mix, < 50 % → limp [SOLVEUR] | Défend **70–80 %** vs min-raise (call ≈ 50 %, 3-bet-tapis le reste) ; 3-bets = tapis à ≤ 18 BB ; vs limp : iso **3 BB / 6 BB / tapis** (le tapis fait coucher la SB ≈ 82 % à 20 BB) [SOLVEUR] |
| 21–25 BB | Min-raise ou limp, ≈ 95 % des mains [MARKETING Team Bas] | Défend ≈ 70 % [SOLVEUR] |

**Tables Nash tapis/jeter** (tapis effectif = plus petit tapis avant de poster, sans ante). Colonnes HRC [NASH, PokerStrategy/HoldemResources] ; colonnes RangeMyHand recalculées ici sur le jeu de données CC BY 4.0 (miroir : github.com/hasuwini77/push-fold-ranges ; nœud « bouton, deux joueurs derrière » = bouton à 3 non ouvert) [NASH + CALCUL] :

| BB | SB HU pousse (HRC) | BB HU paie (HRC) | SB HU pousse (RMH) | **BTN à 3 pousse (RMH)** | BTN/SB |
|---|---|---|---|---|---|
| 5 | 74,1 % | 68,6 % | 72,2 % | **40,3 %** | 0,56 |
| 6 | 70,1 % | 59,6 % | 68,7 % | **38,5 %** | 0,56 |
| 7 | 66,2 % | 50,8 % | 66,2 % | **36,2 %** | 0,55 |
| 8 | 62,6 % | 48,4 % | 62,5 % | **34,7 %** | 0,56 |
| 10 | 56,6 % | 38,5 % | 58,2 % | **33,0 %** | 0,57 |
| 12 | 51,4 % | 33,0 % | 51,7 % | **30,3 %** | 0,59 |
| 15 | 45,7 % | 28,4 % | 45,4 % | **26,0 %** | 0,57 |
| 18 | 42,1 % | 23,8 % | 42,0 % | 22,3 % | 0,53 |
| 20 | 40,9 % | 21,7 % | 40,4 % | 19,8 % | 0,49 |
| 25 | — | — | 35,3 % | 16,1 % | 0,46 |

Conséquences : la règle orale « bouton = seuil HU divisé par deux » n'existe dans aucune source et est **3–4 points trop serrée** (0,57 est le vrai ratio à 5–15 BB) → l'application importe la grille 169 mains du bouton (attribution obligatoire : « RangeMyHand Nash push/fold ranges (www.rangemyhand.com), CC BY 4.0 ») et n'utilise 0,57 × HU qu'en secours. Exemples de grille bouton : 10 BB = 22+, A2s+, A2o+ (A2o 56 %), K6s+ (K6s 85 %), KTo+, Q8s+, QTo+, J8s+, JTo, T7s+, T9o (77 %), 96s+ (96s 46 %), 86s+, 76s, 65s, 54s (66 %) ; 15 BB = 22+, A2s+, A8o+ (A7o 17 %), K7s+, KTo+, Q8s+, QJo (87 %), QTo (82 %), J8s+, JTo, T7s+, 97s+, 86s+, 76s, 65s (65 %). Le jeu de données **n'a pas de ranges de call** : les calls SB/BB face au tapis du bouton sont calculés par l'application (6.3) et comparés au calculateur Nash gratuit de HoldemResources. Le push/fold pur n'est le bon modèle qu'**en dessous de 7–8 BB** : à 8–10 BB la ligne limp/jam du solveur doit être proposée comme option évaluée, pas comptée comme une erreur (correction de la règle R5 de la v1.1).

### 3.4 Après le flop à tapis court (8–25 BB)

**Menu de tailles** (trois crans, les tailles intermédiaires disparaissent quand les tapis raccourcissent) [SOLVEUR] :
- **petite = 20–33 % du pot** : boards pairés ou verrouillés, blocks, et le **1 BB dans un pot limpé** (= 50 % du pot de 2 BB, mise standard, pas un « coup de fish ») ;
- **moyenne = 50–67 %** : c-bets quasi-range, barrels turn ;
- **grosse = pot / overbet / tapis** : mises polarisées là où on a l'avantage des overpairs, ou SPR ≤ 1,5.

| Pot et texture (Spin 25 BB) | Taille de c-bet | Fréquence | Turn |
|---|---|---|---|
| BTN vs BB, A-K-Q sec | 67 % (3 BB) | quasi-range ; BB continue ≈ 37 % | 67 %, ≈ 62 % |
| BTN vs BB, K-8-7 bicolore | 67 % | ≈ moitié ; check 2e paire et moins | — |
| BTN vs BB, J-T-5 connecté | ≈ 40 % (1,8 BB) | quasi-range | pire turn 50/50, meilleur 100 % |
| SB vs BB, J-J-9 pairé | 20–26 % | élevée | check la plupart des turns |
| SB vs BB, J-T-9 moyen | 30–50 % | — | — |
| SB vs BB, 9-7-3 bas rainbow | ≈ 108 % | polarisée ; BB fold ≈ 60 % | barrel ; pot/tapis si tirages, ½ pot sinon |
| SB vs BB, Q-J-7 bicolore (overpair edge) | ≈ 120 % | polarisée | « généralement » tapis |
| HU 15 BB, A-Q-3 | — | 96 % (85 % vs station) | ≈ 41 % à 4 BB ; river tapis 9 BB |
| Pot limpé HU, Q-T-2 (22 BB) | 1 BB | polarisée, check top/middle pair | — |
| Pot limpé HU, 8-7-5 (15 BB) | 1 BB ; BB fold ≈ 37 % | ≈ 40 % (49 % vs station) | — |

Sources : GTO Wizard (Value Bluffing from the Button ; Small Blind Big Problems ; Calling Stations ; Top 5 Mistakes) [SOLVEUR]. Tendance de population observée par GTO Wizard : les joueurs c-bet **plus** que le solveur ; les pots où l'adversaire n'a pas c-bet sont « du fruit à portée de main ».

**SPR et engagement** (SPR = tapis restant ÷ pot ; après min-raise payé HU : (S − 2)/4 ; après 2,5× payé à 3 avec SB couchée : (S − 2,5)/5,5) [SOLVEUR GTO Wizard + CALCUL] :

| SPR | Équité requise face à un tapis | Mains qui s'engagent (équilibre) |
|---|---|---|
| ≤ 1 | ≈ 33 % | toute paire, tout tirage sérieux |
| ≈ 2 (≈ 10 BB HU après min-raise/call ; ≈ 13–14 BB après 2,5× à 3) | ≈ 40 % | top paire+, la plupart des 2e paires, la plupart des tirages couleur, OESD avec backdoor couleur ; les meilleurs gutshots couchent |
| ≈ 3 (≈ 14 BB HU ; ≈ 19 BB à 3) | ≈ 43 % | top paire bon kicker+, combos |
| > 4 (≥ 18 BB HU ; ≥ 25 BB à 3) | — | une paire « délicate » ; deux paires+, tirages nuts |
| Modificateur micro vs inconnu | — | descendre d'un cran face à une relance ou une mise ≥ 75 % ; ne jamais payer une relance river avec une paire sans bluff montré [COACH + TIM] |

**Face aux relances et barrels** (check-list GTO Wizard, HU 10–16 BB) [SOLVEUR] : plus la mise est grosse, plus on couche (75 % → 100 % du pot : folds 40 % → 50 %) ; préférer les paires avec redraws sur boards connectés ; payer plus léger quand l'adversaire est cappé (flop As-x, flop Roi-x sous 10 BB) ; préférer les petites paires dont les outs de deux paires battent la value adverse. Contre un sous-bluffeur, le solveur nodelocké passe de 40 % à 82 % de folds face à une relance et arrête de 3-bet [SOLVEUR].

**River** [SOLVEUR + COACH] : miser en value si la main bat > 50 % des mains qui paient ; nuts → tapis (SPR river ≤ 1 presque toujours) ; bluffs ≤ ½ du nombre de value à 75 % du pot, ≤ ⅓ à 50 % ; folds nécessaires = s/(1+s) ; paire moyenne → petite mise 25–40 % contre un passif, check contre un joueur qui relance ou mise gros ; contre une station : zéro bluff, élargir la value ; face à une grosse mise ou relance avec une paire : fold sauf bluffs montrés ; block bet hors de position ≈ 10 % (cash) ; en pot limpé le menu réel est 1 BB.

**Pot à 3 joueurs** (modificateur, pas de solve Spin publié) [SOLVEUR cash/MTT] : c-bet nettement moins, pas de bluff pur, taille ≤ 50 % du pot, une paire ne s'engage qu'à SPR ≤ 2 contre un joueur loose ; face à un c-bet ¼ pot avec un joueur derrière, le bouton couche ≈ 31 % contre 10 % en HU.

**Lectures par défaut d'un inconnu aux micros** [COACH convergents] : un limp est cappé et faible ; son c-bet est chargé en value et moins fréquent que GTO ; une grosse mise est de la force, sauf répétée (sizing tell) ; un limpeur qui checke le flop est très faible ; une BB qui paie seulement sur flop As-haut est cappée ; « ne pas interpréter chaque relance adverse comme un move ».

### 3.5 Les règles du joueur, devenues garde-fous situationnels

Le joueur a raison : la plupart de ces règles **dépendent de l'adversaire et de la situation**. En v2, chaque règle devient (a) une **évaluation par EV** conditionnée au type d'adversaire, à la taille, au SPR et au tableau (6.5), et (b) un **garde-fou par défaut** qui ne s'applique que quand l'évaluation n'a pas assez de données (`n < 30`) ou quand l'adversaire est inconnu. Paramètres dans `config/rules.yaml`. Attention à la numérotation : dans les bilans 13 à 15, « règle 2 » désigne le call face à tapis (ici R3).

| ID | Évaluation situationnelle (ce que fait le moteur) | Garde-fou par défaut (adversaire inconnu ou n < 30) | Origine |
|---|---|---|---|
| **R1** Face à une relance, sur-relance, tapis ou grosse mise (≥ 80 % pot) après le flop d'un joueur ≥ 15 BB | EV de payer / jeter / re-tapis contre la range montrée des joueurs **du même type** dans ce nœud, avec le SPR (une paire s'engage à SPR ≤ 2), la taille (plus grosse → plus de folds) et le tableau (monocolore, 4 cartes de quinte → une paire couche). Un récréatif « big baller » ou « sizing tell » change la lecture dans les deux sens. | **Une paire ou moins → jeter.** Overpaire → EV. Deux paires+ → EV. Contre < 15 BB, top paire suffit. Historique : bilan 7 autorisait la top paire (45 coups, +48 jetons) ; après 6 violations coûteuses les 19–20/10 (A2o, AJo, 99, Q5o, K5o, 96o ≈ −48 BB sur la seule journée du 20/10, 3 éliminations), bilan 14 : « sans exception ». Le joueur : « ça dépend de l'adversaire » → c'est le moteur qui tranche, le garde-fou ne vaut que sans données. | bilans 7, 13, 14, 15 [JOUEUR] ; SPR, check-list [SOLVEUR] |
| **R2** River | EV de miser (value : % de mains moins bonnes qui paient ; bluff : folds observés vs s/(1+s)) contre le type d'adversaire. | Petite paire → check (payer une petite mise permis) ; rien → un bluff ≈ 60 % du pot permis, jamais contre un joueur dont le tapis restant < pot ; grosse mise ou relance adverse → jeter la paire moyenne. | bilan 8 [JOUEUR] ; river [SOLVEUR] |
| **R3** Call face à tapis préflop | EV contre la range de tapis **mesurée** à cette profondeur pour ce type (recs poussent plus serré que Nash avec un « spazz » occasionnel ; maniac ≥ 70 % → payer plus large). | > 10 BB : 33+, A5s+, A7o+, KTs+, KJo+ (228 combos, 17,2 %) ; 6–10 BB : toute paire, tout As, K2s+/K5o+, Q7s+/Q8o+, J9s+, JTo, T9s (502 combos, 37,9 %) ; < 6 BB : large. | bilan 8 [JOUEUR] ; population [JOUEUR] |
| **R4** Face à un limp, le joueur en BB | **Les deux lignes sont évaluées** : tapis (grille 3) et iso 3 BB (ou 2,5/4/tapis selon la profondeur, 3.3) et check ; le moteur recommande la meilleure EV contre le type (vs limpeur récréatif ≤ 10 BB : iso surtout à tapis [SOLVEUR]) ; si deux options sont à < 0,3 BB l'une de l'autre, les deux sont « bonnes » en drill. | ≤ 10 BB : tapis grille 3, sinon check ; > 15 BB : iso 3 BB top 60 %, check le reste ; 10–15 BB : la meilleure des deux par EV. | bilan 8, analyse du 19/10 [JOUEUR] ; iso [SOLVEUR] |
| **R5** SB tête-à-tête | ≤ 7 BB : tapis/jeter Nash (plus large contre un BB qui couche trop) ; 8–10 BB : **limp/jam du solveur proposé comme option** (limp 45–60 %, tapis 22–36 %), tapis/jeter accepté contre une population passive qui n'iso-jam pas ; 11–20 BB : min-raise ou limp 70–90 %. | ≤ 12 BB : tapis ou jeter, jamais limp ni relance 2 BB ; 12–20 BB : grille tapis → tapis, AA–JJ/AK/AQ → relance 2 BB et payer, reste → jeter ; > 20 BB : relance 2 BB ou jeter. | analyse du 19/10 [JOUEUR] ; [SOLVEUR] |
| **R6** SB et BB à 3 | EV compléter/jeter/relancer en SB ; BB face à 2 BB ≤ 15 BB : tapis ou jeter, jamais payer (call −1,17 BB/main mesuré). | SB à 3 : jeter les faibles plutôt que compléter ; BB vs 2 BB ≤ 15 BB : tapis ou jeter. | analyse du 19/10 [JOUEUR] |
| **R7** Pas de tapis avec rien après le flop | EV du bluff-tapis = folds observés × pot − … ; presque toujours négatif contre une population qui paie avec une paire. | Interdit. | bilan 7 [JOUEUR] |
| **R8** Séance | — | 2 tables max ; 2 h max ; pas après minuit ; pas fatigué ; −20 €/jour ; pause au premier signe de tilt ; 10 min après deux éliminations sur coolers. Règles personnelles, affichées comme telles. | bilans 9, 15 [JOUEUR] |
| **R9** Tapis d'ouverture > 15 BB | EV vs fold-to-shove mesuré. | Seulement 77+, AJ+, KQ ; sinon 2 BB ou jeter. Le taux de tapis profonds hors liste est un signal de tilt : 0,45/100 mains en jeu normal (17/3 749), ≈ 2/100 le 15/10 soir (11/563). | bilan 9 [JOUEUR] |

Bouton à 3 : 2 BB toujours, zéro limp ; tapis selon la grille RangeMyHand importée (3.3).

### 3.6 Forces, fuites, manques (mesurés depuis le 08/10 à 1 €, bilan 8 [JOUEUR])

**Forces à protéger** : bouton à 3 (+35/partie, ouvre ≈ 48 %, limp 2 % — note : 48 % est au-dessus des 38–40 % solveur ; le moteur dira si l'excès rapporte contre cette population ou non) ; tapis/jeter SB HU conforme à Nash à 93 % ; call face à tapis conforme à 86 % ; bluff flop sans rien : 45 % de folds obtenus pour 30 % nécessaires (+0,75 BB/bluff).
**Fuites** : mises au river avec une petite paire (−11/partie ; battu 35/46 quand payé ou relancé) ; calls de tapis hors range contre > 6 BB (−10/partie) ; R1 (45 occurrences, −4 576 jetons ; encore 6 violations les 19–21/10).
**Manques** : iso des limps en BB HU > 12 BB (check 73 % ; +5 à +10/partie) ; pousser plus large en SB HU 6–10 BB (fold 42 % contre 38 % Nash ; +4) ; bluffer le river avec rien (61 % de folds obtenus, n = 18 ; 57 % sur n = 74 ; 40 % nécessaires ; +0,9 BB/bluff).

### 3.7 Les cinq leviers des meilleurs joueurs, et ce que la plateforme en fait

Le classement vient d'abord des interviews de pros Expresso/Spin publiées par bitB (échantillon biaisé : un stable qui parle de ses joueurs), confirmé par SpinLegends, Run It Once (Rabichow), O'Kearney, Galfond, Holz et par la littérature scientifique. Il est correct comme ordre de ce que les pros **citent** ; aucune source ne mesure le poids réel de chaque levier.

| Levier | Ce que la plateforme fait | Ce qu'elle ne remplace pas |
|---|---|---|
| **Coaching et joueurs plus forts** | Le « spot review » d'un stable appliqué à un seul joueur : filtre par spot (position × phase × tapis × action adverse), comparaison de chaque décision à la référence et à ton propre historique, fuites classées par **EV perdue × fréquence du spot**, rapport hebdomadaire avec effectifs, journal « hypothèse → drill → relance du filtre », **pré-décision** sur tes propres mains (répondre avant de voir la solution), **audit de range** (fréquences agrégées par classe de main sur un spot), export d'un pack de mains pour un Discord ou un coach (7.7). | Un humain qui lit tes angles morts (« tu ne sais pas ce que tu ne sais pas »), des amis meilleurs que toi, la réflexion à deux. Le logiciel *prépare* ces échanges (mains à poster, questions), il ne les tient pas. |
| **Volume et discipline** | Objectifs de **process** (parties, CEV corrigé, règles tenues), jamais d'argent ; paliers de montée chiffrés sur échantillon ; blocs de 60–90 min avec pause forcée ; plafond de tables ; tableau CEV × durée × tables × heure avec intervalles (seuls les écarts hors intervalle sont affichés comme réels) ; **planificateur Overdrive** (un bonus débloqué par 24 h ≈ 43–215 Expressos à 2 € selon le statut) et Challenge Expresso quotidien. | Le volume lui-même (les pros « temps partiel » jouent 25–30 h/semaine), la pression sociale, le staking. |
| **Deux façons de jouer** | Chart de base stricte (3.2–3.4) + **classifieur événementiel** (6.9) + couche d'exploitation par étiquette (3.8) + couche d'équilibre pour les regs et ≥ 10 € ; stats de population par nœud × profondeur × type, mesurées et rétrécies vers le prior (6.4) ; après chaque drill, la question « comment cet adversaire réel jouerait-il ? ». | Le jugement sur un reg précis au-delà des marqueurs ; la lecture en direct (jamais ouvert en jeu) ; la décision de dévier plus loin que les heuristiques quand le read est incertain. |
| **Mental** | Des **scripts**, pas des conseils : échauffement 2–3 min qui remontre du connu (dernières fuites corrigées, thème de la semaine, respiration, téléphone rangé) ; carte « injection de logique » rédigée par le joueur, affichée en un geste ; cool-down avec *mental hand history* (déclencheur → pensée → émotion → action → la prochaine fois) et note A/B/C ; vue « inchworm » hebdomadaire (pires séances vs meilleures) ; **détecteurs fondés sur la littérature** (6.6) ; règles d'arrêt sur qualité (bouton « tilt ») plutôt que sur un montant. | La cause racine du tilt, le sommeil, le sport, l'alcool (hors périmètre, explicitement). |
| **Solveurs** | Leurs **sorties encodées** (tables préflop, menu de tailles, SPR, river, modificateur 3-way), des drills à réponse forcée, espacés, entrelacés, sous chrono, notés en EV perdue, mode RNG pour les nœuds mixtes, pause explicative après erreur ; bibliothèque HU précalculée (6.8) étiquetée « équilibre ». | Le jugement « piège du solveur » ; le nodelock multi-rues sur une lecture solide. Une sortie de solveur n'est jamais présentée comme « la » réponse sans son hypothèse d'adversaire. |

### 3.8 Exploits par étiquette (couche d'exploitation, `knowledge/exploits.yaml`)

| Étiquette (déclencheur) | Ajustement | Taille quand elle existe | Source |
|---|---|---|---|
| Limpeur (SB/BTN) | iso large ; ≤ 10 BB iso surtout à tapis ; petits bluffs river après ses checks ; serré face à son agression | iso-tapis « surtout » [SOLVEUR] | GTO Wizard, SmartSpin |
| Nit (pousse serré) | pousser plus large contre lui ; coucher les marginales face à ses tapis | +5–10 % de range de tapis [MARKETING] ; calls « resserrés significativement » [SOLVEUR] | GTO Wizard, VIP-Grinders |
| BB qui couche trop (2 folds au premier tour) | élargir la range de tapis au bouton | — | VIP-Grinders [MARKETING] |
| Maniac (≥ 70 % de tapis, 3 tapis de suite, tapis à 20 BB) | payer plus large | +5–10 % [MARKETING] | GTO Wizard, VIP-Grinders |
| C-bet value-heavy (≈ 50 % pot) | coucher plus, surtout As sans tirage | fold 33 % → 50 % [SOLVEUR nodelock] | GTO Wizard |
| Big baller / sizing tell | fold ou raise plutôt que call-call-fold ; check paire moyenne river ; monter la taille de value, pas des bluffs | sizing tell : fold 29 % → 3 % face à 40 % pot, 51 % → 94,5 % face à pot [SOLVEUR] | SmartSpin, GTO Wizard |
| Station (paie 4e paire sur deux rues) | thin value plus large et plus grosse ; bluffs ≤ 25 % pot, une rue | « élargir la value au maximum, retirer tous les bluffs » [SOLVEUR] | GTO Wizard, SmartSpin |
| Sous-bluffeur (3 checks sans valeur de showdown) | ne jamais bluff-catch ; miser 100 % quand il checke | bet 67 % → 100 %, fold vs raise 40 % → 82 % [SOLVEUR] | GTO Wizard, SmartSpin |
| Non-value-bettor (check-back fort à la river) | bluff-catch ses mises sur board coordonné ; induire | — | SmartSpin |
| Joueur rapide (donk ≥ ⅔ pot) | miser et barrel quand il checke (ses checks sont cappés) | — | SmartSpin |
| Reg (marqueurs positifs) | zéro limp ; 2,5× + open-shoves ; pas de VPIP forcé ; moins de c-bets HU SB IP (≈ 40 % à 20 BB, ≈ 75 % à 10 BB) ; apprendre les calls seuils vs c-bet (backdoors, hauteur Roi à 1 BB) ; respecter les check-raises ; « teste-le d'abord » | — | bitB [MARKETING], GTO Wizard [SOLVEUR] |

Pièges encodés comme avertissements : un verrou est local (le solveur joue parfaitement ensuite) ; coucher sous le MDF ouvre à l'exploitation par un reg ; ajuster lentement ; **aucune règle d'exploitation ne se valide par les résultats** (±28 de CEV à 1 000 parties) : seulement par un verrou de solveur ou par des stats poolées avec effectif.

### 3.9 Cursus (ordre d'étude imposé par l'entraîneur)

(1) préflop automatique : tapis/jeter HU et bouton, ouvertures, call face à tapis, transitions de niveau ; (2) tête-à-tête préflop : limp/min-raise/iso/3-bet par profondeur ; (3) tête-à-tête postflop : pots limpés puis pots relancés, menu de tailles, SPR ; (4) blinde contre blinde à 3 et pots à 3 ; (5) exploitation : typage, couche rec, puis couche reg. Déblocage d'un niveau à ≥ 90 % de bonnes réponses **et** EV perdue moyenne < 0,2 BB sur 200 questions entrelacées. Poker Sciences : le préflop vaut « environ 70 % de l'EV disponible » jusqu'à 5 € [COACH/MARKETING] ; le postflop devient décisif à partir de 10 €.

---

## 4. Architecture

```
spinlab/
├── core/                 # package Python pur, sans dépendance web, testé sur toutes les fonctions de calcul
│   ├── parser/           # Winamax → Hand / Tournament ; import incrémental
│   ├── equity/           # eval7 : exact et Monte Carlo, cache
│   ├── nash/             # HU push/fold calculé ; import RangeMyHand (BTN à 3) ; calls à 3 ; règle 0,57 en secours
│   ├── luck/             # CEV (deux méthodes), chance, intervalles, bootstrap
│   ├── population/       # stats par nœud × profondeur × type ; Wilson ; rétrécissement ; fenêtres
│   ├── typing/           # classifieur événementiel rec/reg ; mémoire des pseudos récurrents
│   ├── decision/         # EV de chaque option ; verdict ; famille ; coût vs main réelle ; audit de range
│   ├── explain/          # gabarits Jinja2 (sans IA)
│   ├── trainer/          # items ; SM-2 ; entrelacement ; pression ; EV perdue ; transfert
│   ├── coach/            # rapport hebdo ; thème ; scripts mental ; objectifs de process ; Overdrive
│   ├── ladder/           # paliers ; simulateur de bankroll
│   └── adapt/            # pipeline d'adaptation continue (6.10)
├── knowledge/            # YAML/CSV étiquetés : preflop_3max.yaml, preflop_hu.yaml, nash_btn_rangemyhand.csv,
│                         #   postflop_rules.yaml, exploits.yaml, markers.yaml, priors.yaml, stakes.yaml (tables datées)
├── db/                   # SQLite + migrations
├── api/                  # FastAPI
├── web/                  # React + Vite + TypeScript ; cartes 4 couleurs ; clavier F/C/R/A
├── cli/                  # spinlab import | watch | bilan | validate | weekly
├── config/               # rules.yaml, ladder.yaml, session.yaml, exclusions.yaml
├── tests/                # fixtures réelles anonymisées + chiffres des bilans
├── CLAUDE.md             # résumé de ce document + conventions + commandes
└── NOTES.md              # journal : fait / reste / décisions / écarts à la spec
```

**Stack :** Python 3.12, `eval7` 0.1.11 (wheel macOS ; `py_hand_vs_range_exact`, `py_hand_vs_range_monte_carlo`, ranges PokerStove), FastAPI, SQLite, React 18 + Vite + TypeScript, Jinja2. Pas de Docker, pas de cloud, pas de compte ; `make dev` lance tout. **`core/` ne sait pas que le web existe.** Tout ce qui vient d'une source (table, seuil, prior) est dans `knowledge/` ou `config/` avec `source` et `label`, jamais dans le code.

---

## 5. Données

### 5.1 Import Winamax

Un fichier d'historique par tournoi plus un fichier de résumé. Format vérifié contre deux parsers open source (FPDB `WinamaxToFpdb.py` / `WinamaxSummary.py` et `pkrhistoryparser` 3.0.4) et contre les bilans ; les fichiers réels du joueur font foi.

| Élément | Fait de format |
|---|---|
| En-tête de main | `Winamax Poker - Tournament "Expresso" buyIn: 1.86€ + 0.14€ level: 1 - HandId: #<id1>-<id2>-<id3> - Holdem no limit (<sb>/<bb>) - YYYY/MM/DD HH:MM:SS UTC` ; les blindes peuvent apparaître à **deux ou trois nombres** `(SB/BB)` ou `(ante/SB/BB)` : accepter les deux ; `HID3` est le numéro de main ; `buyIn: Free` ou Ticket pour un freeroll |
| Horodatage | **un seul par main, UTC, à la seconde ; aucune action horodatée** |
| Table | `Table: 'Expresso(<id tournoi>)#0' 3-max (real money) Seat #<n> is the button` |
| Sièges / blindes | `Seat 1: <pseudo> (<jetons>)` ; `posts small blind 10` / `posts big blind 20` (aussi `posts ante`, `dead blind`, `out of position`, `deny SB` en MTT) |
| Rues et tableau | `*** ANTE/BLINDS ***`, `*** PRE-FLOP ***`, `*** FLOP *** [xx xx xx]`, **`*** TURN *** [xx xx xx][xx]`**, **`*** RIVER *** [xx xx xx xx][xx]`** (tableau cumulé : bug déjà rencontré), `*** SHOW DOWN ***`, `*** SUMMARY ***` ; mains séparées par une ligne vide ; utf-8 ou cp1252 |
| Actions | `<joueur> folds | checks | calls N | bets N | raises N to M` + ` and is all-in` ; `Dealt to <héros> [Ah Kd]` ; `<joueur> shows [..]` ; `<joueur> collected N from pot | main pot | side pot N` ; `Total pot N | No rake` |
| Résumé | `Winamax Poker - Tournament summary : Expresso(<id>)` ; `Buy-In : 1.86€ + 0.14€` ; `Registered players : 3` ; `Prizepool : 4€` ; `Speed :` ; `Levels : [...]` (**la seule source de l'échelle de blindes**) ; `Tournament started …` ; `You played …` ; `You finished in 1st place` ; `You won 4€` ; multiplicateur = Prizepool ÷ (3 × mise nette) |
| Perspective | fichier du compte : après l'élimination du héros, plus aucune main ; la place finale est dans le résumé ; pseudos stables et publics |
| Instabilité | le format a changé plusieurs fois (résumés, HTML embarqué) : parser tolérant, tests sur fixtures réelles |
| Emplacement Mac | non sourcé : à lire dans les options du client, ne pas coder en dur |

Cas gérés, configurables par identifiant dans `config/exclusions.yaml` : parties coupées (convention actuelle : la partie du 26/09 compte comme défaite ; 06/10 et 13/10 hors totaux mais mains analysées) ; partie sans résumé = défaite (20/10 18h23) ; freerolls exclus ; doublons entre exports (clé = HandId) ; pots multi-joueurs par couches avec contrôle « 0 écart avec les pots réels » ; décimales à virgule, suffixes k/M.

**Import incrémental** : `spinlab import <zip|dossier>` et `spinlab watch <dossier>` (surveillance du dossier d'export, déclenché manuellement ou au lancement, **jamais pendant une séance** : le watcher refuse de tourner si une main de moins de 10 minutes est détectée, et le dit). Chaque import ajoute les nouvelles mains, ignore les doublons, puis lance le pipeline d'adaptation (6.10).

### 5.2 Modèle de données (SQLite)

`tournaments` (id, stake, fee, started_at, multiplier, prize_pool, hero_place, hero_result_eur, truncated, excluded, has_summary, levels_json) ; `hands` (id, tournament_id, idx, level_sb, level_bb, button_seat, board, hero_cards, pot_final, winners) ; `hand_players` (hand_id, name, seat, stack_start_chips, stack_start_bb, position, shown_cards, result_chips) ; `actions` (hand_id, street, order, player, type, amount, amount_bb, pot_before, to_call, is_allin) ; `spots` (5.3) ; `evaluations` (spot_id, option, ev_chips, equity, required_equity, fold_equity_needed, fold_equity_observed, n_pop, prior_weight, villain_type_used) ; `verdicts` (spot_id, verdict, delta_ev_chips, cost_vs_actual_chips, leak_family, rule_ids, explanation_text, slots_json) ; `villain_events` (tournament_id, player, event, street, hand_id) ; `villain_labels` (tournament_id, player, label, confidence, evidence_json) ; `villain_memory` (player, hands, label_history, stats_json — pseudos récurrents seulement) ; `population_stats` (stake, node_key, depth_band, villain_type, metric, successes, trials, window, updated_at) ; `training_items` (id, source, spot_id, category, question_json, answer, ev_table_json, sm2_interval, sm2_ease, due_at, history) ; `sessions` (date, start, end, tables_max, games, result_eur, cev, rules_json, tilt_signals_json, grade, note) ; `luck` (tournament_id, component, value_chips, value_eur) ; `weekly_reports` (week, json, theme) ; `knowledge_versions` (file, version, date).

### 5.3 Le « spot »

Une ligne par décision du joueur, tout calculé par le parser : `street`, `players_in_hand`, `hero_position`, `heads_up`, `eff_stack_bb`, `depth_band` (≤ 7 / 8–12 / 13–17 / 18–25), `facing` (nothing / limp / minraise / raise / 3bet / shove / bet / raise_postflop / checkraise / donk), `facing_size_band` (< 45 % / 45–80 / 80–120 / > 120 % / all-in), `villain`, `villain_stack_bb`, `villain_deep`, `villain_type` (rec / reg / unknown + sous-étiquettes), `pot_bb`, `to_call_bb`, `pot_odds`, `spr`, `hero_hand_class` (préflop : rang 169 ; postflop : nothing / draw / weak_pair / mid_pair / top_pair / overpair / two_pair / set_plus / straight_plus, avec `pair_rank`, `kicker_rank`, `redraw`), `board_texture` (monotone / two_tone / rainbow ; paired ; straight_four ; high_card / mid / low ; `villain_capped` si flop As-x ou Roi-x sous 10 BB), `action_taken`, `size_taken_pct_pot`, `villain_shown`, `tables_open`, `session_minute`, `after_midnight`, `post_loss_window` (6.6).

Clé de nœud de population : `(street, players_in_hand, hero_position, facing, depth_band, facing_size_band)`.

---

## 6. Moteurs de calcul

### 6.1 Équité
Flop/turn/river : énumération exacte. Préflop HU : matrice 169 × 169 (20 000 tirages par paire, cache disque). Préflop à 3 : Monte Carlo ≥ 20 000 tirages, graine fixée. Tests : AA vs KK ≈ 81–82 % ; AKs vs 22 ≈ 50 % ; couleur vs brelan au turn = exact.

### 6.2 CEV, chance, euros
- **CEV** : jetons nets avec chaque pot où le joueur est à tapis (cartes à venir) remplacé par `équité × couche − contribution`, par couches de pot. `allin_luck_street` : `last_action` (bilans 3–15) ou `hero_called` (bilan 15b ; défaut pour les nouveaux bilans). Les deux donnent des CEV différents sur la même base : la méthode est toujours affichée.
- **Victoires attendues** = Σ `(500 + cev_i)/1500` borné [0, 1].
- **Euros**, `W_mode` : `pool` (W = 2,79 ; bilan 8) ; `winner` (2,774 ; bilans 9–15b) ; `places` (défaut : 2,774 / 0,0096 / 0,0064, P(2e) = P(3e) = (1 − P(win))/2). Mérité = `n × (P(win) W_win + P(2e) W_2 + P(3e) W_3 − cave)`.
- **Chance des multiplicateurs** = Σ parties gagnées `(prix − W_win × cave)` (+ 2e/3e en mode `places`), x2 vs x4+ affichés séparément.
- **Chance des cartes reçues** = EV moyenne par tranche de 10 % de main et nombre de joueurs, base = parties avant la période (configurable).
- **Chance des tapis (€)** = résidu `réel − mérité − multiplicateurs (− cartes)`.
- Optionnels v2.1 : confrontations aux tapis, tableau dans les pots sans tapis (bilan 15b).
- **Fourchettes** : σ estimé sur les parties du joueur (bootstrap 10 000 tirages par défaut, normale en secours) ; 95 % partout ; `P(niveau > +38)` et `P(> +55)`.
- Repères affichés avec chaque CEV : 300 parties = rien ; 500 = début ; 1 000 = tendance (±27) ; 2 000 = palier de stable (±19) ; 3 000 = verdict provisoire (±15) ; 7 000 = distingue +40 de +50.

### 6.3 Nash préflop
- HU tapis/jeter calculé (point fixe sur 169 mains, amortissement 0,5) pour S = 3 à 25 BB par pas de 0,5 ; **test** : 10 BB → push 58 ± 2 %, call 37 ± 2 % (HRC 56,6/38,5 ; RangeMyHand 58,2).
- Bouton à 3 : import de `nash_btn_rangemyhand.csv` (169 mains × 25 profondeurs, fréquences) avec attribution ; **test** : 10 BB → 33,0 %, 5 BB → 40,3 %, 15 BB → 26,0 %. Secours : 0,57 × HU.
- Calls à 3 (SB et BB face au tapis du bouton, over-call) : calcul propre par point fixe à trois joueurs ou grilles importées (HRC Nash calculator / PrimeDope / ICMIZER chip EV) ; afficher la source utilisée.
- Tapis sur limp (BB face à un limp) : repère prudent (le limpeur paie avec la range de call Nash complète ; tapis si EV > 0), puis ajustement par le fold-to-shove-over-limp mesuré.
- Multiplicateurs : chip EV pur ; mode ICM 80/12/8 **uniquement** si le pool tiré est ≥ x100 (0,021 % des parties) [OFFICIEL].

### 6.4 Population
Pour chaque `(stake, node_key, depth_band, villain_type ∈ {rec, reg, unknown, all})` : fréquences face aux actions du joueur (`fold_to_bet`, `fold_to_raise`, `fold_to_iso`, `fold_to_shove_over_limp`, `call_shove_rate`), fréquences spontanées (`limp_rate`, `shove_rate`, `cbet_rate`, `river_raise_rate`), **ranges montrées** (distribution par classe de main + combos, n), toutes stockées en `successes/trials`.
- **Intervalle de Wilson** sur chaque fréquence ; affichage « peu fiable » sous 30 occasions, « tendance » 30–100, « fiable » ≥ 100 (règles de poche : préflop ≈ 100, turn ≈ 300, river ≈ 500–1 000).
- **Rétrécissement bayésien** : `p = (succès + α0) / (essais + α0 + β0)`, prior = référence solveur/Nash ou moyenne des regs importés, force `α0 + β0 = 60` occasions (choix d'ingénierie, aucune source poker ; réglable).
- **Biais de sélection** : face à un tapis, utiliser la range montrée ; face à une mise qui peut être payée, utiliser le fold observé pour l'EV de bluff et la range montrée pour l'EV de value.
- **Fenêtres** : cumul par limite + fenêtre glissante (60 jours ou 1 000 dernières parties) + moyenne exponentielle de demi-vie 500 parties ; alerte quand cumul et fenêtre diffèrent de plus que leurs intervalles combinés ; remise à zéro de la fenêtre à chaque changement de limite.
- **Priors externes** (`knowledge/priors.yaml`, à remplacer par les mesures) : BB récréative couche 50–60 % face à 2 BB (solveur ≈ 30 %) ; fold face à un c-bet demi-pot : 33 % reg / 50 % rec ; bluffs river −6 à −12 points sous l'équilibre selon la taille ; recs poussent plus serré que Nash, paient trop serré, limp/fold trop en HU ; SB récréative à 10 BB ≈ 33 % limp / 20 % tapis / 17 % relance.

Valeurs de référence mesurées à 1 € (bilan 8), à retrouver à ±5 points : call face à tapis SB HU (eux / Nash) : < 5 BB 56 / 83 % ; 5–8 BB 42 / 52 ; 8–10 BB 36 / 41 ; 10–12 BB 29 / 35 ; limp SB HU 43 %, bouton 29 % ; fold à l'iso 26 % ; fold au tapis sur limp 58–66 % ; fold face à nos mises flop 40 % ; river : relances 0 bluff / 14, mises ≥ pot 4 bluffs / 28, petites mises 53 % rien ou petite paire.

### 6.5 Décision
Pour chaque spot, EV en jetons de chaque option **sous l'hypothèse d'adversaire** `villain_type` (et, en second affichage, sous l'hypothèse « équilibre ») :
- jeter : 0 ; check : EV de continuation (v2 : équité × pot en position, 0,85 × hors position ; affiné par 6.8) ;
- payer : `équité_vs_range × (pot + to_call) − to_call` ;
- miser/relancer taille s : `fold_eq × pot + (1 − fold_eq) × (équité_si_payé × (pot + 2s) − s)` ; tailles testées = menu 3.4 ;
- tapis : idem avec fold-to-shove et range de call montrée ;
- préflop : Nash ajusté par les fréquences réelles de call/fold du type ; limp/jam HU évalué comme option à 8–10 BB.
Sortie : `best_option`, `ev[option]`, `delta_ev`, `confidence` (n et écart), `rules_triggered`, `villain_type_used`, `alt_best_under_equilibrium`.

### 6.6 Détecteur d'erreurs, de gains, de range et de tilt
Verdicts : `mistake` (`delta_ev ≥ 0,5 BB` et confiance moyenne+, ou garde-fou violé **sans** données contraires) ; `missed_value` (option agressive à `ev > ev_taken + 0,5 BB`) ; `good` / `strong` (`ev_taken − ev_safe ≥ 1 BB`) ; `neutral` (n < 10 et pas de règle) ; `borderline` (deux options à < 0,3 BB). Deux coûts : `delta_ev` (contre la population, pour le verdict) et `cost_vs_actual` (contre la vraie main adverse, « jetons perdus en trop » des bilans).
Familles : `R1_pair_vs_deep_raise`, `river_bet_weak_pair`, `river_hero_call`, `river_overbet_one_pair`, `call_shove_out_of_range`, `allin_bluff`, `deep_open_shove`, `sb_hu_overfold_push`, `sb_hu_no_limp_option`, `bb_hu_no_iso`, `river_no_bluff`, `limp_btn`, `call_minraise_bb_short`, `cbet_too_much_vs_reg`, `overfold_vs_reg_cbet`, `overcall_vs_rec_cbet`, `size_50pct_everywhere`, `multiway_bluff`, `multitable`, `late_session`, `mistyped_villain`.
**Audit de range** (Galfond) : par nœud fréquent, fréquences agrégées du joueur par classe de main (ex. BB vs limp HU 12–20 BB : iso % par tranche de main) comparées à la cible ; signale les « tas de non-erreurs » (ex. 0 % de bluff river sur 74 occasions).
**Détecteurs de tilt**, affichés séparément des règles personnelles, chacun avec son effectif et un verdict seulement à ≥ 100 occasions poolées [SCIENCE] : (a) fenêtre des **12 mains après une main perdue ≥ 20 BB** : VPIP, agression, taux de tapis d'ouverture vs base (Smith, Levere & Kurtzman 2009) ; (b) décision suivant une **main perdue > 1 BB** (Haaf et al. 2021) ; (c) **état de session en perte vs en gain** (Eil & Lien 2014) et arrêt juste après un gain/une perte ; (d) R9 : taux de tapis profonds hors liste ; (e) proxies : CEV par minute de séance, par nombre de tables, par heure, avec intervalles (seuls les écarts hors intervalle sont montrés). Rappel affiché : avec σ ≈ 430, le CEV d'une séance ne prouve rien.

### 6.7 Explications sans IA
Gabarits Jinja2 dans `core/explain/templates/`, remplis uniquement avec des champs calculés ; champ manquant → phrase omise. Chaque explication nomme **l'hypothèse d'adversaire** et donne l'alternative sous l'équilibre. Gabarits à implémenter tels quels (relance/tapis après le flop ; mise river ; tapis/jeter préflop ; face à un limp ; call face à tapis ; c-bet/bluff flop ; 2e mise turn ; taille ; value top paire+ ; SB à 3 ; tapis d'ouverture profond) — texte des quatre premiers dans la v1.1, inchangé, avec l'ajout du bloc :
> Hypothèse : adversaire {{villain_type_fr}} ({{evidence_fr}}). Sous l'équilibre, la meilleure option serait {{alt_best}} ({{alt_ev}} BB).
Exemple attendu, main J8o du 21/10 18h22 : relance au turn d'un joueur à 47 BB (limpeur récurrent de la partie : 4 limps SB sur 4), une paire de Valets sur K-K-J, 39 % requis, range montrée (n = 32) 14 fort / 7 top paire / 5 petite paire / 6 rien, équité ≈ 25 %, payer ≈ −8 BB, garde-fou R1 ; hypothèse : récréatif.

### 6.8 Couche solveur (optionnelle, dernier jalon)
TexasSolver (AGPL, console, macOS ; usage personnel). Bibliothèque HU précalculée : 8, 12, 16, 20, 25 BB ; pots limpés et relancés 2 BB ; 20 textures ; tailles 33/67/tapis ; JSON indexé. Sert de prior d'équilibre et de mode « comparer à l'équilibre ». Pas de solveur à 3 joueurs en v2.

### 6.9 Classifieur d'adversaire (`core/typing/`)
**Événementiel** : une action suffit à poser une étiquette (SmartSpin : « si c'est arrivé une fois, ça arrivera encore » [COACH]) ; **a priori « inconnu = récréatif » sous 10 €** ; bascule « reg » seulement sur marqueurs reg positifs. Marqueurs (`knowledge/markers.yaml`, pondérations initiales à régler sur la base) :

| Marqueur (observable dans l'historique) | Étiquette | Poids initial |
|---|---|---|
| Open-limp du bouton à 15–25 BB | rec (fort) | +3 |
| SB qui limpe ≥ 30 % à ≤ 12 BB | rec | +2 |
| BTN VPIP ≥ 45 % ou ≤ 25 % à 20–25 BB (≥ 8 occasions) | rec | +1 |
| Ouverture > 2 BB au BTN / SB HU, ou c-bet > ½ pot | big_baller (fort une fois ; sizing_tell si vu 2× de suite) | +1 |
| Donk ≥ ⅔ pot | fast_player (checks cappés) | +1 |
| Call de 4e paire ou pire sur deux rues (abattage) | station | +3 |
| Check-back d'une main forte à la river (abattage) | non_value_bettor | +2 |
| Trois checks sans valeur de showdown | under_bluffer | +1 |
| VPIP HU < 75 % sous 15 BB (≥ 8 occasions) | rec passif | +2 |
| Pousse ≥ 70 % des mains, ou 3 tapis de suite, ou tapis à 20 BB | maniac | +2 |
| Pousse serré à 8–10 BB, paie les tapis trop serré, limp/fold HU | nit | +1 |
| Zéro limp + ouvertures uniformes 2–2,5× + open-shoves aux bonnes profondeurs + c-bets 33–50 % + check-raises en pot limpé + push/call ≈ Nash ≤ 10 BB, sur ≥ 10 mains, sans aucun marqueur rec | reg | +3 |

Sortie : `label` (rec / reg / unknown), sous-étiquettes, `confidence`, `evidence` (liste des événements, hand_id). Les étiquettes sont **par partie** (un adversaire est re-typé à chaque tournoi) ; une **mémoire par pseudo** (`villain_memory`) n'est créée qu'à partir de 100 mains cumulées (regs récurrents, surtout ≥ 10 €). Conflit connu à encoder : « > 2 BB » est un marqueur rec chez SmartSpin alors que les regs formés par bitB ouvrent 2,5× → une ouverture 2,5× seule ne pèse rien ; c'est la combinaison qui compte. **Validation** : le classifieur doit retyper les adversaires des mains de référence (section 8, V13).

### 6.10 Adaptation continue (`core/adapt/`)
À chaque import (manuel ou `watch`), dans cet ordre, en moins de 2 minutes pour 1 000 parties :
1. Parser les nouveaux fichiers ; dédoublonner ; vérifier les pots ; marquer les parties coupées.
2. Recalculer CEV, chance, victoires attendues, fourchettes (cumul, fenêtre 60 j / 1 000 parties, demi-vie 500) par limite.
3. Re-typer les adversaires des nouvelles parties ; mettre à jour `villain_memory` pour les pseudos récurrents.
4. Recalculer `population_stats` pour les nœuds touchés (par limite × profondeur × type), avec Wilson et rétrécissement ; comparer fenêtre vs cumul ; émettre les **alertes de dérive** (« à 2 €, le fold face à ta mise flop est passé de 40 % (n = 310) à 29 % (n = 120) sur 60 jours : écart hors intervalles »).
5. Ré-évaluer les spots des nouvelles parties **et** les spots ouverts des 1 000 dernières (les priors ont bougé) ; recalculer les verdicts, les familles, l'audit de range.
6. Re-classer les fuites par `delta_ev × fréquence` ; recalculer les manques et les forces ; choisir le **thème de la semaine** (modifiable).
7. Régénérer les items d'entraînement (nouvelles erreurs → items ; items dont le spot a changé de meilleure option → re-étiquetés) ; recalculer les scores de transfert (le filtre du thème précédent sur les parties depuis le début du thème).
8. Recalculer les détecteurs de tilt, le respect de R8, le signal R9.
9. Recalculer le palier (7.5) et le simulateur ; mettre à jour le planificateur Overdrive.
10. Écrire le **rapport hebdomadaire** (ou de séance) avec un bloc « ce qui a changé depuis la dernière fois » (diff des stats, des fuites, des étiquettes de population).
Règles : aucune stat ne quitte l'état « peu fiable » tant que n < 30 ; changement de limite → nouvelle fenêtre, nouveaux priors tirés du cumul de la limite précédente avec force divisée par deux ; chaque table de `knowledge/` porte une version et une date (ex. table des multiplicateurs Winamax : deux versions circulent, l'ancienne avec un palier x50, l'actuelle sans) ; tout est journalisé dans `adapt_log`.

---

## 7. Modules produit (écrans)

1. **Import et bilan** : zip ou dossier surveillé → bilan de la période ; ordre : niveau de jeu chance retirée, résultat, décomposition (tapis, cartes, multiplicateurs x2 vs x4+), victoires réelles/attendues, CEV glissant, zones et positions, forces, fuites, manques, erreurs classées, règles, tilt, « ce qui a changé ». Style des bilans 3 à 7 (tuiles, courbes, mains en cartes, checklist, lexique).
2. **Replayer** : rue par rue, cartes 4 couleurs, BB et jetons, explication à chaque décision avec hypothèse d'adversaire et alternative équilibre, EV de chaque option, boutons « ajouter à l'entraînement », « cas limite », « mode pré-décision » (la main s'arrête avant chaque décision du joueur, il répond, puis voit).
3. **Mes fuites, mes forces** : par famille, jetons par 100 parties, effectif, tendance 4 semaines, exemples ; deux colonnes coût / gain ; audit de range par nœud ; thème de la semaine.
4. **Entraîneur** : drills préflop (grilles HU et bouton à 3, calls, iso, transitions de niveau, tapis inégaux) ; drills sur mes erreurs (SM-2 : 1, 3, 7, 14, 30 jours ; échec → 1) ; **entrelacement** obligatoire dès qu'un spot est acquis ; **mode pression** (2–4 spots simultanés, 8 s, enjeu affiché, séries à risque) ; mode RNG pour les nœuds mixtes ; drills population (« face à ta mise ⅓ pot au flop, la population jette : 25 / 40 / 55 % ? ») ; score en **EV perdue** (jamais en « bonnes réponses » seules) ; après chaque drill équilibre : « comment ce type d'adversaire jouerait-il ? » ; 50–100 mains/jour, séances de 15 min ≈ 30 décisions ; tableau de transfert (drill vs vraies mains).
5. **Progression et paliers** (`config/ladder.yaml`, valeurs initiales) : (1) 2 € à 2 tables : 1 000 parties à CEV corrigé ≥ +55 et 0 infraction au garde-fou R1 ; retour à 1 € sous 100 € jusqu'à 150 € ; (2) 2 € à 3 tables, même critère ; (3) 5 € à 375 €, retour à 2 € sous 250 € (visé fin janvier 2027) ; (4) 5 € à 3 puis 4 tables : ≥ +55 sur 3 000 parties ; (5) 10 € à 1 000 €, retour sous 700 €. Simulateur (Monte Carlo : P(win) du CEV, multiplicateurs de la table officielle datée, règle de retour ; variante bootstrap). Avertissement « CEV à N tables inférieur de X à 2 tables (n = …) ».
6. **Coach de séance** : échauffement (2–3 min : thème, dernières fuites corrigées, 10 questions de rappel, respiration, téléphone), carte « injection de logique », chrono de bloc 60–90 min avec pause forcée, bouton « tilt » (arrêt, pause 10 min), cool-down (mental hand history, note A/B/C), détection des infractions R8 et des signaux de tilt après import, objectifs de process du jour, **planificateur Overdrive / Challenge** (bonus par 24 h, Miles, Challenge Expresso).
7. **Coach hebdomadaire** : rapport auto (fuites classées, transfert du thème précédent, audit de range, dérives de population, palier), journal « hypothèse → drill → relance du filtre », vue inchworm, **export d'un pack de mains** (texte + explications) pour un Discord ou un coach humain.
8. **Vu par les regs** : exactement les stats du HUD Winamax calculées sur le joueur, 60 jours glissants : 3 joueurs **BVTP** (VPIP volontaire depuis le bouton), **PFR**, **LSB** (complète la SB sans relancer après fold du bouton), **MAINS** ; tête-à-tête **BTPR** (relance préflop depuis le bouton), **C-BET** (mise flop après avoir été dernier relanceur), **BBFR** (BB couchée face à une relance du bouton), **MAINS** [OFFICIEL] — avec commentaire « ce qu'un reg en déduit ».

---

## 8. Validation : tests obligatoires

`spinlab validate` recalcule et échoue hors tolérance. Les reconstructions successives du pipeline se sont écartées de ±1 à ±2 de CEV et ±1 € entre elles (bilans 13, 15) : les tolérances en tiennent compte.

**V1 — Parser** : tournois = fichiers d'historique ; 0 main perdue ; au 21/10 18h29 : 813 Expresso, 13 385 mains ; parties coupées détectées (26/09, 06/10, 13/10) ; 20/10 18h23 sans résumé → défaite ; freeroll exclu ; pots par couches = pots réels ; import deux fois du même zip → 0 doublon.

**V2 — Euros (±0,01 €)**, exclusions des bilans : 506 parties du 20/07 au 14/10 17h32 : +71,25 € ; 547 parties au 15/10 15h56 : +80,25 € ; 1 € : 459 parties, +75,00 € ; 1 € depuis le 08/10 : 229 parties, −13,00 €.

**V3 — CEV `last_action` (±2)** : 506 → +36 ; 547 → +40 ; 1 € → +54 ; 1 € depuis 08/10 → +81 ; par période : bilan 3 (163, 20/07 → 30/09) +11 ; bilan 4 (68, 01–02/10) +40 ; bilan 5 (81, 03–07/10) −10 ; bilan 6 (84, 08–11/10) +72 ; bilan 7 (110, 11–14/10) +76 ; bilan 8 (41, 14–15/10) +96. Zones depuis 08/10 (±4) : HU préflop +41, 3J postflop +26, 3J préflop +6, HU postflop +5, limpés −11 ; positions (±4) : BTN +35, SB HU +28, BB HU +18, BB 3J +1, SB 3J −4.

**V4 — CEV `hero_called` (±2)** : bilan 7 → +78 ; bilan 4 → +35 ; 2 € au 21/10 21h52 (292 parties) corrigé +10 (±4).

**V5 — Tapis** : 1 293 all-in, 630 gagnés / 638 attendus (±1 / ±3).

**V6 — Euros 2 € au 20/10 17h32 (232 parties, `winner`)** : victoires 93 réelles / 79,9 attendues (±0,5) ; jeu −36,9 € (±1) ; tapis +72,8 € (±1,5) ; multiplicateurs −46,0 € (±0,5) ; corrigé −7 (±4). **V6 bis (`pool`)** : mérité +5,39 € (547, ±0,30), +13,85 € (459 à 1 €, ±0,30), +18,67 € (229, ±0,50).

**V7 — Constantes** : point mort `pool` 37,6 / `places` 38,0 / `winner` 40,7 (±0,1) ; mérité(point mort) = 0 ; multiplicateur moyen 2 € = 2,790, vainqueur 2,774 (±0,001) ; R3 : 228 et 502 combos ; Nash HU calculé 10 BB : push 58 ± 2, call 37 ± 2 ; RangeMyHand BTN : 40,3 / 34,7 / 33,0 / 30,3 / 26,0 % à 5 / 8 / 10 / 12 / 15 BB (±0,1) ; SPR après min-raise/call HU à 12 BB = 2,5.

**V8 — Population 1 €** : valeurs de 6.4 (±5 points), avec Wilson affiché.

**V9 — Détecteur (verdict exact)** :
- `mistake` + garde-fou R1 (adversaires non typés reg) : 4s2h 15/10 15h57 (BB 16,2 BB, 3J, 4c Ks Kh, re-tapis petite paire sur relance d'un joueur à 22,5 BB → K7, K4) ; 99 20/10 16h46 (25 BB, J-J-8, re-tapis sur check-raise d'un joueur à 25 BB → J6) ; A2o 19/10 21h14 (SB 22 BB, 7-A-8, re-tapis sur relance d'un joueur à 23,5 BB → AJ) ; AJo 19/10 21h52 (BB 25 BB, Q-8-3 puis A, re-tapis sur relance turn d'un joueur à 25 BB → 33) ; J8o 21/10 18h22 (K-K-J, relance turn à 15 BB d'un joueur à 47 BB, call puis call tapis river → T9 ; gagnée, `mistake`, hypothèse récréatif).
- `mistake` + R2 : Ks2c 15/10 15h33 (mise turn puis river 6,4 BB hauteur Roi contre un joueur à 5,5 BB, pot 8 BB) ; Qh8c 15/10 4h07 (mise river 3,2 BB 2e paire → K8), `river_bet_weak_pair`.
- `mistake` + R3 : K8o 21/10 16h23 (BB 25 BB, call tapis 12,5 BB → AJ). `mistake` + R7 : K9 15/10 15h15 (check-raise tapis 16,1 BB sans rien sur 8c 7h Ad).
- `mistake` par EV : J6o 21/10 21h32 (3J, K-6-T-9-J trois cœurs, mise river 4 BB deux paires, relance tapis 21 BB du bouton, call 17 BB → QT ; population 26/31 ≥ deux paires) ; QQ 20/10 15h45 (BTN 27 BB, T-6-9-3-4, tapis river 19,6 BB dans 15,5 BB après call flop et turn → T6), `river_overbet_one_pair`.
- `good`/`strong` : KK 20/10 15h58 (+25 BB) ; 76s 20/10 17h11 (+24) ; T5s 21/10 16h50 (+26) ; AK 21/10 17h31 (+14,6) ; 22 21/10 18h27 (+11,7) ; 76 assortis 21/10 soir (+7) ; 42o 21/10 soir (+8,1).
- `neutral`/`borderline`, jamais `mistake` par règle : 98s 20/10 15h25 (call tapis top paire flop sec, jugé correct) ; 7h4h 15/10 (re-tapis 7-6-5, 26 %) ; Q3s 21/10 21h10 (joueur à 12,8 BB, hors R1).
- Manques : 0 bluff river sur 74 occasions historiques → `river_no_bluff` dans l'audit de range.

**V10 — Simulateur** (départ 150 € à 2 €, retour à 1 € sous 100 € jusqu'à 150 €, objectif 375 €) : CEV +81 → ≈ 99 %, médiane ≈ 1 820 parties (25–75 % : 1 160–2 830), retour à 1 € ≈ 31 % ; CEV +62 → ≈ 72 % sur 8 000, médiane ≈ 2 880, faillite ≈ 9,5 % (±3 points, ±15 % sur les médianes).

**V11 — Unitaires** : équité ; SM-2 ; entrelacement (aucune série de > 3 items du même nœud) ; paliers ; gabarits (aucun champ vide) ; R9 : 11/563 = 2,0/100 (le bilan 9 affichait 2,7, ratio brut retenu), 17/3 749 = 0,45/100 ; Wilson : 4/10 → intervalle ≈ [0,17 ; 0,69] ; rétrécissement : 4/10 avec prior 0,259 et force 60 → ≈ 0,28.

**V12 — Adaptation** : import incrémental = recalcul complet (mêmes chiffres) ; changement de limite → fenêtre remise à zéro ; une dérive injectée (fold-to-bet passé de 0,40 à 0,25 sur 150 occasions) déclenche l'alerte ; les items d'entraînement se régénèrent.

**V13 — Classifieur** : Le joueur à 47 BB de la main J8o (4 limps SB sur 4, aucune relance sauf un 3-bet K9o) → rec (limpeur) ; un adversaire qui limpe le bouton à 20 BB → rec fort ; un adversaire sans limp, 2 BB uniformes, open-shoves à 8–12 BB, c-bets ⅓ pot sur 12 mains → reg ; adversaire sans événement → unknown traité en rec sous 10 €.

---

## 9. Plan de construction en 14 jours et gestion des crédits

| Jours | Jalon | Livrable | Passage |
|---|---|---|---|
| 1 | **M0 squelette** | repo, `CLAUDE.md`, `make dev/test`, SQLite, fixtures (3 historiques + 3 résumés réels), `knowledge/` avec `stakes.yaml` (tables officielles datées) | V1 sur fixtures |
| 2–3 | **M1 parser + CEV + import incrémental** | import, spots, CEV (deux méthodes), victoires attendues, chance, mérité (trois modes), fourchettes bootstrap, dédoublonnage, `watch` | V1, V2, V3, V4, V5, V6, V6 bis, V7 (hors Nash), V12 (import) |
| 4 | **M2 base de connaissances préflop** | Nash HU calculé ; import RangeMyHand ; calls à 3 ; `preflop_3max.yaml`, `preflop_hu.yaml` (tables 3.2–3.3) ; équité | V7 (Nash, RMH) ; tests d'équité |
| 5–7 | **M3 typage + population + décision + verdicts** | classifieur, population par nœud × profondeur × type avec Wilson et rétrécissement, EV par option sous hypothèse, verdicts, familles, coût vs main réelle, audit de range, `postflop_rules.yaml`, `exploits.yaml` | V8, V9, V13 |
| 8 | **M4 explications + bilan + replayer** | gabarits avec hypothèse d'adversaire, page bilan, replayer avec pré-décision | bilan 8 reproduit ; gabarit J8o conforme ; aucun champ vide |
| 9–10 | **M5 entraîneur** | drills préflop/erreurs/population, SM-2, entrelacement, pression, RNG, EV perdue, transfert | Le joueur s'entraîne une séance complète |
| 11 | **M6 adaptation + coach** | pipeline 6.10 complet, alertes de dérive, rapport hebdo, thème, journal, export pack, détecteurs de tilt, R8/R9 | V12 complet ; V11 |
| 12 | **M7 paliers + séance + Winamax** | échelle, simulateur, coach de séance (scripts mental, chrono, Overdrive/Challenge), panneau « vu par les regs » | V10 ; le joueur fait un bilan seul |
| 13 | **M8 finition** | tableau de bord, polish, documentation utilisateur, `NOTES.md` à jour | relecture complète par le joueur |
| 14 | **M9 solveur (optionnel)** | bibliothèque TexasSolver HU | seulement si M0–M8 sont verts ; sinon réserve |

Si le planning dérape, couper dans l'ordre : M9, drills population, panneau « vu par les regs », planificateur Overdrive, export pack, scripts mental (garder le chrono et le bouton tilt). Ne jamais couper V1–V9, V12, V13.

**Règles de dépense** : tests du critère de passage écrits avant le code ; un commit par jalon ; pas de refonte après M1 ; interdits : UI lourde, authentification, cloud, Docker, microservices, optimisation prématurée, réécriture du parser pour un format non observé ; blocage > 2 h → `NOTES.md`, contourner ; chaque fin de journée : « fait / reste / décisions ».

---

## 10. Hors périmètre v2

Lecture d'écran ou de fichiers pendant le jeu ; HUD ; solveur à 3 joueurs ; autres rooms (prévoir l'interface du parser) ; Nitro / Spin Flash (300 jetons) ; multi-utilisateurs ; mobile ; sommeil, sport, alcool ; valeur exacte du rakeback (champ manuel : à 1–5 €, Overdrive rend ≈ 2 à 9 % du rake selon le statut et le Boost [OFFICIEL + CALCUL], très loin des 25 % qui comptent à 10 €).

---

## 11. Changements v2 et réponses aux questions ouvertes

1. **Règle 1 situationnelle** (demande du joueur) : le moteur évalue payer/jeter/re-tapis contre le type d'adversaire, la taille, le SPR et le tableau ; la règle stricte n'est plus qu'un garde-fou sans données (3.5). Le garde-fou reste strict parce que les données du joueur (26/31 relances river ≥ deux paires ; 6 violations en trois jours) et les mesures des pros (rivers sous-bluffées de 6–12 points) le justifient contre un inconnu.
2. **Face à un limp entre 12 et 15 BB** : les deux lignes (tapis grille 3, iso 3 BB) sont évaluées et acceptées quand elles sont à < 0,3 BB ; le moteur recommande la meilleure contre le type.
3. **Parties coupées** (« convention actuelle ») : trois fichiers d'export s'arrêtent avant la fin de la partie (26/09, 06/10, 13/10). Les bilans comptent celle du 26/09 comme une défaite et retirent les deux autres des totaux tout en analysant leurs mains. C'est conservé, configurable dans `config/exclusions.yaml`.
4. **Règle « diviser par deux »** remplacée par la grille Nash à 3 joueurs importée (0,57 × HU en secours) : 3–4 points de range sur le spot le plus fréquent du format.
5. **R5** : la ligne limp/jam du solveur à 8–10 BB est une option évaluée, pas une erreur.
6. **Les cinq leviers** sont encodés en fonctionnalités (3.7) ; le classement est celui que les pros citent, pas une mesure.
7. **Adaptation continue** : pipeline 6.10, fenêtres, dérive, re-typage, régénération des drills, rapport « ce qui a changé ».
8. **Détecteurs de tilt** fondés sur la littérature, séparés des règles d'horloge personnelles.
9. **Winamax** : tables de multiplicateurs datées (deux versions circulent), Overdrive (1er octobre 2026 ; « Wakeback » n'existe pas), HUD intégré 60 jours et ses définitions, RTA = fermeture, format d'historique sans horodatage d'action.
10. **Validation** étendue (V12 adaptation, V13 classifieur, Nash/RMH).

---

## Annexe A — Formules et constantes

- **Table officielle Winamax 2 € (sur 10 M)** : x2 5 363 697 ; x3 3 324 202 ; x4 800 000 ; x5 400 000 ; x10 100 000 ; x20 10 000 ; x100 2 000 ; x1 000 100 ; x500 000 1. Moyenne 2,790 ; vainqueur 2,774 ; 2e 0,0096 ; 3e 0,0064 ; partage 80/12/8 à partir de x100 (0,021 % des parties). Tables 1 € / 5 € / 10 € : x2 53,1 / 52,5 / 52,5 %, x3 33,2 / 33,3 / 33,3 %, x4 8,5 / 9 / 9 %, x20 0,10 / 0,15 / 0,15 % ; même moyenne 2,79. Rake 7 % de 1 € à 250 €, 8 % à 0,25 et 0,50 €. Une ancienne table (palier x50, x2 ≈ 59 %) circule encore : stocker avec version et date [OFFICIEL + CALCUL].
- **Point mort** : `pool` 1500/2,79 − 500 = +37,6 ; `places` p × 2,774 + (1 − p) × 0,008 = 1 → +38,0 ; `winner` 1500/2,774 − 500 = +40,7.
- **EVROI** = ((CEV/500) + 1)(1 − rake) − 1 → +40 ≈ +0,4 % ; +50 ≈ +2,3 % ; +60 ≈ +4,2 % ; +80 ≈ +7,9 %. **1 point de CEV** = 3 × cave × 0,93 / 1500 → 0,0037 € (2 €), 0,0093 € (5 €), 0,0186 € (10 €).
- **Équité requise** = to_call / (pot + to_call). **Folds nécessaires** pour un bluff de taille s = s/(1+s). **SPR** HU après min-raise/call = (S − 2)/4 ; à 3 après 2,5× payé, SB couchée = (S − 2,5)/5,5.
- **IC 95 % du CEV** = ±1,96 σ/√n (σ ≈ 400–460) ; **erreur-type d'une fréquence** = √(p(1 − p)/n_occasions), intervalle de Wilson ; **rétrécissement** p = (succès + α0)/(essais + α0 + β0), α0 + β0 = 60.
- **Overdrive (1er oct. 2026)** [OFFICIEL + CALCUL] : 2 Miles par € de rake (Expresso) ; statuts mensuels Chrome 0–25 Miles (0,10 € / 12 Miles), Aluminium 25–125 (0,50 € / 40), Bronze 125–500 (×1,25 ; 1 € / 75), Silver 500–1 500 (×1,5 ; 2 € / 140), Gold 1 500–3 000 (×2 ; 5 € / 360), Platinum 3 000–25 000 (×2,5 ; 10 € / 750) ; Boost +25 → +100 % par déblocage consécutif toutes les 24 h, 48 h cumulées max ; cashback implicite ≈ 1,7 % Chrome, 3,3 % Bronze, 4,3 % Silver, 5,6 % Gold (doublé avec Boost permanent). Exemple : 1 000 parties/mois à 2 € = 140 € de rake → Bronze → ≈ 4,7 € (≈ 9,3 € boosté).
- **Grilles R3** : 228 combos (17,2 %) et 502 combos (37,9 %).

## Annexe B — Glossaire pour l'agent

CEV : jetons gagnés par partie, chance des tapis retirée. Corrigé : CEV moins la chance des cartes reçues. BB : grosse blinde. Cave : prix d'une partie. Reg : joueur régulier. Récréatif : joueur occasionnel. Limp : payer la blinde sans relancer. Iso : relancer un limp. C-bet : mise de continuation. Nash : équilibre tapis/jeter. Fold equity : probabilité que l'adversaire jette. Range : ensemble de mains possibles. Tapis effectif : plus petit des tapis en jeu. SPR : tapis restant ÷ pot. Nodelock : imposer au solveur le jeu réel d'un adversaire. MDF : fréquence de défense minimale. Cooler : deux très fortes mains l'une contre l'autre. Occasion : situation où une stat pouvait se produire. Wilson : intervalle de confiance d'une proportion. Rakeback : part de la commission rendue. RTA : aide en temps réel, interdite.

## Annexe C — Ce que le joueur attend de l'interface

Mots simples, jargon défini au survol ; cartes en 4 couleurs ; montants en BB avec jetons entre parenthèses ; le niveau de jeu chance retirée avant le résultat en euros ; chaque pourcentage avec son effectif et son intervalle ; chaque recommandation avec son hypothèse d'adversaire ; un seul thème à la fois ; style des bilans 3 à 7.

## Annexe D — Ce que le logiciel ne remplace pas (à afficher dans « À propos »)

Un humain qui relit tes mains au début (« utilité marginale élevée »), des amis meilleurs que toi, la réflexion à deux ; le volume ; le staking ; la cause racine du tilt (« le contrôle est un pansement »), le sommeil, le sport ; la patience : rien ne distingue +40 de +50 sous ≈ 7 000 parties, et le logiciel doit le dire au lieu de trancher.

## Annexe E — Sources principales

Rapports : « Les pros ne gagnent pas +80 en haut » et « Encoder le coach qui gagne en Expresso » (dans le projet Poker, avec leurs ~250 références). Stratégie : GTO Wizard (Top 5 Mistakes in Spin & Gos ; Isolating Limpers in Short Stack HU ; Stack-to-Pot Ratio ; Four-Point Checklist ; Value Bluffing from the Button ; Small Blind Big Problems ; Crush Calling Stations ; Principles of River Play ; Nodelocking), GTO Gecko (Spin & Go strategy), SimpleGTO (Spin & Go preflop), HoldemResources (tables HU), RangeMyHand (github.com/hasuwini77/push-fold-ranges, CC BY 4.0), SmartSpin/PokerStrategy (weak Spin players), bitB Spins (guides Expresso/Nitro/Spin), Kill Tilt (forum Expresso), Poker Sciences (cours Spin). Apprentissage : PokerListings (Squire1888), PokerStrategy (coffeeyay, Epistokrat, SpinLegends), Card Player (Rabichow), O'Kearney, Galfond, Holz ; Roediger & Karpicke 2006, Cepeda et al. 2006, Rohrer & Taylor 2007, Dunlosky et al. 2013, Low et al. 2020, Laakasuo et al. 2015, Charness et al. 2005, Macnamara et al. 2014 ; Tendler, Roe & Carter. Mesure : 2+2 (variance cEV), Hand2Note, PokerTracker, Poker Spin Tracker, DeucesCracked ; Smith, Levere & Kurtzman 2009 ; Eil & Lien 2014 ; Haaf et al. 2021. Winamax : pages Expresso, HUD, Overdrive, statuts, CGU ; FPDB et pkrhistoryparser (format).
