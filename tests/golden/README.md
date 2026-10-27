# Jeu d'or de l'audit indépendant

`golden.json` : situations jugées en aveugle par trois juges indépendants (audit du 25–26/10/2026, `docs/AUDIT_INDEPENDANT.md`),
plus les situations d'étalonnage à réponse prouvable et les mains signalées par le joueur. Chaque entrée :

- `id`, `kind` (`real` : main réelle anonymisée sérialisée avec `core.parser.serialize` ; `drill` : exercice préflop régénéré),
- `family` (famille de situation), `evidence` (niveau de preuve du moteur au moment du jugement : calculé / mesuré / tendance / règle),
- `acceptable` : actions acceptables (vocabulaire des options du moteur : fold, check, call, limp, complete, minraise, raise,
  3bet, iso, shove, bet_small, bet_medium, bet_big),
- `confidence` (1–5, moyenne des juges), `source` (jugement : juges, étalonnage, le joueur),
- `real` : `hand` (JSON de la main), `action_ord` (l'action du héros jugée), `villain_type`, `stake`, `population` (lignes de
  `population_stats` utilisées par le moteur à ce nœud, pour rejouer dans les mêmes conditions),
- `drill` : `kind`, `hand` (classe 169), `eff_stack_bb`, `position`, `players`, `reference`, `villain_bb`.

Rejouer : `make test-golden` (`tests/test_golden.py`) — échoue si le moteur recommande une action hors des acceptables sur
plus de 5 % du jeu, ou sur une seule situation « calculée ». Ajouter une main signalée par le joueur : une entrée `real` avec la
main sérialisée (`tools/blind_judge.py golden --add-spot <spot_id> --acceptable fold,call`).
