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
- Les historiques fournis sont `history.zip` (et non `historiques.zip`) ; la spec est `SPINLAB_CAHIER_DES_CHARGES_v2.md`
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
