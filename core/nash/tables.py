"""Lecture des tables préflop encodées (`knowledge/preflop_hu.yaml`, `knowledge/preflop_3max.yaml`).

Les YAML portent les fréquences cibles par bande de tapis (cahier des charges §3.2, §3.3), la table Nash de référence
(HRC / RangeMyHand), les grilles R3 / R9 (§3.5) et le ratio de secours du bouton. Rien de stratégique n'est codé ici.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

import eval7
import yaml

from core import KNOWLEDGE_DIR

PREFLOP_HU = KNOWLEDGE_DIR / "preflop_hu.yaml"
PREFLOP_3MAX = KNOWLEDGE_DIR / "preflop_3max.yaml"


@lru_cache(maxsize=1)
def load_preflop_tables() -> dict:
    """Charge les deux fichiers : {"hu": ..., "3max": ...}."""
    with PREFLOP_HU.open(encoding="utf-8") as f:
        hu = yaml.safe_load(f)
    with PREFLOP_3MAX.open(encoding="utf-8") as f:
        t3 = yaml.safe_load(f)
    return {"hu": hu, "3max": t3}


def list_spots() -> dict[str, str]:
    """Nom de spot → description, sur les deux fichiers."""
    out = {}
    for key in ("3max", "hu"):
        for name, spot in load_preflop_tables()[key]["spots"].items():
            out[name] = spot.get("description", "")
    return out


def _find_spot(spot: str) -> tuple[str, dict]:
    tables = load_preflop_tables()
    for key in ("3max", "hu"):
        if spot in tables[key]["spots"]:
            return key, tables[key]["spots"][spot]
    raise KeyError(f"spot inconnu : {spot} (connus : {', '.join(list_spots())})")


def target_frequencies(spot: str, S: float) -> Optional[dict]:
    """Bloc de fréquences cibles applicable au spot à S BB (bande [stack_min, stack_max[ la plus étroite qui contient S),
    enrichi de `spot`, `file`, `band`. None si aucune bande ne couvre S.
    Ex. `target_frequencies("btn_open", 22)` → actions raise [38, 40], limp 0."""
    key, data = _find_spot(spot)
    best = None
    for block in data["blocks"]:
        lo, hi = float(block["stack_min"]), float(block["stack_max"])
        if lo <= S < hi:
            width = hi - lo
            if best is None or width < best[0]:
                best = (width, block)
    if best is None:
        return None
    block = dict(best[1])
    block.update({"spot": spot, "file": key, "band": [block["stack_min"], block["stack_max"]],
                  "description": data.get("description", "")})
    return block


def depth_band(S: float) -> str:
    """Bande d'affichage du tapis effectif (`<=7`, `8-12`, `13-17`, `18-25`)."""
    for band in load_preflop_tables()["hu"]["depth_bands"]:
        if float(band["stack_min"]) <= S < float(band["stack_max"]):
            return band["name"]
    return load_preflop_tables()["hu"]["depth_bands"][-1]["name"]


# ----------------------------------------------------------------------------------------------------------------
# références Nash (§3.3)
# ----------------------------------------------------------------------------------------------------------------
def nash_reference_rows() -> list[dict]:
    return load_preflop_tables()["hu"]["nash_pushfold_reference"]["rows"]


def hrc_reference() -> dict[int, dict]:
    """{stack: {"push": %, "call": %}} des colonnes HRC (lignes renseignées seulement)."""
    out = {}
    for row in nash_reference_rows():
        if row.get("hrc_sb_push") is not None:
            out[int(row["stack"])] = {"push": float(row["hrc_sb_push"]), "call": float(row["hrc_bb_call"])}
    return out


def rmh_reference() -> dict[int, dict]:
    """{stack: {"sb_hu_push": %, "btn3_push": %}} des colonnes RangeMyHand."""
    return {int(r["stack"]): {"sb_hu_push": float(r["rmh_sb_push"]), "btn3_push": float(r["rmh_btn3_push"])}
            for r in nash_reference_rows()}


def hrc_tolerance_points() -> float:
    return float(load_preflop_tables()["hu"]["nash_pushfold_reference"].get("tolerance_points", 3))


def btn_pushfold_config() -> dict:
    """Bloc `btn_pushfold` de preflop_3max.yaml (nœuds RangeMyHand, ratio de secours)."""
    return load_preflop_tables()["3max"]["btn_pushfold"]


def btn_fallback_ratio() -> float:
    return float(btn_pushfold_config()["fallback_ratio_btn_over_hu"])


# ----------------------------------------------------------------------------------------------------------------
# garde-fous R3 / R9 (§3.5)
# ----------------------------------------------------------------------------------------------------------------
def r3_block(villain_bb: float) -> Optional[dict]:
    """Bande R3 applicable au tapis de l'adversaire qui pousse (bornes : > 10 ; 6–10 inclus ; < 6)."""
    for band in load_preflop_tables()["3max"]["guardrails"]["r3_call_vs_shove"]["bands"]:
        lo, hi = float(band["villain_bb_min"]), float(band["villain_bb_max"])
        ok_lo = villain_bb >= lo if band.get("inclusive_min", True) else villain_bb > lo
        ok_hi = villain_bb <= hi if band.get("inclusive_max", False) else villain_bb < hi
        if ok_lo and ok_hi:
            return band
    return None


def r3_call_range(villain_bb: float) -> Optional[str]:
    """Grille R3 de call face à tapis (garde-fou) : > 10 BB → 228 combos ; 6–10 BB → 502 combos ; < 6 BB → None
    (« large » : pas de grille fixe)."""
    band = r3_block(villain_bb)
    return None if band is None else band.get("range")


def r9_deep_shove_range() -> str:
    """Grille R9 : seules mains autorisées à pousser un tapis d'ouverture > 15 BB."""
    return load_preflop_tables()["3max"]["guardrails"]["r9_deep_shove"]["range"]


def count_combos(range_text: str) -> int:
    """Nombre de combos d'une range en notation eval7 (`22+, A2s+, KTo+`)."""
    return len(list(eval7.HandRange(range_text)))
