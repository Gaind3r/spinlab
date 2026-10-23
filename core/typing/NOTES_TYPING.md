# NOTES — classifieur d'adversaire (`core/typing/`, section 6.9, test V13)

Décisions non couvertes par le cahier des charges, prises « au plus raisonnable ». Les poids et seuils sont dans
`knowledge/markers.yaml` (version 2) ; le code ne contient que des conventions structurelles.

## Architecture
- `events.py` : observables bruts par adversaire et par main (jamais le héros), reconstitués en rejouant
  `hand.actions`. Un événement = `VillainEvent(tournament_id, player, event, street, hand_id, weight, detail)`.
  Préflop : `preflop_entry` (une ligne par joueur et par main : position, tête-à-tête, `eff_bb`, bande, VPIP, ce qu'il
  affronte), `btn_open_limp`, `sb_limp`, `open_raise`, `open_shove`, `three_bet`, `call_raise`, `call_shove`,
  `preflop_fold`. Postflop : `cbet`, `donk`, `bet`, `check_raise`, `river_raise`. Abattage : `call_down_showdown`,
  `river_check_showdown`, `three_checks_showdown` (avec la classe de main et l'ordre de la paire).
- `classifier.py` : un évaluateur par identifiant de marqueur (`EVALUATORS`), piloté par le YAML ; `Label` ;
  `classify_player_events` (pure), `classify_tournament`, `explain_label_fr`.
- `memory.py` (`villain_memory`, seuil `memory_min_hands`), `store.py` (`villain_events`, `villain_labels`),
  `__init__.type_tournaments` (charger → classer → stocker → mémoire → compteurs).

## Conventions
- **Tapis effectif d'une décision** = plus petit du tapis du joueur et du plus gros tapis adverse encore en jeu
  (avant de poster). C'est contre ce tapis que la décision engage des jetons. Bandes de `core.population.depth_band`.
- **Un marqueur compte une fois** par adversaire et par partie (poids additionnés par catégorie) ; toutes ses
  occurrences restent dans `evidence` et nourrissent la confiance.
- **Confiance** = `raw / (raw + seuil)` × `(0,5 + 0,5 × min(1, mains / 20))`, où `raw` = Σ poids × occurrences de la
  catégorie retenue. Un marqueur fort vu une fois sur une main donne ≈ 0,4 ; inconnu → 0.
- **`effective_label`** : l'étiquette elle-même, sinon (unknown) la mémoire du pseudo si elle est nette
  (`memory_majority` ≥ 0,6 des parties passées), sinon rec sous `unknown_is_rec_below_stake` €.
- `btn_open_limp_deep` ne vise que le **bouton à 3 joueurs** : en tête-à-tête, la SB (= bouton) limpe à 20–25 BB dans
  les stratégies d'équilibre, ce n'est pas une erreur en soi (GTO Wizard). La bande 18–25 étant ouverte vers le haut
  (convention `depth_band`), une borne haute de 25 BB se lit « 25 et plus ».
- **Marqueur ajouté `sb_limp_only`** (rec, limpeur, +2) : la partie de référence V13 (joueur à 47 BB, 4 limps SB sur 4,
  aucune ouverture par relance) ne déclenchait aucun marqueur existant : ses limps sont à 24 / 28 / 11,7 / 12,7 BB,
  donc une seule occasion ≤ 12 BB pour `sb_limp_short_often` (≥ 3 requises) et le bouton à 3 n'est pas concerné.
  Critère : ≥ 3 limps SB, ≥ 75 % de limps parmi ses entrées volontaires (limp + ouverture par relance), jamais
  d'ouverture par relance. Source : cahier des charges V13, SmartSpin, GTO Wizard « Isolating Limpers ».
- **Marqueur ajouté `bb_overfolder`** (étiquette d'exploitation de 3.8 absente de `markers.yaml`) : BB qui couche
  ≥ 2 fois face à une relance (hors tapis) dans les 6 premières mains (« premier tour » = deux orbites à 3 : une seule
  orbite ne donne qu'une BB par joueur). `label: neutral`, poids 0 : il pose la sous-étiquette sans peser rec ni reg et
  sans bloquer un profil reg (coucher deux poubelles de BB peut être correct).
- **Champs numériques ajoutés aux marqueurs existants** (`depth_bb`, `depth_bb_max`, `cbet_max_pct_pot`,
  `pair_order_min`, `streets_called_min`, `strong_classes`, `streak`, `shove_deep_bb`, `limp_fold_min`, critères du
  `reg_profile`) : ils reprennent le texte de `trigger` sous forme lisible par le code, pour qu'aucune valeur de
  stratégie ne vive dans Python. Le code garde des valeurs de repli identiques au texte si un champ manque.
- `big_open_or_big_cbet` : ouverture (BTN à 3 ou SB en tête-à-tête, hors iso-relance et hors tapis) strictement
  au-dessus de `neutral_up_to_bb` (2,5 BB) ; c-bet (hors tapis) strictement au-dessus de ½ pot. Les ouvertures de SB à
  3 joueurs sont enregistrées mais non comptées (le cahier des charges dit « BTN / SB HU »). `sizing_tell` remplace
  `big_baller` quand deux observations de taille consécutives (ouvertures et c-bets dans l'ordre chronologique) sont
  grosses.
- `station_call_down` : ≥ 2 rues postflop payées puis abattage avec « 4e paire ou pire » = ordre de la paire ≥ 4
  (1 = top paire / overpair, 2 = 2e paire…, une paire servie comptée par rapport aux cartes du tableau qui la
  dominent) ou aucune paire. La classe vient de `core.parser.handclass.classify_hand` (secours local sinon).
- `non_value_bettor` : river passée check-check avec deux paires ou mieux (une paire du joueur + paire du tableau
  n'est pas « deux paires »). `under_bluffer` : flop, turn et river checkés sans jamais miser **ni payer** (la ligne
  check-call est la station) et abattage sans paire.
- `maniac` : taux de tapis sur les décisions sans relance devant (≥ 5), ou 3 tapis préflop agressifs sur 3 mains
  consécutives du joueur (les mains où il a été distribué, pas seulement celles où il a agi), ou tapis (ouverture ou
  sur-relance) à ≥ 20 BB effectifs. Une sur-relance à tapis **face à un tapis** est un call déguisé : exclue.
- `nit` : taux de tapis < 20 % sur ≥ 5 décisions premier-entrant à 8–10 BB, ou ≥ 2 limp/fold SB en tête-à-tête.
  « Paie les tapis trop serré » n'est pas observable dans un historique (les folds ne montrent pas de cartes) : ignoré.
- `hu_vpip_low` : occasions = décisions de SB tête-à-tête (premier à parler) sous 15 BB.
- `reg_profile` : cinq critères (zéro limp sur ≥ 3 occasions premier-entrant, ouvertures toutes dans [2 ; 2,5] BB,
  open-shoves tous ≤ 15 BB effectifs, c-bets hors tapis tous dans [30 ; 55] % du pot, push/call HU ≤ 10 BB avec une
  fréquence Nash ≥ 0,2). Il tire si aucun critère n'est violé et ≥ 3 sont positivement observés, sur ≥ 10 mains, sans
  marqueur rec. **Nash** : `from core.nash import hu_push_freq` fonctionne (le paquet l'exporte désormais) ; sinon
  repli sur `core.nash.hu_pushfold`, et si les deux manquent le critère est « non observé ». Seul le tête-à-tête
  (SB pousse / BB paie une ouverture à tapis) est comparé ; les nœuds à 3 (`core.nash.btn3`, `calls3`) ne le sont pas
  encore.
- Mémoire : `update_memory` compte les mains cumulées dans `hand_players` (héros exclu) ; l'entrée d'un tournoi
  déjà présent est remplacée (re-typage idempotent). `recall` rend l'historique et l'étiquette majoritaire.

## Résultats (23/10/2026, base importée : 868 parties, 14 315 mains, 1 736 adversaires typés)
- Brut : rec 74,7 %, reg 2,2 %, unknown 23,1 % ; appliqué (tout est sous 10 €) : rec 97,8 %, reg 2,2 %.
- Par cave : 0,25 € rec 76,5 % / reg 1,5 % ; 0,50 € rec 76,8 % / reg 0 ; 1 € rec 75,9 % / reg 2,0 % ; 2 € rec 72,6 % / reg 2,9 %.
- Sous-étiquettes : limpeur 831, sous-bluffeur 308, maniac 264, big baller 249, joueur rapide 142, station 110, nit 99,
  sizing tell 92, passif 57, non-value-bettor 51, BB qui couche trop 50.
- V13 (a) : `venal_194885` → rec, sous-étiquettes limpeur (4 limps SB sur 4), joueur rapide (donk à tapis), maniac
  (3-bet à tapis K9o à 25 BB), nit (limp/fold HU ×2), BB qui couche trop ; confiance 0,73 sur 14 mains.
- Temps : ≈ 2 s pour typer les 868 parties depuis la base.

## Reste / à régler sur la base (6.10)
- Poids initiaux à calibrer (notamment `under_bluffer` et `maniac` qui tirent souvent) ; comparaison Nash à 3 joueurs ;
  fréquences de c-bet HU SB IP (exploit « reg ») non encore calculées ici.
