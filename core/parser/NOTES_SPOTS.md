# NOTES — extraction des spots (`core/parser/spots.py`, `core/parser/handclass.py`)

Décisions prises « au plus raisonnable » là où la section 5.3 du cahier des charges et le brief ne tranchent pas.
Vérifiées sur les 3 fixtures et sur `data/raw` (869 tournois, 14 341 mains, 23 873 décisions du héros).

## Périmètre

- **Un spot par action volontaire du héros** (`fold / check / call / bet / raise`), jamais pour les blindes. Sur
  `data/raw` : 23 873 spots = 23 873 actions volontaires (le test `fulldata` le vérifie main par main).
- Tout vient de `hand.actions` (`pot_before`, `to_call`, `stack_before`, `to_amount`, `is_allin`) ; aucune base,
  aucun accès web. Les tournois `ignored` (freeroll 6-max WiPT) passent sans exception mais sont exclus des invariants.

## Tapis, bandes, positions

- `eff_stack_bb` = plus petit `stack_start` (avant de poster) entre le héros et les adversaires **non couchés** au
  moment de la décision, en BB du niveau. En multi-way le plus petit des trois ; `features["eff_stack_vs_villain_bb"]`
  donne le tapis effectif face au seul adversaire affronté.
- `depth_band` sur la valeur réelle (pas l'arrondi) : `< 7,5 → ≤7`, `< 12,5 → 8–12`, `< 17,5 → 13–17`, sinon `18–25` ;
  `features["deep"] = True` dès `≥ 25,5 BB` (≥ 26 arrondi). 25 BB exactement (500/20 au niveau 1) n'est pas « deep ».
- `hero_position` = position du parser (en HU : SB = bouton). `players_in_hand` = joueurs non couchés (joueurs à tapis
  compris) ; `features["players_live"]` = joueurs non couchés **et pas à tapis** (ceux qui peuvent encore agir) ;
  `features["players_dealt"]` = joueurs servis.
- Ordre de parole calculé par sièges (préflop : après la BB ; postflop : après le bouton), ce qui couvre le bouton mort,
  le HU (BB parle d'abord postflop) et les tables 4–6 joueurs du freeroll.

## `facing`

- **Préflop** : `nothing` si personne n'a relancé ni limpé avant le héros ; `limp` si un ou plusieurs adversaires ont
  payé la BB sans relance (SB qui complète comprise) ; `minraise` si la dernière relance adverse est **exactement 2 BB**
  (`to_amount == 2 × bb`, même sur un limp) ; `raise` sinon ; `3bet` dès la 2e relance de la rue (les 4-bets sont
  étiquetés `3bet` aussi, le vocabulaire n'a pas de `4bet` ; `features["n_raises_preflop"]` garde le compte).
- **`shove`** : relance/mise adverse `and is all-in`, **ou** payer met le héros à tapis (`to_call ≥ tapis restant`),
  **ou préflop seulement** `to_call ≥ 50 %` du tapis effectif restant (`min(tapis restant du héros, tapis restant de
  l'adversaire après sa relance)`) — autrement dit une relance d'au moins un tiers du tapis vaut un tapis. Postflop, une
  grosse mise non all-in reste `bet` (la taille est dans la bande) : le brief dit « un tapis postflop → shove », pas plus.
  La qualification d'origine est conservée dans `features["facing_raw"]`.
- **Postflop** : `nothing` si aucune mise sur la rue ; `bet` ; `donk` = mise d'un joueur qui n'était pas l'agresseur de
  la rue précédente et qui parle **avant** cet agresseur (encore en jeu) ; `raise_postflop` ; `checkraise` si le
  relanceur avait checké sur la rue. Pas d'agresseur précédent (pot limpé) → jamais `donk`.
- `facing_size_band` : jetons ajoutés par l'action adverse ÷ pot avant cette action (`amount / pot_before`). `None` pour
  `nothing` et `limp`, `all-in` pour `shove`. Préflop, la bande en % du pot est bruyante (un min-raise du bouton = 133 %
  du pot de 1,5 BB) mais c'est la définition de la clé de nœud ; `features["facing_size_bb"]` donne la taille en BB.

## `villain`

- Le dernier agresseur adverse de la rue ; face à un `limp`, le **premier** limpeur (celui qui ouvre le pot) ; sinon
  l'adversaire encore en jeu le plus proche à gauche (le prochain à parler). `features["villains_live"]` liste tous les
  adversaires encore en jeu. `villain_shown` = cartes de cet adversaire montrées à l'abattage ou dans le résumé.
- `villain_stack_bb` = `stack_start / bb` ; `villain_deep` = `≥ 15 BB` ; `villain_type` toujours `None` ici.

## Pot, cotes, SPR

- `pot_bb` = `pot_before / bb` ; `to_call_bb` ; `pot_odds = to_call / (pot + to_call)` (`None` si rien à payer).
- `spr` (postflop) = **SPR de début de rue** : `min(tapis du héros, tapis de l'adversaire affronté) au début de la rue ÷
  pot au début de la rue`. C'est la définition de la table 3.4 (`(S − 2)/4` après min-raise payé HU) et elle ne dégénère
  pas quand l'adversaire vient de se mettre à tapis. `features["spr_at_decision"]` donne la variante « au moment de la
  décision » (tapis restants ÷ `pot_before`).

## Main du héros et texture

- Préflop : classe 169 (`hand_class`) et `rank169` (1 = AA … 169 = 32o), rang par **équité contre une main aléatoire**
  (tête-à-tête), Monte Carlo eval7 déterministe (graine sha1 par classe, 200 000 tirages, un combo représentatif par
  classe — toutes les combos d'une classe sont symétriques face à une main aléatoire). Cache
  `knowledge/preflop_rank_169.json` (`label: [CALCUL]`, `version`, `date`), régénéré s'il manque.
- Postflop : classification **relative au héros** (`classify_hand`) :
  - une paire, deux paires ou un brelan **uniquement sur le tableau** ne comptent pas (A4 sur J-J-2 → `nothing`) ;
  - `top_pair` = carte du héros appariée à la carte la plus haute ; `mid_pair` = à la 2e carte (doublons comptés :
    sur K-K-7, le 7 est `weak_pair`) ; `weak_pair` = en dessous ; paire de poche : `overpair` si > toutes les cartes,
    `mid_pair` si entre la 1re et la 2e, `weak_pair` sinon (99 sur K-K-4 → `weak_pair`, pas « deux paires ») ;
  - `two_pair` seulement quand les deux cartes du héros touchent le tableau ; `set_plus` = brelan avec une carte du
    héros ; `straight_plus` = quinte et au-dessus (full et carré compris : « la meilleure catégorie ») ; sur la river,
    une quinte/couleur entièrement sur le tableau = `nothing` ;
  - tirages (flop/turn seulement, jamais sur une quinte+) : `flush_draw` = 4 cartes d'une couleur dont ≥ 1 du héros ;
    `oesd` = 2 rangs (ou plus) complètent une quinte passant par une carte du héros (les doubles ventraux comptent) ;
    `gutshot` = 1 rang ; `combo` = couleur + quinte. `outs` : 9 / 8 / 4 / 9 + 3 × rangs. Un gutshot seul donne
    `cls = draw` (avec `outs = 4`, c'est au moteur EV de le traiter comme marginal) ;
  - `redraw` = paire (ou mieux, hors quinte+) **plus** tirage couleur / quinte ouverte / combo (pas un gutshot) ;
  - `kicker_rank` = carte du héros hors paire ; pour `nothing` / `draw`, la plus haute carte du héros ;
    `is_top_pair_good_kicker` = top paire avec kicker ≥ T. `handtype` (catégorie eval7) est ajouté à titre d'information.
- `board_texture` : `suits` sur le flop (3 premières cartes), `flush_possible` sur tout le tableau ; `height` par la
  carte la plus haute (≥ Q `high_card`, 9–J `mid`, ≤ 8 `low` : K-8-7 est `high_card`) ; `connected` = deux rangs
  adjacents (A-2 compris) ou trois rangs dans une fenêtre de cinq (9-7-3 et Q-T-2 ne le sont pas, T-8-6 l'est) ;
  `straight_four` = quatre rangs du tableau dans une fenêtre de cinq ; `villain_capped` = flop As-x **toujours**, flop
  Roi-x si `eff_stack_bb < 10` (lecture de la section 3.4 : « flop As-x, flop Roi-x sous 10 BB »).

## `action_taken`

- `limp` = call préflop sans relance devant pour le bouton et pour la SB en tête-à-tête ; `complete` = SB à 3 joueurs
  qui paie sans relance devant (après un limp du bouton ou non) ; `iso` = relance d'un limp adverse (quelle que soit la
  taille, sauf à tapis) ; `minraise` = première relance à exactement 2 BB ; `raise` sinon ; `3bet` = toute re-relance ;
  `shove` = mise/relance `all-in` du héros (un call à tapis reste `call`, avec `features["is_allin_decision"]`).
- Postflop : `checkraise` si le héros avait checké sur la rue ; `donk` symétrique du `facing` ; `size_taken_pct_pot` =
  jetons ajoutés ÷ pot avant (bets, raises, shoves). Préflop, `features["size_bb"] = to_amount / bb` (taille « à » en
  BB, blinde postée comprise) pour les calls et relances.
- `features["is_allin_decision"]` : l'action du héros est à tapis **ou** payer l'aurait mis à tapis (vrai aussi pour un
  fold face à un tapis qui le couvre).

## Contexte de séance

- `tables_open`, `session_minute`, `post_loss_window`, `after_midnight` : repris du `context` s'ils y sont. À défaut,
  `after_midnight` = heure de Paris (`zoneinfo`) entre 0 h et 6 h ; les trois autres restent `None`.

## Chiffres observés (`data/raw`, tournois non ignorés)

- Facing : nothing 14 274, limp 3 144, shove 2 102, bet 1 879, minraise 978, raise 720, donk 276, raise_postflop 206,
  3bet 181, checkraise 74.
- Bandes : 18–25 8 667, 8–12 6 333, 13–17 4 877, ≤7 3 957.
- Actions : fold 6 610, check 5 315, bet 3 077, shove 2 931, call 2 173, minraise 2 138, complete 611, iso 432, donk 234,
  limp 173, raise 115, 3bet 17, checkraise 8.
