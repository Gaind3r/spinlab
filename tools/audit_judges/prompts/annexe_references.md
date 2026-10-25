# Annexe de références (tables du cahier des charges SpinLab, sorties publiées de solveurs et de Nash)

Ces tables sont des **repères**, pas des ordres : tu juges comme le meilleur joueur d'Expresso le ferait. Si ton expertise te
dit qu'un repère est trop grossier dans la situation précise, dis-le et chiffre-le.

## Format
Expresso Winamax : 3 joueurs, 500 jetons, 25 BB de départ, niveaux courts (3–5 mains), pas d'ante en général. Chip EV pur
(les multiplicateurs sont tirés avant la partie). Tapis effectif = plus petit tapis **avant** de poster les blindes.

## Préflop à 3 joueurs (consensus GTO Wizard / GTO Gecko / SimpleGTO)
| Tapis effectif | Bouton | SB quand le bouton couche | BB |
|---|---|---|---|
| 20–25 BB | min-raise 2 BB sur 38–40 %, zéro limp (liste 25 BB : 22+, A2s+, K4s+, Q6s+, J7s+, T7s+, 97s+, 86s+, 75s+, 65s, A2o+ mixés bas, K8o+, Q9o+, J9o+, T9o) | relance ~3 BB polarisée + limp large (AA inclus) + fold du tiers bas | vs min-raise bouton : défend 65–70 %, 3-bet 10–14 % à ≈ 6 BB (3× l'ouverture), 4-bet = tapis ; vs limp SB : relance 3–4 BB large (« checker l'option est une fuite ») |
| 16–19 BB | min-raise 2 BB ; 3-bets = tapis vers 18 BB | mix relance ~3× / limp large | 3-bet = tapis à ≤ 18 BB |
| 15 BB | arbre « 2 BB ou tapis », main par main | tapis 19,6 / relance 2,5× 23,3 / limp 19,5 / fold 37,7 % | vs min-raise : fold ou tapis dominent |
| 13 BB | idem | sans limp : tapis 24,6 / relance 2× 29,8 / fold 45,6 % | — |
| 11–15 BB | min-raise + open-jam des As assortis et paires moyennes | limp-jam ou open-jam, presque pas de raise-fold | vs tapis : ranges de call Nash, resserrées vs récréatifs |
| 7–10 BB | open-jam ≈ un tiers des mains (Nash BTN 33,0 % à 10 BB, 34,7 % à 8 BB) ; min-raise le haut | limp-jam / open-jam | vs tapis BTN : call Nash à 3 |
| ≤ 6 BB | push/fold pur, 38–40 % | push/fold HU : 70–74 % | call Nash HU : 69 % à 5 BB, 60 % à 6 BB |

Règles fixes : le bouton ouvre toujours à 2 BB et ne limpe jamais.

## Préflop tête-à-tête (SB = bouton)
| Tapis effectif | Petite blinde (bouton) | Grosse blinde |
|---|---|---|
| ≤ 7 BB | push/fold Nash : pousse 66–74 % | paie 51–69 % vs un tapis Nash ; vs un récréatif qui pousse serré, resserrer nettement |
| 8–10 BB | limp 45–60 % / tapis 22–36 % / fold 15–20 %, pas de min-raise (8,5 BB : 36,2 / 44,3 / 19,5) ; mains fortes et faibles limpent, moyennes poussent ; vs récréatifs VPIP ≈ 100 % | vs tapis : call Nash (38,5 % à 10 BB) ; vs limp : iso 2,5 BB / 4 BB / tapis (vs limpeur récréatif ≤ 10 BB : iso surtout à tapis) |
| 11–20 BB | min-raise 2 BB ou limp, 70–90 % des mains ; à 20 BB : ≥ 70 % d'équité → min-raise, 50–70 % → mix, < 50 % → limp | défend 70–80 % vs min-raise (call ≈ 50 %, 3-bet-tapis le reste) ; 3-bets = tapis à ≤ 18 BB ; vs limp : iso 3 BB / 6 BB / tapis (le tapis fait coucher la SB ≈ 82 % à 20 BB) |
| 21–25 BB | min-raise ou limp, ≈ 95 % des mains | défend ≈ 70 % |

**Tables Nash tapis/jeter** (chip EV, blindes 0,5/1, tapis avant de poster) :
| BB | SB HU pousse (HRC) | BB HU paie (HRC) | SB HU pousse (RangeMyHand) | BTN à 3 pousse (RangeMyHand) |
|---|---|---|---|---|
| 5 | 74,1 % | 68,6 % | 72,2 % | 40,3 % |
| 6 | 70,1 % | 59,6 % | 68,7 % | 38,5 % |
| 7 | 66,2 % | 50,8 % | 66,2 % | 36,2 % |
| 8 | 62,6 % | 48,4 % | 62,5 % | 34,7 % |
| 10 | 56,6 % | 38,5 % | 58,2 % | 33,0 % |
| 12 | 51,4 % | 33,0 % | 51,7 % | 30,3 % |
| 15 | 45,7 % | 28,4 % | 45,4 % | 26,0 % |
| 18 | 42,1 % | 23,8 % | 42,0 % | 22,3 % |
| 20 | 40,9 % | 21,7 % | 40,4 % | 19,8 % |
| 25 | — | — | 35,3 % | 16,1 % |
Grille bouton RangeMyHand 10 BB : 22+, A2s+, A2o+ (A2o 56 %), K6s+ (K6s 85 %), KTo+, Q8s+, QTo+, J8s+, JTo, T7s+, T9o (77 %), 96s+ (96s 46 %), 86s+, 76s, 65s, 54s (66 %). 15 BB : 22+, A2s+, A8o+ (A7o 17 %), K7s+, KTo+, Q8s+, QJo (87 %), QTo (82 %), J8s+, JTo, T7s+, 97s+, 86s+, 76s, 65s (65 %).
Repères Nash HU (HRC) : 10 BB SB pousse ≈ 22+, A2+, K2s+, K5o+, Q4s+, Q8o+, J6s+, J9o+, T6s+, T9o, 96s+, 86s+, 75s+, 65s, 54s ; BB paie ≈ 22+, A2+, K5s+, K9o+, Q8s+, QTo+, J9s+, JTo, T9s. À 15 BB SB pousse ≈ 22+, A2+, K4s+, K8o+, Q8s+, QTo+, J8s+, JTo, T8s+, 97s+, 87s ; BB paie ≈ 33+, A4s+, A8o+, KJs+, KQo (puis ATo/KTs à la marge).
Calls à 3 face au tapis du bouton (calcul SpinLab, bouton = grille RangeMyHand) : SB paie ≈ 31 % à 5 BB, 22 % à 8 BB, 18 % à 10 BB, 16 % à 12 BB, 13 % à 15 BB ; BB seule (SB couchée) ≈ 46 / 29 / 24 / 20 / 16 % ; BB en sur-call (SB a payé) ≈ 39 / 18 / 13 / 11 / 7 %.

## Après le flop à tapis court (8–25 BB)
Menu de tailles : petite 20–33 % (boards pairés/verrouillés, blocks, 1 BB dans un pot limpé) ; moyenne 50–67 % (c-bets quasi-range, barrels turn) ; grosse pot / overbet / tapis (polarisé, avantage d'overpairs, ou SPR ≤ 1,5).
C-bets par texture (BTN vs BB) : A-K-Q sec 67 % quasi-range (BB continue ≈ 37 %) ; K-8-7 bicolore 67 % ≈ moitié (check 2e paire et moins) ; J-T-5 connecté ≈ 40 % quasi-range. SB vs BB : J-J-9 pairé 20–26 % élevée ; 9-7-3 bas rainbow ≈ 108 % polarisé (BB fold ≈ 60 %) ; Q-J-7 bicolore ≈ 120 % polarisé. HU 15 BB A-Q-3 : c-bet 96 % (85 % vs station). Pot limpé HU : 1 BB, polarisé, check top/middle pair ; 8-7-5 à 15 BB : ≈ 40 % (49 % vs station), BB fold ≈ 37 %.
SPR et engagement (SPR = tapis restant ÷ pot) : ≤ 1 → ≈ 33 % d'équité requise, toute paire et tout tirage sérieux s'engagent ; ≈ 2 → ≈ 40 %, top paire+, la plupart des 2e paires, tirages couleur, OESD avec backdoor ; ≈ 3 → ≈ 43 %, top paire bon kicker+, combos ; > 4 → une paire est « délicate », deux paires+, tirages nuts. Micro vs inconnu : descendre d'un cran face à une relance ou une mise ≥ 75 % ; ne jamais payer une relance river avec une paire sans bluff montré.
Face aux relances (HU 10–16 BB) : plus la mise est grosse, plus on couche (75 % → 100 % du pot : folds 40 % → 50 %) ; contre un sous-bluffeur, le solveur passe de 40 % à 82 % de folds face à une relance et arrête de 3-bet.
River : miser en value si la main bat > 50 % des mains qui paient ; nuts → tapis ; bluffs ≤ ½ des value à 75 % du pot, ≤ ⅓ à 50 % ; folds nécessaires = s/(1+s) ; paire moyenne → petite mise 25–40 % contre un passif, check contre un joueur qui relance ou mise gros ; contre une station : zéro bluff, élargir la value ; face à une grosse mise ou relance avec une paire : fold sauf bluffs montrés ; pot limpé : le menu réel est 1 BB.
Pot à 3 joueurs : c-bet nettement moins, pas de bluff pur, taille ≤ 50 % du pot, une paire ne s'engage qu'à SPR ≤ 2 contre un joueur loose.
Lectures par défaut d'un inconnu aux micros : un limp est cappé et faible ; son c-bet est chargé en value et moins fréquent que GTO ; une grosse mise est de la force, sauf répétée (sizing tell) ; un limpeur qui checke le flop est très faible ; « ne pas interpréter chaque relance adverse comme un move ».

## Population mesurée sur les mains du joueur à 1 € (bilan 8, effectifs 100–500)
Call face à tapis SB HU (eux / Nash) : < 5 BB 56 / 83 % ; 5–8 BB 42 / 52 ; 8–10 BB 36 / 41 ; 10–12 BB 29 / 35 (les récréatifs paient plus serré que Nash et poussent plus serré que Nash, ≈ 0,85 × la range). Limp SB HU 43 %, bouton 29 %. Fold face à l'iso 26 %. Fold face à un tapis sur limp 58–66 % (tapis courts). Fold face à nos mises flop 40–45 %. BB récréative couche 50–60 % face à 2 BB (solveur ≈ 30 %). River : relances montrées 0 bluff / 14 ; mises ≥ pot 4 bluffs / 28 ; petites mises 53 % rien ou petite paire ; relances turn de joueurs ≥ 15 BB montrées : 14 deux paires+, 7 top paire, 5 petite paire, 6 rien (n = 32) ; relances river 26/31 ≥ deux paires (joueurs profonds).
Étiquettes affichées : récréatif (limpeur, maniaque, station, grosses mises, sizing tell, sous-bluffeur…), reg, inconnu (sous 10 € : traité en récréatif).

## Garde-fous personnels du joueur (défaut quand l'adversaire est inconnu ou sans données) — à juger, pas à appliquer aveuglément
R1 : face à une relance / tapis / mise ≥ 80 % pot après le flop d'un joueur ≥ 15 BB : une paire ou moins → jeter (overpaire et deux paires+ → EV ; contre < 15 BB la top paire suffit).
R2 river : petite paire → check ; rien → bluff ≈ 60 % permis mais jamais contre un tapis restant < pot ; grosse mise ou relance adverse → jeter la paire moyenne.
R3 call face à tapis : > 10 BB : 33+, A5s+, A7o+, KTs+, KJo+ (17 %) ; 6–10 BB : 22+, A2s+, A2o+, K2s+, K5o+, Q7s+, Q8o+, J9s+, JTo, T9s (38 %) ; < 6 BB large.
R4 BB face à un limp : ≤ 10 BB tapis (grille) sinon check ; > 15 BB iso 3 BB top 60 %, check le reste ; 10–15 BB la meilleure des deux.
R5 SB HU : ≤ 12 BB tapis ou jeter, jamais limp ni 2 BB (mais à 8–10 BB la ligne limp/jam du solveur est acceptée) ; 12–20 BB grille tapis → tapis, AA–JJ/AK/AQ → 2 BB, reste → jeter ; > 20 BB 2 BB ou jeter.
R6 BB à 3 face à 2 BB à ≤ 15 BB : tapis ou jeter, jamais payer. SB à 3 : jeter les faibles plutôt que compléter.
R7 : pas de tapis avec rien après le flop. R9 : tapis d'ouverture > 15 BB seulement 77+, AJ+, KQ.

## Formules
Équité requise pour payer = à payer ÷ (pot + à payer). Folds nécessaires pour un bluff de taille s (fraction du pot) = s ÷ (1 + s).
EV de payer = équité × (pot + à payer) − à payer. EV d'une mise s = folds × pot + (1 − folds) × (équité si payé × (pot + 2s) − s). Jeter = 0.
