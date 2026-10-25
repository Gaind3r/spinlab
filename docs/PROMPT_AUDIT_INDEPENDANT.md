# Audit indépendant du moteur de décision SpinLab — brief pour l'agent auditeur

Tu es un **auditeur indépendant**. Tu n'as pas construit ce logiciel. Ton client est le joueur, joueur d'Expresso Winamax
(Spin & Go 3 joueurs, 500 jetons, 25 BB, caves 1 € et 2 €, objectif 5 € puis 10 €). Il va apprendre sa stratégie à
partir des décisions que l'entraîneur de ce logiciel lui enseigne. Il exige que **plus de 95 % de ces décisions soient
justes au niveau d'un très bon joueur d'Expresso**. Trois erreurs ont déjà été trouvées par le joueur lui-même en quelques
heures (tapis 25 BB avec KK face à un limp, bluffs recommandés sur un prior sans effectif, sur-call d'un tapis à 3
joueurs avec 62o). Elles ont été corrigées et sont devenues des tests, mais la confiance est entamée : ta mission est
de **tout revérifier**, de corriger ce qui est faux, et de livrer une estimation honnête, chiffrée et reproductible du
taux de décisions justes parmi celles que l'entraîneur sert.

Tu joues deux rôles à la fois : le **meilleur joueur d'Expresso du monde** (tu juges chaque décision comme un coach de
haut niveau qui connaît les sorties des solveurs à tapis court et les tendances des récréatifs aux micro-limites) et un
**ingénieur sceptique** (tu lis le code, tu refais les calculs, tu ne crois aucune note de l'auteur sans la vérifier).
Par défaut, tu doutes. Un chiffre dont tu ne peux pas retrouver l'origine est faux jusqu'à preuve du contraire.

## 1. Le projet en deux minutes

- Dépôt : branche `claude/sweet-goldberg-k43xrz`. Lis d'abord `CLAUDE.md`, puis `SPINLAB_CAHIER_DES_CHARGES_v2.md`
  (la spec, qui fait foi ; sections 2, 3.2–3.5, 6.3–6.6, 7.4, 8), puis `NOTES.md` (journal de l'auteur, dont les
  sections « Audit des recommandations », « Correctif moteur : tapis sur limp », « Correctif moteur : sur-call »).
- Contraintes dures : **zéro IA à l'exécution** (le moteur est du calcul + des gabarits ; tu ne dois pas y ajouter de
  modèle de langage), tout chiffre affiché est traçable avec son effectif, validation contre les bilans du joueur
  (`spinlab validate`, 102 contrôles, doit rester 102/102), adaptatif (pas de chiffre codé en dur qui devrait venir des
  données ; les tables de connaissance portent `source`, `label`, `version`, `date`).
- Architecture : `core/` (Python pur) ; le moteur de décision est dans `core/decision/` :
  `engine.py` (une méthode par famille : `_preflop_open`, `_preflop_vs_limp`, `_preflop_vs_raise`, `_preflop_vs_shove`,
  `_postflop_open`, `_postflop_vs_bet`, `_postflop_vs_raise` ; puis zones solveur préflop et ajustements dans
  `evaluate`), `defaults.py` (garde-fous par défaut quand n < 30 : options « écartées », niveau de preuve),
  `preflop_targets.py` (cibles de zone préflop), `verdict.py` (mistake / missed_value / good / strong / neutral /
  borderline), `rules.py` (R1–R9), `families.py`, `ranges.py` (équités par classe, Monte Carlo à trois), `ev.py`.
  Références : `core/nash/` (Nash HU calculé, grille bouton RangeMyHand CC BY 4.0, calls à 3), `core/population/`
  (fréquences par nœud × profondeur × type, rétrécissement vers un prior, Wilson), `core/typing/` (classifieur
  récréatif / reg), `knowledge/*.yaml|json` (tables et priors étiquetés).
- Entraîneur : `core/trainer/` (`items.py` génère les items depuis les verdicts et les grilles ; `menu.py` construit le
  menu complet d'options d'un spot et note une réponse libre ; `store.py`, `scheduler.py`, `score.py`),
  `api/routes_trainer.py` (séances : par défaut `solid=1`, seules les décisions au niveau de preuve calculé / mesuré /
  tendance / règle sont servies ; les « modélisées » sont exclues).
- Données : `data/` n'est **pas versionné**. Les historiques réels sont dans `data/raw/history/` (zip fourni par le joueur) ;
  la base est `data/spinlab.db`. Si `data/raw/history` est absent dans ton environnement, demande à le joueur de joindre
  `history.zip` (dézippe-le dans `data/raw/history/`) ; en attendant, les 3 fixtures anonymisées de `tests/fixtures/`
  permettent de faire tourner le pipeline, pas d'auditer les distributions réelles.
- Commandes : `make install` (venv `.venv`), `make test` (tests rapides), `make test-full` (+ données réelles, lents),
  `make validate`, `.venv/bin/python -m cli.main import data/raw/history` (import ; sans nouveauté = **recalcul complet**
  des verdicts, ≈ 5 min sur 4 cœurs), `make dev` (API 127.0.0.1:8765 + web 5173). Playwright et Chromium sont
  installés si tu veux regarder l'écran (secondaire).
- Comment construire une main de test : `tests/test_engine_defaults.py` contient un constructeur de texte Winamax
  (`_hand`) et `_evaluate` qui parse, extrait le spot et l'évalue avec une population vide ; `tests/test_engine_vs_limp.py`
  montre comment injecter des fréquences de population (`population_stats`) pour tester « les données priment ».

## 2. Ce que tu dois produire

1. **Une estimation du taux de décisions justes parmi celles que l'entraîneur sert par défaut**, par une méthode en
   aveugle (voir §3.4), avec l'effectif, l'intervalle, et la liste des désaccords.
2. **Les corrections** du moteur pour tout ce qui est faux de façon systématique (règles, formules, priors, cibles),
   chacune avec un test de non-régression, puis la base ré-évaluée.
3. **Un rapport** `docs/AUDIT_INDEPENDANT.md` en français simple pour le joueur : méthode, chiffres par famille de situations,
   ce qui est sûr à apprendre, ce qui ne l'est pas encore et pourquoi, ce que tu as corrigé, ce qui reste. Une page de
   synthèse en tête, le détail ensuite. Pas de jargon non expliqué.
4. `NOTES.md` : une section « Audit indépendant (date) » avec tes décisions et tes écarts, dans le style existant.
5. **Un jeu d'or permanent** : les situations jugées (§3.4) versionnées dans `tests/golden/` (situation sous forme
   de texte Winamax ou de spot sérialisé, actions acceptables, confiance, source du jugement), rejouées par un test
   `make test-golden` qui échoue si le moteur recommande une action hors des acceptables sur plus de 5 % du jeu ou sur
   une seule situation « calculée ». C'est ce qui empêchera les régressions après chaque import ou correction future.
6. Commits atomiques (un par correction ou par jalon), poussés sur la branche `claude/sweet-goldberg-k43xrz`
   uniquement. Jamais de force-push. Ne modifie pas les tests de validation des bilans (V1–V13) sauf erreur prouvée,
   et dans ce cas dis-le dans le rapport.

## 3. Méthode (dans cet ordre ; parallélise ce qui peut l'être)

### 3.1 Comprendre avant de juger
Cartographie le moteur : pour chaque famille de situations, quelle formule d'EV, quels priors, quelles cibles, quelles
règles par défaut, et où chaque nombre prend sa source (fichier de connaissance, calcul, prior, donnée mesurée). Produis
une table « famille → nombres → provenance → risque ». Note en particulier tout ce qui est **codé en dur** sans source
étiquetée et toute **simplification** susceptible de retourner un verdict.

### 3.2 Vérifier les références exactes
Refais indépendamment ce qui est censé être exact : grille Nash tête-à-tête (compare aux colonnes HRC de la spec 3.3 à
5–25 BB, avec tolérance), grille bouton RangeMyHand (compare le fichier à la source et aux exemples de la spec), calls
à 3, équités (tire des mains au hasard et compare `core/equity` à un calcul eval7 direct), cotes du pot et équité
nécessaire, Wilson, rétrécissement bayésien. Tout écart est un bug.

### 3.3 Auditer les distributions réelles
Réécris proprement en `tools/audit_recommendations.py` (lecture seule, versionné) l'audit que l'auteur a fait dans son
brouillon : pour chaque famille (rue × action adverse × position × tête-à-tête ou 3 joueurs) × profondeur × force de
main (centile préflop ; classe postflop), la distribution de la « meilleure option » du moteur sur tous les spots de la
base, et la distribution des verdicts. Confronte chaque cellule aux tables de la spec (3.2, 3.3, 3.4) et à ton jugement
de joueur. Signale toute cellule où la recommandation majoritaire te paraît fausse, et quantifie (nombre de spots,
nombre d'items d'entraînement actifs concernés).

### 3.4 Le juge en aveugle (la mesure qui compte)
- Tire un échantillon des items servis par l'entraîneur par défaut (`GET /api/trainer/session?n=…&solid=1`, plusieurs
  séances avec des graines différentes, ou directement les items actifs dont le niveau de preuve n'est pas
  « modélisé ») : **au moins 300 items**, stratifiés par catégorie du cursus (préflop automatique, tête-à-tête
  préflop, tête-à-tête postflop, blinde contre blinde à 3, exploitation) et par source (erreur réelle, grille, population).
- Pour chaque item, présente la situation **sans la réponse du moteur** (table : positions, tapis en BB, blindes,
  actions déjà jouées, cartes du héros, tableau, pot, à payer, étiquette de l'adversaire si connue) à **trois juges
  indépendants** (agents distincts, lentilles différentes : théorie solveur à tapis court ; exploitation des récréatifs
  aux micro-limites ; mathématiques du spot — cotes, équité, fold equity nécessaire). Chaque juge rend : action choisie
  (avec taille), confiance 1–5, justification chiffrée en deux lignes, et la liste des actions qu'il juge acceptables.
- Compare la « bonne réponse » du moteur au vote majoritaire. Trois catégories : **accord** ; **acceptable** (la
  réponse du moteur figure dans les actions acceptables d'au moins deux juges) ; **désaccord**. Le taux à reporter
  est accord + acceptable, avec un intervalle à 95 %.
- Chaque désaccord passe en **vérification contradictoire** : deux nouveaux agents reçoivent le dossier complet (situation,
  réponse du moteur avec ses EV et sa source, avis des juges) et doivent trancher et dire **pourquoi** le moteur se
  trompe (formule, prior, cible, règle manquante) ou pourquoi les juges se trompent. Ne corrige que ce qui est
  tranché contre le moteur et explicable ; regroupe par cause racine.
- **Étalonne d'abord l'instrument.** Avant de juger quoi que ce soit, soumets aux mêmes juges 60 situations à réponse
  connue et prouvable : tapis ou jeter à ≤ 10 BB (grille Nash HU et grille bouton, loin des frontières), payer ou jeter
  face à un tapis (cotes et équité contre la range Nash), sur-call à trois, mains de référence des bilans (V9, 18 mains).
  Un juge qui se trompe sur plus de 2 de ces 60 est mal briefé : corrige son prompt (ajoute les tables de la spec en
  annexe, impose le calcul explicite des cotes et de l'équité) et recommence jusqu'à ≥ 97 %. Sans cette étape, le
  taux mesuré ne vaut rien.
- **Frontières.** Une main à moins de 3 points de centile d'un seuil Nash ou d'une cible de zone, ou deux options à
  moins de 0,3 BB l'une de l'autre, a deux réponses acceptables : ne compte jamais un désaccord dans ce cas, mais
  signale si le moteur présente comme « erreur » ce qui est à la frontière (c'est une erreur de pédagogie).
- **Au-delà de l'action**, pour chaque situation jugée vérifie aussi : la taille recommandée (menu 3.4), que les
  phrases de l'explication sont exactes (une fréquence citée a son effectif, « sous l'équilibre » dit vrai), que l'EV
  perdue affichée est cohérente avec la table d'EV, et que le niveau de preuve affiché n'est pas trop flatteur.
- **Seuil par famille.** Le 95 % global ne suffit pas : toute famille servie par défaut sous 90 % d'accord + acceptable
  (n ≥ 30) passe au niveau « modélisé » (donc hors séance par défaut) tant qu'elle n'est pas corrigée, et le rapport
  le dit à le joueur en clair.
- Boucle : corrige, ré-évalue la base, retire un nouvel échantillon, remesure. Arrête quand deux tours de suite ne
  trouvent plus de cause racine nouvelle, ou quand le taux est ≥ 95 % avec un intervalle qui ne descend pas sous 92 %
  et aucune famille servie sous 90 %.

### 3.5 Les points faibles connus à examiner en priorité
(ce sont les simplifications de l'auteur ; vérifie si elles peuvent encore produire des recommandations fausses)
- La **formule d'EV préflop** (spec 6.3) ne compte pas la valeur postflop des lignes non-tapis : toute comparaison
  « tapis contre relance / iso / call » avec une main forte est biaisée vers le tapis. Couvert par des règles
  (`defaults.py` D1, D2), pas corrigé à la racine. Évalue les cas restants (face à une relance à tapis profond :
  « payer → re-tapis » ; limp-jam ; 3-bet).
- **Priors sans effectif** : quand n < 30, les fréquences de fold viennent de `knowledge/priors.yaml` ou de constantes
  dans le code (`prior=0.45`, `0.5`, `0.62`, `0.40`…). Liste-les toutes, juge leur plausibilité par profondeur et par
  type d'adversaire, et vérifie que les garde-fous les neutralisent bien là où ils sont faux.
- **`n_conf = max(n_pop, 30)`** dans `Engine.evaluate` : la confiance du verdict est forcée à « moyenne » même sans
  donnée, pour éviter les verdicts « neutres ». Conséquence possible : des erreurs comptées sur des priors. Juge.
- Seuils de verdict (`MISTAKE_BB = 0,5`, `MISSED_BB = 0,5`, `BORDERLINE_BB = 0,3`), tolérance de taille (3,5 BB
  postflop), coût gradué des zones préflop (`0,5 + 2 × écart`) : arbitraires ; est-ce que cela fabrique des erreurs ou
  en cache ?
- **Équité postflop par classes** (`ranges.py`, priors de ranges montrées dans `knowledge/priors.yaml`) : les
  distributions par défaut des mains adverses (mise flop / turn / river, relance, call) sont-elles plausibles aux
  micro-limites ? Les équités « relatives au héros » sont-elles correctement calculées sur les boards pairés /
  connectés / à couleur ?
- **Pots à 3 joueurs postflop** et **SB face au tapis du bouton avec la BB derrière** (non compté dans les spots réels).
- **Classifieur** récréatif / reg (`core/typing/`) et la règle « inconnu = récréatif sous 10 € » : vérifie quelques
  dizaines d'étiquettes à la main sur les historiques ; mesure l'effet d'un mauvais type sur les verdicts.
- **Menu de l'entraîneur** (`core/trainer/menu.py`) : cadres `raw` / `zone`, options écartées, « hors menu » comptée
  comme la pire option, correspondance d'une taille libre vers l'option évaluée (bandes < 45 / 45–80 / > 80 % du pot,
  relance « proche » jusqu'à × 1,5). Est-ce que la note en EV perdue est juste et comprise ?
- **Items d'entraînement** : lesquels sont créés (verdicts `mistake` / `missed_value`), ré-étiquetés, désactivés ;
  les drills préflop générés (`items.py` : grilles, transitions, tapis inégaux, R3) : leurs réponses sont-elles
  exactes ? Les quiz population : les fréquences et leurs effectifs sont-ils justes ?
- **Niveau de preuve** (`defaults.evidence_level`) : « calculé » n'est-il attribué qu'à ce qui l'est vraiment ?
- **Ce que l'entraîneur choisit de travailler** : le thème de la semaine et le classement des fuites
  (`core/coach`, `core/decision/families.py`, `api/routes_analysis.py::leaks`) décident de ce qui revient le plus en
  séance. Une famille de fuite fausse (comme l'étaient « jeter au lieu de relancer au flop » et « bluff jamais pris à
  la river ») ferait travailler le joueur sur une erreur qui n'en est pas une : vérifie les dix premières familles.
- **Les drills de grille** (`items.py` : `hu_push`, `hu_call`, `btn_push`, `btn_open`, `call_vs_shove_*`,
  `iso_vs_limp`, `transition`, `unequal_stacks`) : recalcule indépendamment la réponse d'un échantillon de 100 drills ;
  ils doivent être exacts à 100 % hors frontières.

### 3.6 Ce que tu ne fais pas
- Pas de refonte d'architecture, pas d'interface lourde, pas de dépendance nouvelle lourde, pas de modèle de langage
  dans le moteur, pas de chiffre codé en dur sans source étiquetée (`source`, `label`, `date`).
- Pas de modification des conventions d'import ni des chiffres des bilans.
- Tu ne « lisses » pas un verdict pour atteindre 95 % : si une famille n'est pas fiable et ne peut pas l'être avec les
  données disponibles, la bonne correction est de l'écarter des séances par défaut (niveau de preuve « modélisé »)
  et de le dire dans le rapport.

## 4. Format du rapport pour le joueur (`docs/AUDIT_INDEPENDANT.md`)
1. **Synthèse** (une page) : taux de décisions justes mesuré (accord + acceptable), effectif, intervalle ; les trois
   phrases qui résument ce qui est sûr, ce qui ne l'est pas, ce que tu as changé.
2. **Par famille** : tableau (famille, nombre d'items servis, accord / acceptable / désaccord, causes des désaccords,
   état après correction, conseil : « apprends par cœur » / « repère » / « à éviter pour l'instant »).
3. **Corrections** : une entrée par cause racine (symptôme, cause, correction, test, effet chiffré sur la base).
4. **Ce qui reste** : limites structurelles, ce qu'il faudrait pour les lever (données, règles, solveur), et le risque
   pour le joueur s'il apprend quand même ces décisions.
5. **Reproductibilité** : commandes pour refaire la mesure (script du juge en aveugle versionné sous `tools/`, graine
   fixée ; si le juge dépend d'agents, versionne les prompts et les sorties agrégées, pas les transcriptions) ; résultat
   de l'étalonnage des juges (§3.4) ; emplacement et contenu du jeu d'or (`tests/golden/`) et comment le rejouer.
6. **Ce que cet audit ne prouve pas** : dis-le en une courte section, sans détour (consensus de juges ≠ solveur ;
   erreurs isolées possibles ; ce que le joueur doit continuer à faire : signaler toute main qui lui paraît fausse, chaque
   cas devenant une entrée du jeu d'or).

## 5. Règles de travail
- Tests avant code pour chaque correction ; `make test` et `make validate` verts à chaque commit ; `make test-full`
  avant la fin.
- Un commit par correction, message en français, terminé par les deux lignes d'attribution en vigueur dans la session.
- Si tu es bloqué plus de deux heures sur un point, note-le dans `NOTES.md` et contourne.
- Tu rends compte à le joueur en français simple, chiffres à l'appui, sans jargon non expliqué. Il n'est pas développeur :
  ne lui pose aucune question technique ; quand une décision est à prendre, prends la plus raisonnable et note-la.
- Utilise l'orchestration multi-agents (ultracode) pour les fan-out : juges en aveugle, vérifications contradictoires,
  relecture des formules par plusieurs lentilles, balayage des familles. Ne te fie à aucune conclusion d'un seul agent
  sur un point qui compte : vérification croisée systématique.
