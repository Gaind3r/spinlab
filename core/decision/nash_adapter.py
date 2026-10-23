"""Accès défensif au module Nash (`core/nash`, jalon M2) : fréquences de tapis/call HU, grille bouton RangeMyHand,
calls à 3, grilles R3. Si le module n'est pas disponible, repli documenté sur des seuils par classement préflop
(approximation, étiquetée « secours » dans les sorties)."""
from __future__ import annotations

from typing import Optional

from core.decision.ranges import top_pct_range, _ranked_classes

try:  # pragma: no cover - dépend du jalon M2
    from core import nash as _nash
except Exception:  # noqa: BLE001
    _nash = None

SOURCE_HU = "Nash HU tapis/jeter calculé (point fixe 169 mains)"
SOURCE_BTN = "RangeMyHand Nash push/fold ranges (www.rangemyhand.com), CC BY 4.0"
SOURCE_FALLBACK = "secours : seuil 0,57 × HU par classement préflop (module Nash absent)"

# pourcentages HU HRC (3.3) pour le secours
_HU_PUSH = {5: 0.741, 6: 0.701, 7: 0.662, 8: 0.626, 10: 0.566, 12: 0.514, 15: 0.457, 18: 0.421, 20: 0.409, 25: 0.353}
_HU_CALL = {5: 0.686, 6: 0.596, 7: 0.508, 8: 0.484, 10: 0.385, 12: 0.330, 15: 0.284, 18: 0.238, 20: 0.217, 25: 0.19}


def _interp(table: dict, s: float) -> float:
    ks = sorted(table)
    s = max(ks[0], min(ks[-1], s))
    for a, b in zip(ks, ks[1:]):
        if a <= s <= b:
            t = (s - a) / (b - a) if b > a else 0
            return table[a] + t * (table[b] - table[a])
    return table[ks[-1]]


def available() -> bool:
    return _nash is not None


def hu_push_range(S: float) -> tuple[dict[str, float], str]:
    if _nash is not None and hasattr(_nash, "nash_hu"):
        try:
            res = _nash.nash_hu(S)
            return dict(res["push"]), SOURCE_HU
        except Exception:
            pass
    return top_pct_range(_interp(_HU_PUSH, S)), SOURCE_FALLBACK


def hu_call_range(S: float) -> tuple[dict[str, float], str]:
    if _nash is not None and hasattr(_nash, "nash_hu"):
        try:
            res = _nash.nash_hu(S)
            return dict(res["call"]), SOURCE_HU
        except Exception:
            pass
    return top_pct_range(_interp(_HU_CALL, S)), SOURCE_FALLBACK


def btn_push_range(S: float) -> tuple[dict[str, float], str]:
    if _nash is not None and hasattr(_nash, "btn_push_freq"):
        try:
            from core.equity import HAND_CLASSES
            return {c: float(_nash.btn_push_freq(c, S)) for c in HAND_CLASSES}, SOURCE_BTN
        except Exception:
            pass
    return top_pct_range(0.57 * _interp(_HU_PUSH, S)), SOURCE_FALLBACK


def call_vs_btn_shove_range(S: float, position: str) -> tuple[dict[str, float], str]:
    if _nash is not None and hasattr(_nash, "sb_call_vs_btn_shove"):
        try:
            from core.equity import HAND_CLASSES
            fn = _nash.sb_call_vs_btn_shove if position == "SB" else _nash.bb_call_vs_btn_shove
            return {c: float(fn(c, S)) for c in HAND_CLASSES}, "calls à 3 : calcul propre point fixe"
        except Exception:
            pass
    return top_pct_range(0.8 * _interp(_HU_CALL, S)), SOURCE_FALLBACK


def push_freq(cls: str, S: float, heads_up: bool, position: str) -> tuple[float, str]:
    rng, src = hu_push_range(S) if (heads_up or position != "BTN") else btn_push_range(S)
    return float(rng.get(cls, 0.0)), src


def call_freq(cls: str, S: float, heads_up: bool, position: str) -> tuple[float, str]:
    rng, src = hu_call_range(S) if heads_up else call_vs_btn_shove_range(S, position)
    return float(rng.get(cls, 0.0)), src


def ordering() -> list[str]:
    return _ranked_classes()
