"""Paliers de montée (7.5) : lecture de `config/ladder.yaml`, palier courant / prochain palier, statut de chaque critère
(fait / reste), règles de descente et de remontée, avertissement « CEV à N tables inférieur de X à 2 tables (n = …) ».

Fonctions pures : aucun accès à la base. L'orchestrateur fournit les chiffres :
- `stats_by_stake` : {cave: {"games": n, "cev_corrected": x, "r1_violations": k}} — fenêtre courante à chaque cave
  (le pipeline d'adaptation remet la fenêtre à zéro au changement de limite, V12) ; `cev` est accepté à défaut de
  `cev_corrected` (signalé dans le critère) ;
- `stats_by_tables` : {nombre de tables: {"games": n, "cev": x}} pour la cave jouée (clés 2, 3, 4 ou "3-4").
"""
from __future__ import annotations

import math
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

from core import CONFIG_DIR


@lru_cache(maxsize=2)
def load_ladder(path: Optional[str] = None) -> dict:
    p = Path(path) if path else CONFIG_DIR / "ladder.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def steps(cfg: Optional[dict] = None) -> list[dict]:
    return sorted((cfg or load_ladder())["steps"], key=lambda s: int(s["id"]))


def _num(x) -> float:
    return float(str(x).replace(",", "."))


def _lookup(d: Optional[dict], key: float) -> dict:
    """Entrée d'un dict indexé par cave (clés int / float / str équivalentes)."""
    if not d:
        return {}
    for k, v in d.items():
        try:
            if abs(_num(k) - float(key)) < 1e-9:
                return dict(v or {})
        except (TypeError, ValueError):
            continue
    return {}


def step_label(st: dict) -> str:
    t = st.get("tables")
    tmin = st.get("tables_min")
    tables = f"{tmin} puis {t} tables" if tmin and tmin != t else f"{t} tables"
    return f"{st['stake']:g} € à {tables}"


# ----------------------------------------------------------------------------------------------------------------
# position sur l'échelle
# ----------------------------------------------------------------------------------------------------------------
def step_for(stake_played: float, tables_played: Optional[int] = None, cfg: Optional[dict] = None) -> tuple[Optional[dict], str]:
    """(palier, mode) pour une cave jouée : mode `palier` si la cave est celle d'un palier (le palier dont le nombre de
    tables est le plus grand ≤ `tables_played`), `descente` si la cave est la limite de repli d'un palier, `hors` sinon."""
    sts = steps(cfg)
    same = [s for s in sts if abs(_num(s["stake"]) - float(stake_played)) < 1e-9]
    if same:
        if tables_played is None:
            return same[0], "palier"
        fitting = [s for s in same if int(s.get("tables_min", s["tables"])) <= int(tables_played)]
        return (max(fitting, key=lambda s: int(s.get("tables_min", s["tables"]))) if fitting else same[0]), "palier"
    down = [s for s in sts if s.get("move_down") and abs(_num(s["move_down"]["stake"]) - float(stake_played)) < 1e-9]
    if down:
        return down[0], "descente"
    return None, "hors"


def next_step(st: Optional[dict], cfg: Optional[dict] = None) -> Optional[dict]:
    sts = steps(cfg)
    if st is None:
        return sts[0] if sts else None
    ids = [int(s["id"]) for s in sts]
    i = ids.index(int(st["id"]))
    return sts[i + 1] if i + 1 < len(sts) else None


# ----------------------------------------------------------------------------------------------------------------
# critères
# ----------------------------------------------------------------------------------------------------------------
def _criterion(cid: str, label: str, required, value, done: bool, remaining, unit: str, **extra) -> dict:
    d = {"id": cid, "label": label, "required": required, "value": value, "done": bool(done),
         "remaining": remaining, "unit": unit}
    d.update(extra)
    return d


def evaluate_criteria(st: dict, nxt: Optional[dict], bankroll_eur: float, stats: dict, sigma: float = 430.0,
                      today: Optional[date] = None) -> list[dict]:
    """Critères pour passer du palier `st` au palier `nxt` : parties, CEV corrigé ≥ seuil (avec fourchette 95 %),
    infractions R1, bankroll requise par le prochain palier. Chaque critère porte `done` et `remaining`."""
    out: list[dict] = []
    crit = st.get("criterion") or {}
    games = int(stats.get("games", 0) or 0)
    cev_key = "cev_corrected" if stats.get("cev_corrected") is not None else ("cev" if stats.get("cev") is not None else None)
    cev = float(stats[cev_key]) if cev_key else None
    half = 1.96 * sigma / math.sqrt(games) if games > 0 else None
    if "games" in crit:
        need = int(crit["games"])
        out.append(_criterion("games", f"{need} parties à {st['stake']:g} €", need, games, games >= need,
                              max(0, need - games), "parties"))
    if "cev_corrected_min" in crit:
        thr = float(crit["cev_corrected_min"])
        done = cev is not None and cev >= thr and games >= int(crit.get("games", 0))
        out.append(_criterion(
            "cev_corrected", f"CEV corrigé ≥ {thr:+.0f}", thr, cev, done,
            None if cev is None else max(0.0, round(thr - cev, 1)), "jetons/partie",
            ci_half_width=None if half is None else round(half, 1),
            ci_95=None if (half is None or cev is None) else [round(cev - half, 1), round(cev + half, 1)],
            n=games, corrected=(cev_key == "cev_corrected"),
            note="" if cev_key != "cev" else "CEV brut fourni (corrigé des cartes absent)"))
    if "r1_violations_max" in crit:
        mx = int(crit["r1_violations_max"])
        v = stats.get("r1_violations")
        v = int(v) if v is not None else None
        out.append(_criterion("r1_violations", f"infractions au garde-fou R1 ≤ {mx}", mx, v,
                              v is not None and v <= mx, None if v is None else max(0, v - mx), "infractions"))
    if nxt and nxt.get("bankroll_required_eur") is not None:
        need = float(nxt["bankroll_required_eur"])
        out.append(_criterion("bankroll", f"bankroll ≥ {need:.0f} € pour {step_label(nxt)}", need, float(bankroll_eur),
                              bankroll_eur >= need, max(0.0, round(need - bankroll_eur, 2)), "€"))
    if st.get("target_date"):
        td = st["target_date"] if isinstance(st["target_date"], date) else date.fromisoformat(str(st["target_date"]))
        d = (td - (today or date.today())).days
        out.append(_criterion("target_date", f"visé pour le {td.strftime('%d/%m/%Y')}", td.isoformat(),
                              (today or date.today()).isoformat(), d >= 0, max(0, d), "jours", informative=True))
    return out


def move_down_status(st: Optional[dict], mode: str, bankroll_eur: float) -> Optional[dict]:
    """Règle de descente du palier : seuil, limite de repli, remontée ; `action` = « descendre à 1 € » /
    « remonter à 2 € » / None selon la bankroll et la limite jouée."""
    if not st or not st.get("move_down"):
        return None
    md = st["move_down"]
    below = float(md["below_eur"])
    until = float(md.get("until_eur", below))
    down_stake = _num(md["stake"])
    action = None
    if mode == "palier" and bankroll_eur < below:
        action = f"descendre à {down_stake:g} €"
    elif mode == "descente":
        action = f"remonter à {st['stake']:g} €" if bankroll_eur >= until else f"rester à {down_stake:g} € jusqu'à {until:.0f} €"
    return {"stake": down_stake, "below_eur": below, "until_eur": until, "action": action,
            "text": f"retour à {down_stake:g} € sous {below:.0f} €" + (f" jusqu'à {until:.0f} €" if until != below else "")}


# ----------------------------------------------------------------------------------------------------------------
# avertissement multi-tables
# ----------------------------------------------------------------------------------------------------------------
def _tables_key_value(k) -> Optional[int]:
    s = str(k).replace("–", "-").replace("—", "-").strip()
    try:
        return int(_num(s))
    except ValueError:
        parts = s.split("-")
        try:
            return int(parts[0])
        except ValueError:
            return None


def tables_warnings(stats_by_tables: Optional[dict], reference_tables: int = 2, min_games: int = 5,
                    stake: Optional[float] = None) -> list[dict]:
    """« CEV à N tables inférieur de X à 2 tables (n = …) » pour chaque N > référence dont le CEV est plus bas
    (bilan 9 : 2 tables +35 sur 26 parties ; 3–4 tables −92 sur 7)."""
    if not stats_by_tables:
        return []
    ref = None
    for k, v in stats_by_tables.items():
        if _tables_key_value(k) == int(reference_tables) and v and v.get("cev") is not None:
            ref = v
    if ref is None:
        return []
    out = []
    for k, v in stats_by_tables.items():
        n_tab = _tables_key_value(k)
        if n_tab is None or n_tab <= int(reference_tables) or not v or v.get("cev") is None:
            continue
        n = int(v.get("games", 0) or 0)
        if n < min_games:
            continue
        gap = float(ref["cev"]) - float(v["cev"])
        if gap <= 0:
            continue
        label = str(k).replace("-", "–")
        text = f"CEV à {label} tables inférieur de {gap:.0f} à {int(reference_tables)} tables (n = {n})"
        out.append({"tables": label, "games": n, "cev": float(v["cev"]), "reference_cev": float(ref["cev"]),
                    "reference_games": int(ref.get("games", 0) or 0), "gap": round(gap, 1), "stake": stake, "text": text})
    return out


# ----------------------------------------------------------------------------------------------------------------
# palier courant
# ----------------------------------------------------------------------------------------------------------------
def current_step(bankroll_eur: float, stake_played: float, stats_by_stake: Optional[dict] = None,
                 tables_played: Optional[int] = None, stats_by_tables: Optional[dict] = None,
                 cfg: Optional[dict] = None, today: Optional[date] = None) -> dict:
    """Palier courant, prochain palier, critères avec statut, règle de descente, avertissement multi-tables."""
    c = cfg or load_ladder()
    sigma = float(c.get("cev_sigma_default", 430))
    st, mode = step_for(stake_played, tables_played, c)
    nxt = next_step(st, c)
    stats = _lookup(stats_by_stake, _num(st["stake"])) if st else _lookup(stats_by_stake, stake_played)
    criteria = evaluate_criteria(st, nxt, bankroll_eur, stats, sigma, today) if st else []
    if st is None and nxt is not None:          # cave hors échelle : seule la bankroll du premier palier compte
        criteria = evaluate_criteria({"id": 0, "stake": stake_played, "tables": tables_played or 1, "criterion": {}},
                                     nxt, bankroll_eur, {}, sigma, today)
    blocking = [k for k in criteria if not k.get("informative")]
    ready = mode == "palier" and bool(blocking) and all(k["done"] for k in blocking)
    md = move_down_status(st, mode, bankroll_eur)
    warns = tables_warnings(stats_by_tables, int(c.get("reference_tables", 2)), int(c.get("tables_warning_min_games", 5)),
                            stake_played)
    if tables_played is not None and st is not None and int(tables_played) > int(st["tables"]):
        warns.append({"tables": str(tables_played), "text": f"{tables_played} tables jouées : le palier {st['id']} prévoit "
                                                             f"{st['tables']} tables au plus", "kind": "tables_over_step"})
    return {
        "bankroll_eur": float(bankroll_eur),
        "stake_played": float(stake_played),
        "tables_played": tables_played,
        "mode": mode,                                   # palier / descente / hors
        "current": _public(st, mode),
        "next": _public(nxt, "suivant"),
        "criteria": criteria,
        "ready_for_next": ready,
        "move_down": md,
        "warnings": warns,
        "stats_used": stats,
        "sigma": sigma,
    }


def _public(st: Optional[dict], status: str) -> Optional[dict]:
    if st is None:
        return None
    d = {"id": int(st["id"]), "stake": _num(st["stake"]), "tables": int(st["tables"]), "label": step_label(st),
         "status": status, "criterion": dict(st.get("criterion") or {}),
         "bankroll_required_eur": st.get("bankroll_required_eur"), "move_down": dict(st.get("move_down") or {}),
         "target_date": str(st["target_date"]) if st.get("target_date") else None}
    if st.get("tables_min"):
        d["tables_min"] = int(st["tables_min"])
    return d


# ----------------------------------------------------------------------------------------------------------------
# rapport pour l'API
# ----------------------------------------------------------------------------------------------------------------
def progress_report(bankroll_eur: float, stake_played: float, stats_by_stake: Optional[dict] = None,
                    tables_played: Optional[int] = None, stats_by_tables: Optional[dict] = None,
                    cfg: Optional[dict] = None, today: Optional[date] = None) -> dict:
    """Dict prêt pour l'API : palier courant / suivant, critères (fait / reste), descente, avertissements, échelle
    complète avec le statut de chaque palier, repères de variance, paramètres du simulateur, phrases prêtes à afficher."""
    from core.ladder.variance import ci_half_width, landmarks

    c = cfg or load_ladder()
    cur = current_step(bankroll_eur, stake_played, stats_by_stake, tables_played, stats_by_tables, c, today)
    cur_id = cur["current"]["id"] if cur["current"] else 0
    ladder = []
    for s in steps(c):
        sid = int(s["id"])
        status = "fait" if sid < cur_id else ("courant" if sid == cur_id else ("suivant" if sid == cur_id + 1 else "à venir"))
        if sid == cur_id and cur["mode"] == "descente":
            status = "descente"
        ladder.append(_public(s, status))
    games = int(cur["stats_used"].get("games", 0) or 0)
    texts = _texts(cur)
    return {
        "config": {"version": c.get("version"), "date": str(c.get("date")), "source": c.get("source")},
        **cur,
        "ladder": ladder,
        "variance": {"sigma": cur["sigma"], "games": games,
                     "ci_half_width": round(ci_half_width(games, cur["sigma"]), 1) if games else None,
                     "landmarks": landmarks(cur["sigma"])},
        "simulator_defaults": dict(c.get("simulator") or {}),
        "texts": texts,
    }


def _texts(cur: dict) -> list[str]:
    out = []
    st, nxt = cur["current"], cur["next"]
    if st is None:
        out.append(f"Cave {cur['stake_played']:g} € hors de l'échelle ; premier palier : {nxt['label'] if nxt else '—'}.")
    elif cur["mode"] == "descente":
        md = cur["move_down"]
        out.append(f"Palier {st['id']} ({st['label']}) en descente : {md['action']} (bankroll {cur['bankroll_eur']:.0f} €).")
    else:
        out.append(f"Palier {st['id']} : {st['label']} (bankroll {cur['bankroll_eur']:.0f} €).")
    for k in cur["criteria"]:
        if k["id"] == "games":
            out.append(f"Parties : {k['value']} / {k['required']}" + (" — fait." if k["done"] else f" — reste {k['remaining']}."))
        elif k["id"] == "cev_corrected":
            if k["value"] is None:
                out.append(f"CEV corrigé : aucune partie dans la fenêtre (seuil {k['required']:+.0f}).")
            else:
                ci = f" (fourchette 95 % ±{k['ci_half_width']}, n = {k['n']})" if k.get("ci_half_width") is not None else ""
                out.append(f"CEV corrigé {k['value']:+.0f}{ci} pour un seuil de {k['required']:+.0f}"
                           + (" — fait." if k["done"] else f" — reste {k['remaining']:+.0f}."))
        elif k["id"] == "r1_violations":
            out.append("Infractions R1 : " + ("non fournies." if k["value"] is None else
                                              f"{k['value']} (maximum {k['required']})" + (" — fait." if k["done"] else " — à corriger.")))
        elif k["id"] == "bankroll":
            out.append(f"Bankroll {k['value']:.0f} € / {k['required']:.0f} €" + (" — fait." if k["done"] else f" — reste {k['remaining']:.0f} €."))
        elif k["id"] == "target_date":
            out.append(f"Objectif daté : {k['label']} ({k['remaining']} jours).")
    if cur["move_down"] and cur["move_down"].get("action") and cur["mode"] != "descente":
        out.append(f"Règle de descente active : {cur['move_down']['action']}.")
    for w in cur["warnings"]:
        out.append(w["text"] + ".")
    if nxt and cur["ready_for_next"]:
        out.append(f"Tous les critères sont remplis : prochain palier {nxt['label']}.")
    return out
