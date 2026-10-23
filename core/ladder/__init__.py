"""Paliers de montée, simulateur de bankroll, variance, Overdrive (7.5, 7.6, annexe A, test V10).

Fonctions pures : la configuration vient de `config/ladder.yaml`, les tables de `knowledge/stakes.yaml` et
`knowledge/overdrive.yaml` ; l'orchestrateur fournit les chiffres (aucun accès à la base ici)."""
from .ladder import load_ladder, steps, step_for, current_step, progress_report, tables_warnings, evaluate_criteria  # noqa: F401
from .simulator import simulate, summary_lines, p_win, ev_eur_per_game, v10_checks  # noqa: F401
from .variance import ci_half_width, games_to_distinguish, evroi, eur_per_cev_point, cev_to_eur_per_game, landmarks  # noqa: F401
from .overdrive import (  # noqa: F401
    load_overdrive, miles_for, status_for, cashback_rate, games_per_unlock, boost_factor, plan, example,
)
