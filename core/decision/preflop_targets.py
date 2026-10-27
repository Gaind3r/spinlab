"""Zones préflop fondées sur les fréquences cibles du solveur (3.2–3.3, `knowledge/preflop_*.yaml`) : pour une décision
d'ouverture, de défense face à un min-raise ou face à un limp, la main du héros est située par son rang (part des
combos meilleurs) et comparée à la part de mains que la référence joue. Zone « jouer » / « jeter » / « limite » (± 5
points). Le modèle d'EV d'ouverture reste affiché à titre indicatif : il est trop grossier pour juger seul un fold
(réalisation postflop approchée).

Ordre des mains (audit 2026-10-26) : quand une liste main par main est publiée (bouton ≥ 16 BB : liste GTO Gecko 25 BB),
elle tranche. Sinon la main est classée par **EV de tapis Nash tête-à-tête à la profondeur du spot** (`core.nash.push_ranking`,
[NASH + CALCUL]) : cet ordre place les petites paires et les connecteurs assortis comme les ranges publiées (22 dans les
20 % meilleures à 20 BB, 65s vers 34 %), alors que l'ordre par équité contre une main aléatoire les mettait hors de
toute zone (22 : 48 %, 65s : 72 %) et faisait compter une ouverture de 22 au bouton comme une erreur."""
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
def _percentiles_equity() -> dict[str, float]:
    """Part des combos de rang meilleur ou égal (0,005 pour AA, 1,0 pour 32o), ordre par équité contre une main aléatoire."""
    rk = preflop_ranking()
    order = sorted(HAND_CLASSES, key=lambda c: rk.get(c, 169))
    out, acc = {}, 0
    for c in order:
        acc += class_combos(c)
        out[c] = acc / 1326.0
    return out


@lru_cache(maxsize=64)
def _percentiles_push(S_key: float) -> dict[str, float]:
    """Même part cumulée, ordre par EV de tapis Nash tête-à-tête à S BB (secours : ordre par équité)."""
    try:
        from core.nash import push_ranking
        order = push_ranking(S_key)
    except Exception:  # pragma: no cover
        return _percentiles_equity()
    out, acc = {}, 0
    for c in order:
        acc += class_combos(c)
        out[c] = acc / 1326.0
    return out


def hand_percentile(cls169: str, S: Optional[float] = None) -> float:
    """Part des mains au moins aussi bonnes que `cls169`. Avec `S` : ordre par EV de tapis Nash à S BB (bornée 3–25,
    arrondie au demi-BB) ; sans `S` : ordre par équité contre une main aléatoire (drills, affichage)."""
    if S is None:
        return _percentiles_equity().get(cls169, 1.0)
    key = round(max(3.0, min(25.0, float(S))) * 2) / 2
    return _percentiles_push(key).get(cls169, 1.0)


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


@lru_cache(maxsize=16)
def _range_set(text: str) -> frozenset:
    from core.decision.rules import _range_classes
    return _range_classes(text)


def play_target(street: str, facing: str, heads_up: bool, position: str, players: int, S: float) -> Optional[dict]:
    """{target: part de mains à jouer (0..1), lines: lignes recommandées, source, label, [range, range_edge]} ou None si hors
    périmètre. `range` (liste main par main publiée) tranche quand elle existe."""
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
            blk = tf("btn_open", max(S, 20.0)) or {}
            out = {"target": _mid((blk.get("actions") or {}).get("raise")) or 0.39, "lines": ["minraise"], "spot": "btn_open",
                   "source": "[SOLVEUR] liste GTO Gecko 25 BB (22+, A2s+, K4s+, Q6s+, J7s+, T7s+, 97s+, 86s+, 75s+, 65s, A2o+, K8o+, Q9o+, J9o+, T9o)"}
            if blk.get("range_raise"):
                out["range"] = blk["range_raise"]
                out["range_edge"] = blk.get("range_edge") or ""
            return out
        if not heads_up and position == "SB":
            return {"target": 0.67, "lines": ["raise", "complete"], "source": "[SOLVEUR] relance ~3 BB polarisée + limp large, fold du tiers bas", "spot": "sb_vs_btn_fold"}
        return None
    # ---- face à un min-raise (relance plus grosse : défense × 0,8 ; face à un 3-bet : continuer avec le tiers haut)
    if facing in ("minraise", "raise", "3bet"):
        if facing == "3bet":
            return {"target": 0.35, "lines": ["call", "shove"], "source": "[SOLVEUR] face à un 3-bet : continuer (payer / 4-bet tapis) avec ≈ le tiers haut de l'ouverture (3.2, approximation)", "spot": "vs_3bet"}
        k = 1.0 if facing == "minraise" else 0.8
        suffix = "" if facing == "minraise" else " ; relance plus grosse → défense × 0,8 (approximation)"
        agg = "3bet" if S >= 20 else "shove"   # 3.2 : 3-bet = tapis vers 18 BB ; 3-bet ≈ 3× (6 BB) à 20–25 BB
        if heads_up and position == "BB":
            t = 0.50 if S <= 10 else (0.75 if S < 21 else 0.70)
            src = "[SOLVEUR] BB vs min-raise HU : ≤ 10 BB tapis/call ≈ 50 % (15 BB : « fold ou tapis dominent »), 70–80 % à 11–20 BB, ≈ 70 % à 21–25" + suffix
            return {"target": t * k, "lines": ["call", agg], "source": src, "spot": "bb_hu_vs_minraise"}
        if position == "BB":
            t = 0.45 if S <= 10 else 0.67
            return {"target": t * k, "lines": ["call", agg], "source": "[SOLVEUR] BB défend 65–70 % vs min-raise du bouton (≈ 45 % à ≤ 10 BB, tapis ou fold)" + suffix, "spot": "bb_vs_btn_raise"}
        if position == "SB":
            return {"target": 0.35 * k, "lines": ["call", agg], "source": "[SOLVEUR] SB vs ouverture : 3-bet ≈ 10–14 %, call serré (hors position, un joueur derrière)" + suffix, "spot": "sb_vs_btn_raise"}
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


def zone_for_hand(cls169: Optional[str], hand_pct: float, tgt: dict, margin: float = MARGIN) -> str:
    """Zone d'une main : par appartenance à la liste publiée quand la cible en a une (`range` / `range_edge`), sinon
    par centile ± marge."""
    rng = tgt.get("range") if tgt else None
    if rng and cls169:
        if cls169 in _range_set(rng):
            return "edge" if cls169 in _range_set(tgt.get("range_edge") or "") else "play"
        if cls169 in _range_set(tgt.get("range_edge") or ""):
            return "edge"
        return "fold"
    return zone_for(hand_pct, tgt["target"], margin)


ZONE_FR = {"play": "dans la zone à jouer", "fold": "hors de la zone à jouer", "edge": "à la limite de la zone"}
