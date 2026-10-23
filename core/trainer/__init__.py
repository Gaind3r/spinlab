"""Entraîneur (§7.4) : SM-2 (1, 3, 7, 14, 30 j ; échec → 1), items (drills préflop depuis les grilles Nash /
RangeMyHand, mes erreurs, population, manuel), séances entrelacées avec thème de la semaine, mode pression, mode RNG,
score en EV perdue, tableau de transfert, cursus (`knowledge/curriculum.yaml`), persistance SQLite.

Décisions et écarts : `core/trainer/NOTES_TRAINER.md`.
"""
from .sm2 import INTERVALS_DAYS, next_schedule, quality_from_attempt  # noqa: F401
from .items import (  # noqa: F401
    CATEGORIES,
    SOURCES,
    TrainingItem,
    RankBackend,
    NashBackend,
    default_backend,
    set_default_backend,
    drill_btn_open,
    drill_btn_push,
    drill_call_vs_shove,
    drill_hu_call,
    drill_hu_push,
    drill_iso_vs_limp,
    drill_transition,
    drill_unequal_stacks,
    from_population_freq,
    from_verdict,
    generate_preflop_drills,
    manual_item,
    range_classes,
)
from .scheduler import (  # noqa: F401
    build_session,
    current_level,
    interleave,
    load_curriculum,
    max_run,
    pressure_batches,
    unlock_status,
)
from .score import after_drill_question, ev_lost, grade, is_correct, transfer_table  # noqa: F401
from .store import (  # noqa: F401
    attempts_by_category,
    daily_stats,
    drill_attempts_by_node,
    due_items,
    new_items,
    real_verdicts_by_node,
    record_attempt,
    regenerate_from_verdicts,
    save_items,
)
