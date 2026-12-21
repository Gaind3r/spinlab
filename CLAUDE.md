# SpinLab — guide pour l'agent (résumé de `docs/CAHIER_DES_CHARGES.md`, qui fait foi)

## Ce que c'est
Plateforme personnelle, **hors ligne**, d'analyse et d'entraînement pour l'Expresso Winamax (Spin & Go 3 joueurs, 500 jetons,
25 BB) du joueur (pseudo anonymisé, caves 1 € et 2 €, objectif 5 € fin janvier 2027 puis 10 €). Elle fait ce qu'un stable fait :
montrer chiffres à l'appui ce qui fait perdre/gagner des jetons, entraîner dessus, décider quand monter, et **réapprendre à
chaque import**.

## Les cinq contraintes dures
1. **Zéro IA à l'exécution** : explications = gabarits Jinja2 remplis de chiffres calculés. Tout tourne hors ligne sur Mac.
2. **Jamais pendant le jeu** : rien ne lit l'écran ni les fichiers en séance (RTA = fermeture du compte). `watch` refuse de
   tourner si une main de moins de 10 min est détectée.
3. **Tout chiffre est calculé, traçable, avec son effectif** : source, EV de chaque option, hypothèse d'adversaire, `n`,
   intervalle de Wilson. Jamais `fold 61 %` sans `(n = 18)`.
4. **Validé contre les bilans** (section 8, tests V1–V13) : `spinlab validate` échoue hors tolérance.
5. **Adaptatif par construction** : stats, priors, seuils recalculés à chaque import par limite × bande de tapis × type
   d'adversaire. Rien de codé en dur qui devrait venir des données ; tables et seuils dans `knowledge/` et `config/` avec
   `source`, `label`, `version`, `date`.

## Principes de jeu à encoder (section 2–3)
- Population avant théorie aux petites limites ; `exploit_weight` par limite (1 € 0,9 … 50 € 0,25) ; contre un **reg**, la
  couche équilibre domine. Sous 10 €, **inconnu = récréatif**.
- Tout par **bande de tapis effectif** : ≤ 7 / 8–12 / 13–17 / 18–25 BB. Tapis effectif = plus petit tapis avant de poster.
- Mesurer les gains autant que les pertes ; chance retirée, toujours ; une stat se juge sur ses occasions (Wilson).
- Règles R1–R9 (3.5) = évaluation EV situationnelle + garde-fou par défaut quand `n < 30` ou adversaire inconnu.
- Bouton à 3 : 2 BB toujours, zéro limp, grille de tapis RangeMyHand (CC BY 4.0, attribution obligatoire) ; 0,57 × HU en secours.

## Architecture (section 4)
```
core/      package Python pur (parser, equity, nash, luck, population, typing, decision, explain, trainer, coach, ladder, adapt)
knowledge/ YAML/CSV étiquetés et datés (stakes, preflop_3max, preflop_hu, nash_btn_rangemyhand, postflop_rules, exploits, markers, priors)
db/        SQLite (schema.sql) ; api/ FastAPI ; web/ React + Vite + TS ; cli/ spinlab import|watch|bilan|validate|weekly
config/    rules.yaml, ladder.yaml, session.yaml, exclusions.yaml ; tests/ fixtures anonymisées + chiffres des bilans
```
**`core/` ne sait pas que le web existe.** Stack : Python 3.12 (venv `.venv`), eval7 0.1.11, FastAPI, SQLite, React 18 + Vite.

## Conventions de données (vérifiées sur les fichiers réels)
- Horodatages en **UTC** dans les fichiers ; les bilans et l'interface parlent en heure de Paris (`Europe/Paris`).
  Ex. « 21/10 18h29 » = 16:29 UTC.
- Pas de ligne « Uncalled bet » : `Total pot` inclut la mise non payée, rendue via `collected`. `raises N to M` : M = total
  engagé sur la rue. Résultat d'un joueur = ramassé − engagé.
- Multiplicateur = prizepool ÷ cave (x2 = 4 € à 2 €).
- Conventions d'import (`config/exclusions.yaml`) : freeroll / non-Expresso ignorés ; fichier **sans résumé et héros éliminé**
  → défaite comptée (20/10 18h23, 26/09 00h59) ; fichier **coupé** (héros encore en jeu) → hors totaux, mains analysées
  (26/09 01h56, 06/10, 13/10) ; doublons par HandId ignorés.
- CEV : `allin_luck_street` = `last_action` (bilans 3–15) ou `hero_called` (bilan 15b, défaut) ; la méthode est toujours
  affichée. Fourchettes toujours à **95 %**.

## Commandes
```
./lancer.command       # Mac : installe (Python/Node si besoin), construit l'interface, importe, lance sur 127.0.0.1:8765
make install          # venv + dépendances Python
make install-web      # npm install
make dev              # API (127.0.0.1:8765) + web (127.0.0.1:5173)
make test             # tests rapides (fixtures)
make test-full        # + tests sur data/raw (historiques complets) et tests lents
make validate         # spinlab validate : V1–V11 en base (--groups V1,V9…) ; V12/V13 dans les tests
.venv/bin/python -m cli.main import <zip|dossier>   # import incrémental + pipeline d'adaptation
.venv/bin/python -m cli.main watch <dossier>        # surveillance (refuse en séance)
.venv/bin/python -m cli.main bilan [--since JJ/MM] [--stake 2]
.venv/bin/python -m cli.main leaks [--stake 2] ; theme [--set famille] ; weekly [--week 2026-W43]
```
Pipeline d'import (`core/adapt/steps.py`) : spots → typage → population → décisions → fuites/thème → entraînement →
paliers (→ tilt, hebdo). Les sous-modules ont leurs notes : `core/*/NOTES_*.md`, `web/NOTES_WEB.md`.

## Façon de travailler
Un jalon à la fois (M0 → M8, section 9), **tests du critère de passage écrits avant le code**, un commit + push par jalon,
pas de refonte après M1. Décision non couverte par la spec → la plus raisonnable, notée dans `NOTES.md`. Blocage > 2 h →
`NOTES.md`, contourner. Interdits : UI lourde, authentification, cloud, Docker, microservices, optimisation prématurée,
réécriture du parser pour un format non observé. Les données personnelles (`data/`) ne sont jamais versionnées ; seules les
3 fixtures anonymisées de `tests/fixtures/` le sont. Mode d'emploi utilisateur : `docs/LISEZMOI.md`.
