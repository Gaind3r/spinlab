"""Zones préflop fondées sur les fréquences cibles du solveur (3.2–3.3, `knowledge/preflop_*.yaml`) : pour une décision
d'ouverture, de défense face à un min-raise ou face à un limp, la main du héros est située par son rang (part des
combos meilleurs) et comparée à la part de mains que la référence joue. Zone « jouer » / « jeter » / « limite » (± 5
points). Le modèle d'EV d'ouverture reste affiché à titre indicatif : il est trop grossier pour juger seul un fold
(réalisation postflop approchée)."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from core.equity import HAND_CLASSES, class_combos
from core.parser.handclass import preflop_ranking

MARGIN = 0.05

try:  # tables du jalon M2
    from core.nash.tables import target_frequencies as _tf
except Exception:  # pragma: no cover
    _tf = None


@lru_cache(maxsize=1)
def _percentiles() -> dict[str, float]:
    """Part des combos de rang meilleur ou égal (0,005 pour AA, 1,0 pour 32o)."""
    rk = preflop_ranking()
    order = sorted(HAND_CLASSES, key=lambda c: rk.get(c, 169))
    out, acc = {}, 0
    for c in order:
        acc += class_combos(c)
        out[c] = acc / 1326.0
    return out


def hand_percentile(cls169: str) -> float:
    return _percentiles().get(cls169, 1.0)


def _mid(x) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, (list, tuple)):
        return (float(x[0]) + float(x[1])) / 200.0
    return float(x) / 100.0


def _nash_pct(kind: str, S: float) -> Optional[float]:
    try:
        from core.decision import nash_adapter as nash
        from core.decision.ranges import range_pct
        rng, _ = nash.hu_push_range(S) if kind == "hu" else nash.btn_push_range(S)
        return range_pct(rng)
    except Exception:
        return None


def play_target(street: str, facing: str, heads_up: bool, position: str, players: int, S: float) -> Optional[dict]:
    """{target: part de mains à jouer (0..1), lines: lignes recommandées, source, label} ou None si hors périmètre."""
    if street != "preflop":
        return None
    tf = _tf if _tf is not None else (lambda *_: None)
    # ---- premier à parler
    if facing == "nothing":
        if heads_up and position == "SB":
            if S < 8:
                p = _nash_pct("hu", S)
                return {"target": p or 0.70, "lines": ["shove"], "source": "[NASH] tapis/jeter HU", "spot": "sb_hu_first_in"}
            blk = tf("sb_hu_first_in", S) or {}
            acts = blk.get("actions", {})
            if S < 11:
                tot = (_mid(acts.get("limp")) or 0.52) + (_mid(acts.get("shove")) or 0.29)
                return {"target": min(0.95, tot), "lines": ["limp", "shove"], "source": "[SOLVEUR] limp 45–60 % / tapis 22–36 % à 8–10 BB", "spot": "sb_hu_first_in"}
            if S < 21:
                return {"target": 0.80, "lines": ["minraise", "limp"], "source": "[SOLVEUR] min-raise ou limp 70–90 % à 11–20 BB", "spot": "sb_hu_first_in"}
            return {"target": 0.95, "lines": ["minraise", "limp"], "source": "[MARKETING Team Bas] ≈ 95 % à 21–25 BB", "spot": "sb_hu_first_in"}
        if not heads_up and position == "BTN":
            if S < 7:
                p = _nash_pct("btn", S)
                return {"target": p or 0.39, "lines": ["shove"], "source": "[NASH] push/fold pur ≤ 6 BB (RangeMyHand)", "spot": "btn_open"}
            if S < 11:
                return {"target": 0.45, "lines": ["shove", "minraise"], "source": "[NASH + SOLVEUR] open-jam ≈ ⅓ + min-raise le haut (7–10 BB)", "spot": "btn_open"}
            if S < 16:
                return {"target": 0.45, "lines": ["minraise", "shove"], "source": "[SOLVEUR] min-raise + open-jam des As assortis et paires moyennes (11–15 BB)", "spot": "btn_open"}
            if S < 20:
                return {"target": 0.42, "lines": ["minraise"], "source": "[SOLVEUR] min-raise 2 BB (16–19 BB)", "spot": "btn_open"}
            blk = tf("btn_open", S) or {}
            return {"target": _mid((blk.get("actions") or {}).get("raise")) or 0.39, "lines": ["minraise"], "source": "[SOLVEUR] GTO Gecko 38–40 % à 20–25 BB", "spot": "btn_open"}
        if not heads_up and position == "SB":
            return {"target": 0.67, "lines": ["raise", "complete"], "source": "[SOLVEUR] relance ~3 BB polarisée + limp large, fold du tiers bas", "spot": "sb_vs_btn_fold"}
        return None
    # ---- face à un min-raise (relance plus grosse : défense × 0,8 ; face à un 3-bet : continuer avec le tiers haut)
    if facing in ("minraise", "raise", "3bet"):
        if facing == "3bet":
            return {"target": 0.35, "lines": ["call", "shove"], "source": "[SOLVEUR] face à un 3-bet : continuer (payer / 4-bet tapis) avec ≈ le tiers haut de l'ouverture (3.2, approximation)", "spot": "vs_3bet"}
        k = 1.0 if facing == "minraise" else 0.8
        suffix = "" if facing == "minraise" else " ; relance plus grosse → défense × 0,8 (approximation)"
        if heads_up and position == "BB":
            t = 0.50 if S <= 10 else (0.75 if S < 21 else 0.70)
            src = "[SOLVEUR] BB vs min-raise HU : ≤ 10 BB tapis/call ≈ 50 % (15 BB : « fold ou tapis dominent »), 70–80 % à 11–20 BB, ≈ 70 % à 21–25" + suffix
            return {"target": t * k, "lines": ["call", "shove"], "source": src, "spot": "bb_hu_vs_minraise"}
        if position == "BB":
            t = 0.45 if S <= 10 else 0.67
            return {"target": t * k, "lines": ["call", "3bet", "shove"], "source": "[SOLVEUR] BB défend 65–70 % vs min-raise du bouton (≈ 45 % à ≤ 10 BB, tapis ou fold)" + suffix, "spot": "bb_vs_btn_raise"}
        if position == "SB":
            return {"target": 0.35 * k, "lines": ["call", "3bet", "shove"], "source": "[SOLVEUR] SB vs ouverture : 3-bet ≈ 10–14 %, call serré (hors position, un joueur derrière)" + suffix, "spot": "sb_vs_btn_raise"}
        return None
    # ---- face à un limp
    if facing == "limp" and position == "SB" and not heads_up:
        # SB face au limp du bouton, BB derrière : iso / tapis avec la moitié haute, compléter le reste (pas de source
        # chiffrée publiée pour ce nœud : approximation notée, à remplacer par la population dès n ≥ 30)
        return {"target": 0.45, "lines": ["iso", "shove"], "source": "[COACH] approximation : iso ou tapis sur le limp du bouton ≈ 45 %, compléter le reste", "spot": "sb_vs_btn_limp"}
    if facing == "limp" and position == "BB":
        if S <= 8:
            p = _nash_pct("hu", S)
            return {"target": (p or 0.65) * 0.9, "lines": ["shove"], "source": "[NASH] tapis sur limp ≤ 8 BB (grille HU, repère prudent)", "spot": "bb_hu_vs_limp"}
        if S <= 15:
            return {"target": 0.55, "lines": ["iso", "shove"], "source": "[SOLVEUR] iso 2,5 BB / 4 BB / tapis à 8–15 BB", "spot": "bb_hu_vs_limp"}
        return {"target": 0.60, "lines": ["iso"], "source": "[SOLVEUR] iso 3 BB top 60 % ; « checker l'option est une fuite »", "spot": "bb_hu_vs_limp"}
    return None


def zone_for(hand_pct: float, target: float, margin: float = MARGIN) -> str:
    if hand_pct <= target - margin:
        return "play"
    if hand_pct >= target + margin:
        return "fold"
    return "edge"


ZONE_FR = {"play": "dans la zone à jouer", "fold": "hors de la zone à jouer", "edge": "à la limite de la zone"}
