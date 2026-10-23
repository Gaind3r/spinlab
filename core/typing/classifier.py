"""Classifieur événementiel d'adversaire (6.9) : des observables aux étiquettes rec / reg / unknown.

Les marqueurs, leurs poids et leurs seuils viennent de `knowledge/markers.yaml` (aucune valeur de stratégie ici).
Chaque marqueur compte une fois par adversaire et par partie ; ses occurrences sont listées dans `evidence`.
Règles : rec si `score_rec ≥ label_threshold.rec` ; reg seulement si `score_reg ≥ label_threshold.reg`, aucun marqueur
rec n'a tiré et le joueur a été vu sur ≥ `reg_requires_min_hands` mains ; sinon unknown, traité en rec sous
`unknown_is_rec_below_stake` € (`effective_label`). Pur : pas de base, pas de web.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Callable, Optional

import yaml

from core import KNOWLEDGE_DIR
from core.models import Hand
from core.typing.events import (NO_PAIR_CLASSES, STRONG_CLASSES, VillainEvent, events_by_player,
                                extract_villain_events)

MARKERS_PATH = KNOWLEDGE_DIR / "markers.yaml"
LABELS = ("rec", "reg", "unknown")
DEPTH_TOP_BB = 25.0          # la bande 18–25 est ouverte vers le haut (tapis ≥ 26 BB restent dedans, cf. depth_band)
CONFIDENCE_HANDS_FULL = 20   # structurel : au-delà de 20 mains, l'effectif ne limite plus la confiance

SUBLABEL_FR = {
    "limper": "limpeur", "big_baller": "big baller", "sizing_tell": "sizing tell", "fast_player": "joueur rapide",
    "station": "station", "non_value_bettor": "non-value-bettor", "under_bluffer": "sous-bluffeur",
    "passive": "passif", "maniac": "maniac", "nit": "nit", "bb_overfolder": "BB qui couche trop",
}
LABEL_FR = {"rec": "récréatif", "reg": "régulier", "unknown": "inconnu"}


# ----------------------------------------------------------------------------------------------------------------
# configuration
# ----------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _markers_cfg_cached() -> dict:
    return yaml.safe_load(MARKERS_PATH.read_text(encoding="utf-8"))


def load_markers_cfg() -> dict:
    """Contenu de `knowledge/markers.yaml` (mis en cache)."""
    return _markers_cfg_cached()


def marker_by_id(cfg: dict) -> dict[str, dict]:
    return {m["id"]: m for m in cfg.get("markers", [])}


# ----------------------------------------------------------------------------------------------------------------
# étiquette
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class Label:
    """Étiquette d'un adversaire pour une partie."""
    player: str
    label: str                                  # rec / reg / unknown
    sublabels: list[str]
    confidence: float                           # 0..1 : score et nombre de mains
    score_rec: float
    score_reg: float
    evidence: list[dict]                        # {marker, hand_id, street, detail, label, weight, sublabel}
    hands: int
    effective_label: str                        # étiquette appliquée par le moteur (unknown → rec sous 10 €)
    stake: Optional[float] = None
    memory: Optional[dict] = None               # prior de mémoire utilisé, s'il y en a un

    @property
    def markers(self) -> list[str]:
        seen: list[str] = []
        for e in self.evidence:
            if e["marker"] not in seen:
                seen.append(e["marker"])
        return seen

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class _Firing:
    hand_id: str
    street: Optional[str]
    detail: dict = field(default_factory=dict)


def _hand_idx(e: VillainEvent) -> int:
    return int(e.detail.get("hand_idx", 0))


def _chrono(events: list[VillainEvent]) -> list[VillainEvent]:
    return sorted(events, key=lambda e: (_hand_idx(e), int(e.detail.get("ord", 0))))


def _in_depth(eff: Optional[float], lo: Optional[float], hi: Optional[float]) -> bool:
    if eff is None:
        return False
    if lo is not None and eff < lo:
        return False
    if hi is not None and hi < DEPTH_TOP_BB and eff > hi:
        return False
    return True


def _depth_range(m: dict, default: tuple[Optional[float], Optional[float]]) -> tuple[Optional[float], Optional[float]]:
    rng = m.get("depth_bb")
    if rng is None:
        return default
    return (rng[0], rng[1] if len(rng) > 1 else None)


class _Ctx:
    """Événements d'un joueur indexés par type, avec les mains où il a été vu."""

    def __init__(self, events: list[VillainEvent], hand_idxs: Optional[list[int]] = None):
        self.by: dict[str, list[VillainEvent]] = {}
        for e in _chrono(events):
            self.by.setdefault(e.event, []).append(e)
        seen = sorted({_hand_idx(e) for e in events})
        self.hand_idxs = sorted(set(hand_idxs)) if hand_idxs else seen

    def get(self, event: str) -> list[VillainEvent]:
        return self.by.get(event, [])


# ----------------------------------------------------------------------------------------------------------------
# évaluateurs (un par identifiant de marqueur ; retournent les occurrences)
# ----------------------------------------------------------------------------------------------------------------
def _m_btn_open_limp_deep(m: dict, c: _Ctx) -> list[_Firing]:
    lo, hi = _depth_range(m, (15, 25))
    return [_Firing(e.hand_id, e.street, {"eff_bb": e.detail["eff_bb"], "band": e.detail["band"]})
            for e in c.get("btn_open_limp") if _in_depth(e.detail.get("eff_bb"), lo, hi)]


def _sb_free_occasions(c: _Ctx) -> list[VillainEvent]:
    """Décisions SB sans relance devant (limp / relance / fold possibles)."""
    return [e for e in c.get("preflop_entry") if e.detail["position"] == "SB" and e.detail["facing"] in ("nothing", "limp")]


def _m_sb_limp_short_often(m: dict, c: _Ctx) -> list[_Firing]:
    dmax = float(m.get("depth_bb_max", 12.5))
    occ = [e for e in _sb_free_occasions(c) if e.detail["eff_bb"] <= dmax]
    limps = [e for e in c.get("sb_limp") if e.detail["eff_bb"] <= dmax]
    if len(occ) < int(m.get("min_occasions", 3)) or not limps:
        return []
    rate = len(limps) / len(occ)
    if rate < float(m.get("threshold", 0.30)):
        return []
    return [_Firing(limps[-1].hand_id, "preflop", {"limps": len(limps), "occasions": len(occ), "rate": round(rate, 3),
                                                     "depth_bb_max": dmax, "hand_ids": [e.hand_id for e in limps]})]


def _m_sb_limp_only(m: dict, c: _Ctx) -> list[_Firing]:
    limps = c.get("sb_limp")
    raises = [e for e in c.get("open_raise") + c.get("open_shove") if e.detail["position"] == "SB"]
    entries = len(limps) + len(raises)
    if len(limps) < int(m.get("min_occasions", 3)) or entries == 0:
        return []
    share = len(limps) / entries
    if share < float(m.get("threshold", 0.75)) or raises:
        return []
    return [_Firing(limps[-1].hand_id, "preflop", {"limps": len(limps), "entries": entries, "share": round(share, 3),
                                                     "open_raises": len(raises), "hand_ids": [e.hand_id for e in limps],
                                                     "eff_bb": [e.detail["eff_bb"] for e in limps]})]


def _m_btn_vpip_extreme(m: dict, c: _Ctx) -> list[_Firing]:
    lo, hi = _depth_range(m, (20, 25))
    occ = [e for e in c.get("preflop_entry")
           if e.detail["position"] == "BTN" and not e.detail["heads_up"] and _in_depth(e.detail["eff_bb"], lo, hi)]
    if len(occ) < int(m.get("min_occasions", 8)):
        return []
    vpip = sum(1 for e in occ if e.detail["vpip"]) / len(occ)
    if vpip <= float(m.get("low", 0.25)) or vpip >= float(m.get("high", 0.45)):
        return [_Firing(occ[-1].hand_id, "preflop", {"vpip": round(vpip, 3), "occasions": len(occ),
                                                       "side": "loose" if vpip >= float(m.get("high", 0.45)) else "tight"})]
    return []


def _sizing_observations(m: dict, c: _Ctx) -> list[tuple[VillainEvent, bool, dict]]:
    """Ouvertures (BTN à 3, SB en HU, hors iso et hors tapis) et c-bets (hors tapis), dans l'ordre, avec « grosse »."""
    neutral = float(m.get("neutral_up_to_bb", 2.5))
    cbet_max = float(m.get("cbet_max_pct_pot", 0.5))
    obs: list[tuple[VillainEvent, bool, dict]] = []
    for e in c.get("open_raise"):
        d = e.detail
        if d.get("iso"):
            continue
        if (d["position"] == "BTN" and not d["heads_up"]) or (d["position"] == "SB" and d["heads_up"]):
            obs.append((e, d["size_bb"] > neutral, {"kind": "open", "size_bb": d["size_bb"], "neutral_up_to_bb": neutral}))
    for e in c.get("cbet"):
        d = e.detail
        if d.get("is_allin") or d.get("pct_pot") is None:
            continue
        obs.append((e, d["pct_pot"] > cbet_max, {"kind": "cbet", "pct_pot": d["pct_pot"], "max_pct_pot": cbet_max}))
    obs.sort(key=lambda t: (_hand_idx(t[0]), int(t[0].detail.get("ord", 0))))
    return obs


def _m_big_open_or_big_cbet(m: dict, c: _Ctx) -> list[_Firing]:
    obs = _sizing_observations(m, c)
    repeat = any(a[1] and b[1] for a, b in zip(obs, obs[1:]))
    return [_Firing(e.hand_id, e.street, {**d, "repeat": repeat}) for e, big, d in obs if big]


def _m_donk_big(m: dict, c: _Ctx) -> list[_Firing]:
    thr = float(m.get("threshold_pct_pot", 0.66))
    return [_Firing(e.hand_id, e.street, {"pct_pot": e.detail["pct_pot"], "is_allin": e.detail.get("is_allin", False)})
            for e in c.get("donk") if e.detail.get("pct_pot") is not None and e.detail["pct_pot"] >= thr]


def _m_station_call_down(m: dict, c: _Ctx) -> list[_Firing]:
    order_min = int(m.get("pair_order_min", 4))
    streets_min = int(m.get("streets_called_min", 2))
    out = []
    for e in c.get("call_down_showdown"):
        po = e.detail.get("pair_order")
        if e.detail.get("n_streets", 0) >= streets_min and (po is None or po >= order_min):
            out.append(_Firing(e.hand_id, e.street, {k: e.detail[k] for k in ("streets", "cls", "pair_order", "cards", "board")}))
    return out


def _m_non_value_bettor(m: dict, c: _Ctx) -> list[_Firing]:
    strong = tuple(m.get("strong_classes", STRONG_CLASSES))
    return [_Firing(e.hand_id, e.street, {k: e.detail[k] for k in ("cls", "cards", "board", "in_position")})
            for e in c.get("river_check_showdown") if e.detail.get("cls") in strong]


def _m_under_bluffer(m: dict, c: _Ctx) -> list[_Firing]:
    weak = tuple(m.get("no_showdown_value_classes", NO_PAIR_CLASSES))
    # la ligne check-call n'est pas « trois checks » (c'est la station) : aucun call postflop
    return [_Firing(e.hand_id, e.street, {k: e.detail[k] for k in ("cls", "cards", "board", "in_position")})
            for e in c.get("three_checks_showdown") if e.detail.get("cls") in weak and e.detail.get("no_calls", True)]


def _m_hu_vpip_low(m: dict, c: _Ctx) -> list[_Firing]:
    dmax = float(m.get("depth_bb_max", 15))
    occ = [e for e in c.get("preflop_entry")
           if e.detail["heads_up"] and e.detail["position"] == "SB" and e.detail["eff_bb"] < dmax]
    if len(occ) < int(m.get("min_occasions", 8)):
        return []
    vpip = sum(1 for e in occ if e.detail["vpip"]) / len(occ)
    if vpip < float(m.get("threshold", 0.75)):
        return [_Firing(occ[-1].hand_id, "preflop", {"vpip": round(vpip, 3), "occasions": len(occ), "depth_bb_max": dmax})]
    return []


def _aggressive_allins(c: _Ctx) -> list[VillainEvent]:
    return _chrono([e for e in c.get("open_shove") + c.get("three_bet") if e.detail.get("allin_aggressive")])


def _m_maniac(m: dict, c: _Ctx) -> list[_Firing]:
    out: list[_Firing] = []
    opp = [e for e in c.get("preflop_entry") if e.detail["facing"] in ("nothing", "limp")]
    shoves = c.get("open_shove")
    if len(opp) >= int(m.get("min_occasions", 5)) and shoves:
        rate = len(shoves) / len(opp)
        if rate >= float(m.get("threshold", 0.70)):
            out.append(_Firing(shoves[-1].hand_id, "preflop", {"kind": "shove_rate", "rate": round(rate, 3),
                                                                 "shoves": len(shoves), "occasions": len(opp)}))
    streak = int(m.get("streak", 3))
    allins = _aggressive_allins(c)
    allin_idx = {_hand_idx(e): e for e in allins}
    idxs = c.hand_idxs
    for i in range(len(idxs) - streak + 1):
        window = idxs[i:i + streak]
        if all(k in allin_idx for k in window):
            out.append(_Firing(allin_idx[window[-1]].hand_id, "preflop", {"kind": "streak", "hands": window}))
            break
    deep = float(m.get("shove_deep_bb", 20))
    for e in allins:
        if e.detail.get("eff_bb", 0) >= deep:
            out.append(_Firing(e.hand_id, "preflop", {"kind": "deep_shove", "eff_bb": e.detail["eff_bb"],
                                                       "event": e.event, "cards": e.detail.get("cards")}))
    return out


def _m_nit(m: dict, c: _Ctx) -> list[_Firing]:
    out: list[_Firing] = []
    lo, hi = _depth_range(m, (8, 10))
    occ = [e for e in c.get("preflop_entry") if e.detail.get("first_in") and lo <= e.detail["eff_bb"] <= (hi or lo)]
    if len(occ) >= int(m.get("min_occasions", 5)):
        idx = {_hand_idx(e) for e in occ}
        shoves = [e for e in c.get("open_shove") if _hand_idx(e) in idx]
        rate = len(shoves) / len(occ)
        if rate < float(m.get("threshold", 0.20)):
            out.append(_Firing(occ[-1].hand_id, "preflop", {"kind": "tight_shove", "rate": round(rate, 3),
                                                              "occasions": len(occ), "depth_bb": [lo, hi]}))
    limp_folds = [e for e in c.get("preflop_fold")
                  if e.detail["heads_up"] and e.detail["position"] == "SB" and e.detail.get("after_limp")]
    if len(limp_folds) >= int(m.get("limp_fold_min", 2)):
        out.append(_Firing(limp_folds[-1].hand_id, "preflop", {"kind": "limp_fold_hu", "count": len(limp_folds),
                                                                 "hand_ids": [e.hand_id for e in limp_folds]}))
    return out


def _m_bb_overfolder(m: dict, c: _Ctx) -> list[_Firing]:
    first = int(m.get("first_hands", 6))
    folds = [e for e in c.get("preflop_fold")
             if e.detail["position"] == "BB" and e.detail["facing"] == "raise" and _hand_idx(e) <= first]
    if len(folds) >= int(m.get("folds_min", 2)):
        return [_Firing(folds[-1].hand_id, "preflop", {"folds": len(folds), "first_hands": first,
                                                         "hand_ids": [e.hand_id for e in folds]})]
    return []


def _m_reg_profile(m: dict, c: _Ctx) -> list[_Firing]:
    """Profil reg composite : aucun critère violé, ≥ `min_criteria_met` critères positivement observés."""
    crit: dict[str, str] = {}
    detail: dict = {}
    # 1. zéro limp
    limps = c.get("sb_limp") + c.get("btn_open_limp")
    first_in = [e for e in c.get("preflop_entry") if e.detail.get("first_in")]
    detail["limps"], detail["first_in_occasions"] = len(limps), len(first_in)
    crit["zero_limp"] = "violated" if limps else ("met" if len(first_in) >= int(m.get("min_first_in", 3)) else "unobserved")
    # 2. ouvertures uniformes 2–2,5×
    lo, hi = m.get("open_size_bb", [2, 2.5])
    opens = [e.detail["size_bb"] for e in c.get("open_raise") if not e.detail.get("iso")]
    detail["open_sizes_bb"] = opens
    if not opens:
        crit["uniform_opens"] = "unobserved"
    elif all(lo - 1e-6 <= s <= hi + 1e-6 for s in opens):
        crit["uniform_opens"] = "met"
    else:
        crit["uniform_opens"] = "violated"
    # 3. open-shoves aux bonnes profondeurs
    smax = float(m.get("open_shove_depth_bb_max", 15))
    shoves = [e.detail["eff_bb"] for e in c.get("open_shove")]
    detail["open_shove_depths_bb"] = shoves
    crit["open_shoves"] = "unobserved" if not shoves else ("met" if all(s <= smax for s in shoves) else "violated")
    # 4. c-bets 33–50 %
    clo, chi = m.get("cbet_pct_pot", [0.30, 0.55])
    cbets = [e.detail["pct_pot"] for e in c.get("cbet") if not e.detail.get("is_allin") and e.detail.get("pct_pot") is not None]
    detail["cbet_pct_pot"] = cbets
    crit["cbet_size"] = "unobserved" if not cbets else ("met" if all(clo <= p <= chi for p in cbets) else "violated")
    # 5. push / call ≈ Nash ≤ 10 BB
    ndepth = float(m.get("nash_depth_bb_max", 10))
    nmin = float(m.get("nash_min_freq", 0.2))
    obs = [(e.event, e.detail.get("cls169"), e.detail.get("nash_freq"), e.detail.get("S", e.detail.get("eff_bb")))
           for e in c.get("open_shove") + c.get("call_shove")
           if e.detail.get("nash_freq") is not None and e.detail.get("S", e.detail.get("eff_bb", 99)) <= ndepth]
    detail["nash_observations"] = [{"event": ev, "cls": cl, "freq": f, "S": s} for ev, cl, f, s in obs]
    crit["nash"] = "unobserved" if not obs else ("met" if all(f >= nmin for _, _, f, _ in obs) else "violated")
    detail["criteria"] = crit
    met = sum(1 for v in crit.values() if v == "met")
    if any(v == "violated" for v in crit.values()) or met < int(m.get("min_criteria_met", 3)):
        return []
    last = max(c.hand_idxs) if c.hand_idxs else 0
    ref = next((e for e in reversed(_chrono(c.get("preflop_entry"))) if _hand_idx(e) <= last), None)
    return [_Firing(ref.hand_id if ref else "", "preflop", {**detail, "criteria_met": met})]


EVALUATORS: dict[str, Callable[[dict, _Ctx], list[_Firing]]] = {
    "btn_open_limp_deep": _m_btn_open_limp_deep,
    "sb_limp_short_often": _m_sb_limp_short_often,
    "sb_limp_only": _m_sb_limp_only,
    "btn_vpip_extreme": _m_btn_vpip_extreme,
    "big_open_or_big_cbet": _m_big_open_or_big_cbet,
    "donk_big": _m_donk_big,
    "station_call_down": _m_station_call_down,
    "non_value_bettor": _m_non_value_bettor,
    "under_bluffer": _m_under_bluffer,
    "hu_vpip_low": _m_hu_vpip_low,
    "maniac": _m_maniac,
    "nit": _m_nit,
    "bb_overfolder": _m_bb_overfolder,
    "reg_profile": _m_reg_profile,
}


# ----------------------------------------------------------------------------------------------------------------
# classification d'un joueur
# ----------------------------------------------------------------------------------------------------------------
def _confidence(label: str, raw_score: float, threshold: float, n_hands: int) -> float:
    if label == "unknown" or raw_score <= 0:
        return 0.0
    s = raw_score / (raw_score + threshold)
    h = 0.5 + 0.5 * min(1.0, n_hands / CONFIDENCE_HANDS_FULL)
    return round(s * h, 3)


def _memory_prior(memory: Optional[dict], cfg: dict) -> Optional[tuple[str, float]]:
    """(étiquette majoritaire, part) si la mémoire du pseudo est assez nette pour servir de prior."""
    if not memory:
        return None
    lab, share = memory.get("majority_label"), float(memory.get("majority_share") or 0)
    if lab in ("rec", "reg") and share >= float(cfg.get("memory_majority", 0.6)):
        return lab, share
    return None


def classify_player_events(events: list[VillainEvent], stake: float, n_hands: int, markers_cfg: Optional[dict] = None,
                           hand_idxs: Optional[list[int]] = None, memory: Optional[dict] = None,
                           player: Optional[str] = None) -> Label:
    """Étiquette d'un joueur à partir de ses observables (pure). `hand_idxs` = mains où il a été distribué
    (sinon : mains où il a un événement) ; `memory` = `recall()` du pseudo, prior seulement si l'étiquette reste unknown."""
    cfg = markers_cfg or load_markers_cfg()
    thr = cfg.get("label_threshold", {})
    thr_rec, thr_reg = float(thr.get("rec", 1)), float(thr.get("reg", 3))
    ctx = _Ctx(events, hand_idxs)
    name = player or (events[0].player if events else "")

    evidence: list[dict] = []
    fired: list[tuple[dict, list[_Firing]]] = []
    for m in cfg.get("markers", []):
        fn = EVALUATORS.get(m["id"])
        if fn is None or m.get("label") == "reg":
            continue
        occ = fn(m, ctx)
        if occ:
            fired.append((m, occ))
    rec_fired = any(m.get("label") == "rec" and float(m.get("weight", 0)) > 0 for m, _ in fired)
    min_hands_reg = int(cfg.get("reg_requires_min_hands", 10))
    if not rec_fired and n_hands >= min_hands_reg:
        for m in cfg.get("markers", []):
            fn = EVALUATORS.get(m["id"])
            if fn is None or m.get("label") != "reg" or n_hands < int(m.get("min_hands", min_hands_reg)):
                continue
            occ = fn(m, ctx)
            if occ:
                fired.append((m, occ))

    score = {"rec": 0.0, "reg": 0.0}
    raw = {"rec": 0.0, "reg": 0.0}
    sublabels: list[tuple[float, int, str]] = []
    for order, (m, occ) in enumerate(fired):
        w = float(m.get("weight", 0))
        lab = m.get("label")
        if lab in score:
            score[lab] += w
            raw[lab] += w * len(occ)
        sub = m.get("sublabel")
        if sub and m.get("repeat_sublabel") and any(f.detail.get("repeat") for f in occ):
            sub = m["repeat_sublabel"]
        if sub:
            sublabels.append((-w, order, sub))
        for f in occ:
            evidence.append({"marker": m["id"], "hand_id": f.hand_id, "street": f.street, "detail": f.detail,
                             "label": lab, "weight": w, "sublabel": sub})

    if score["rec"] >= thr_rec:
        label = "rec"
    elif score["reg"] >= thr_reg and not rec_fired and n_hands >= min_hands_reg:
        label = "reg"
    else:
        label = "unknown"
    subs: list[str] = []
    for _, _, s in sorted(sublabels):
        if s not in subs:
            subs.append(s)

    confidence = _confidence(label, raw.get(label, 0.0), thr_rec if label == "rec" else thr_reg, n_hands)
    effective = label
    used_memory = None
    if label == "unknown":
        prior = _memory_prior(memory, cfg)
        if prior:
            effective = prior[0]
            used_memory = {"label": prior[0], "share": prior[1], "tournaments": memory.get("tournaments"),
                           "hands": memory.get("hands")}
            evidence.append({"marker": "memory", "hand_id": "", "street": None, "label": prior[0], "weight": 0,
                             "sublabel": None, "detail": used_memory})
            confidence = round(0.5 * prior[1], 3)
        elif stake is not None and float(stake) < float(cfg.get("unknown_is_rec_below_stake", 10)):
            effective = "rec"
    return Label(player=name, label=label, sublabels=subs, confidence=confidence, score_rec=score["rec"],
                 score_reg=score["reg"], evidence=evidence, hands=n_hands, effective_label=effective,
                 stake=stake, memory=used_memory)


# ----------------------------------------------------------------------------------------------------------------
# classification d'une partie
# ----------------------------------------------------------------------------------------------------------------
def classify_tournament(hands: list[Hand], stake: float, markers_cfg: Optional[dict] = None,
                        memory: Optional[dict] = None) -> dict[str, Label]:
    """Une étiquette par adversaire (jamais le héros) pour les mains d'une partie. `memory` = {pseudo: recall()}."""
    cfg = markers_cfg or load_markers_cfg()
    events = extract_villain_events(hands)
    by_player = events_by_player(events)
    hand_idxs: dict[str, list[int]] = {}
    for h in hands:
        for p in h.players:
            if p.name != h.hero:
                hand_idxs.setdefault(p.name, []).append(h.idx)
    out: dict[str, Label] = {}
    for player, idxs in hand_idxs.items():
        out[player] = classify_player_events(by_player.get(player, []), stake, len(idxs), cfg, hand_idxs=idxs,
                                             memory=(memory or {}).get(player), player=player)
    return out


# ----------------------------------------------------------------------------------------------------------------
# explication en français (gabarits)
# ----------------------------------------------------------------------------------------------------------------
def _short_hand(hand_id: str) -> str:
    parts = hand_id.split("-")
    return f"main #…-{parts[1]}" if len(parts) == 3 else (f"main #{hand_id}" if hand_id else "")


def _pct(x: Optional[float]) -> str:
    return "?" if x is None else f"{round(100 * x):d} %"


def _summary_fr(ev: dict) -> str:
    d = ev.get("detail", {})
    m = ev["marker"]
    h = _short_hand(ev.get("hand_id", ""))
    if m == "btn_open_limp_deep":
        return f"open-limp au bouton à {d.get('eff_bb')} BB, {h}"
    if m == "sb_limp_short_often":
        return f"{d.get('limps')} limps SB sur {d.get('occasions')} à ≤ 12 BB, {h}"
    if m == "sb_limp_only":
        return f"{d.get('limps')} limps SB sur {d.get('entries')}, aucune ouverture par relance, {h}"
    if m == "btn_vpip_extreme":
        return f"VPIP bouton {_pct(d.get('vpip'))} sur {d.get('occasions')} occasions à 20–25 BB"
    if m == "big_open_or_big_cbet":
        if d.get("kind") == "open":
            return f"ouverture {d.get('size_bb')} BB, {h}"
        return f"c-bet {_pct(d.get('pct_pot'))} du pot, {h}"
    if m == "donk_big":
        return f"donk {_pct(d.get('pct_pot'))} du pot, {h}"
    if m == "station_call_down":
        return f"call sur {len(d.get('streets', []))} rues avec {d.get('cards')} ({d.get('cls')}), {h}"
    if m == "non_value_bettor":
        return f"check river avec {d.get('cards')} ({d.get('cls')}), {h}"
    if m == "under_bluffer":
        return f"trois checks avec {d.get('cards')} sans paire, {h}"
    if m == "hu_vpip_low":
        return f"VPIP HU {_pct(d.get('vpip'))} sur {d.get('occasions')} occasions sous 15 BB"
    if m == "maniac":
        k = d.get("kind")
        if k == "shove_rate":
            return f"tapis {d.get('shoves')} fois sur {d.get('occasions')}"
        if k == "streak":
            return f"3 tapis de suite (mains {', '.join(str(x) for x in d.get('hands', []))})"
        return f"tapis à {d.get('eff_bb')} BB, {h}"
    if m == "nit":
        if d.get("kind") == "tight_shove":
            return f"tapis {_pct(d.get('rate'))} sur {d.get('occasions')} occasions à 8–10 BB"
        return f"limp/fold HU {d.get('count')} fois, {h}"
    if m == "bb_overfolder":
        return f"{d.get('folds')} folds de BB face à une relance dans les {d.get('first_hands')} premières mains"
    if m == "reg_profile":
        c = d.get("criteria", {})
        bits = []
        if c.get("zero_limp") == "met":
            bits.append(f"zéro limp sur {d.get('first_in_occasions')} occasions")
        if c.get("uniform_opens") == "met":
            sizes = sorted({s for s in d.get("open_sizes_bb", [])})
            bits.append("ouvertures " + "–".join(f"{s:g}" for s in (sizes[0], sizes[-1])) + " BB" if len(sizes) > 1
                        else f"ouvertures {sizes[0]:g} BB")
        if c.get("open_shoves") == "met":
            bits.append(f"open-shoves à {min(d.get('open_shove_depths_bb'))}–{max(d.get('open_shove_depths_bb'))} BB")
        if c.get("cbet_size") == "met":
            bits.append("c-bets " + "/".join(_pct(p) for p in d.get("cbet_pct_pot", [])[:3]) + " du pot")
        if c.get("nash") == "met":
            bits.append(f"push/call ≈ Nash ({len(d.get('nash_observations', []))} obs.)")
        return ", ".join(bits)
    if m == "memory":
        return f"mémoire : {LABEL_FR.get(d.get('label'), '')} dans {_pct(d.get('share'))} de {d.get('tournaments')} parties"
    return m


def explain_label_fr(label: Label) -> str:
    """« récréatif (limpeur : 4 limps SB sur 4, main #…-13) » — court, pour les gabarits."""
    head = LABEL_FR.get(label.label, label.label)
    if label.label == "unknown":
        txt = f"{head} ({label.hands} main{'s' if label.hands > 1 else ''} sans marqueur)"
        if label.memory:
            txt += f" — {_summary_fr(label.evidence[-1])}, traité en {LABEL_FR[label.effective_label]}"
        elif label.effective_label == "rec":
            txt += " — traité en récréatif sous 10 €"
        return txt
    parts: list[str] = []
    seen: set[str] = set()
    for ev in label.evidence:
        key = ev.get("sublabel") or ev["marker"]
        if key in seen:
            continue
        seen.add(key)
        name = SUBLABEL_FR.get(key, key.replace("_", " "))
        parts.append(f"{name} : {_summary_fr(ev)}")
    body = " ; ".join(parts)
    return f"{head} ({body})" if body else head
