"""Nash préflop (jalon M2) : tapis/jeter tête-à-tête calculé, grille du bouton à 3 (RangeMyHand, CC BY 4.0), calls à 3
face au tapis du bouton, repère « tapis sur limp », tables préflop encodées (§3.2, §3.3, R3, R9).

Caches dérivés dans `knowledge/` : `equity_169.json`, `nash_hu.json`, `nash_calls3.json` (régénérables avec
`python -m core.nash.hu_pushfold` / `python -m core.nash.calls3`). Décisions et écarts : `core/nash/NOTES_M2.md`.
"""
from .btn3 import (  # noqa: F401
    ATTRIBUTION,
    btn_push_fallback,
    btn_push_fallback_pct,
    btn_push_freq,
    btn_push_freq_any,
    btn_push_pct,
    btn_push_range,
    btn_push_vector,
    csv_available,
    describe as describe_btn,
    load_rmh,
    sb_hu_push_freq_rmh,
    sb_hu_push_pct_rmh,
)
from .calls3 import (  # noqa: F401
    bb_call_pct,
    bb_call_vs_btn_shove,
    bb_overcall,
    bb_overcall_pct,
    calls3_summary,
    calls3_table,
    equity3_tensor,
    mc_equity_vs_two_ranges,
    sb_call_pct,
    sb_call_vs_btn_shove,
    solve_calls3,
    source_used,
)
from .hu_pushfold import (  # noqa: F401
    STACKS as HU_STACKS,
    ev_call,
    ev_call_vector,
    ev_push,
    ev_push_vector,
    exploitability,
    hu_call_freq,
    hu_call_pct,
    hu_call_range,
    hu_push_freq,
    hu_push_pct,
    hu_push_range,
    nash_hu,
    nash_hu_table,
    push_ranking,
    solve_hu,
)
from .limp_shove import (  # noqa: F401
    equity_vs_call_range,
    limper_call_range,
    shove_over_limp_detail,
    shove_over_limp_ev,
    shove_over_limp_range,
)
from .removal import COMBO_COUNTS, class_weights, removal_weights_2, removal_weights_3, weighted_pct  # noqa: F401
from .tables import (  # noqa: F401
    btn_fallback_ratio,
    count_combos,
    depth_band,
    hrc_reference,
    hrc_tolerance_points,
    list_spots,
    load_preflop_tables,
    r3_block,
    r3_call_range,
    r9_deep_shove_range,
    rmh_reference,
    target_frequencies,
)
