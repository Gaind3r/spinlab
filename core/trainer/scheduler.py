"""Séances d'entraînement (§7.4) : sélection entrelacée (jamais plus de `max_same_node_run` items consécutifs du même
nœud ni de la même catégorie quand c'est possible), priorité au thème de la semaine (≈ 40 % des items), mélange
révisions dues / nouveaux, lots du mode pression, déblocage des niveaux du cursus (§3.9, `knowledge/curriculum.yaml`).
"""
from __future__ import annotations

import random
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Sequence

import yaml

try:
    from core import KNOWLEDGE_DIR
except Exception:  # pragma: no cover
    KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "knowledge"

CURRICULUM_PATH = KNOWLEDGE_DIR / "curriculum.yaml"

THEME_SHARE = 0.40          # ≈ 40 % des items sur le thème de la semaine
NEW_SHARE = 0.30            # part visée de nouveaux items parmi le reste (le reste = révisions dues)
PRESSURE_SECONDS = 8        # 8 s par spot en mode pression
PRESSURE_MIN, PRESSURE_MAX = 2, 4


# ----------------------------------------------------------------------------------------------------------------
# accès génériques (items = TrainingItem, dicts ou lignes SQLite)
# ----------------------------------------------------------------------------------------------------------------
def _get(obj: Any, key: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    try:
        return obj[key]
    except Exception:
        pass
    return getattr(obj, key, default)


def node_of(item) -> str:
    return str(_get(item, "node_key", "") or "")


def category_of(item) -> str:
    return str(_get(item, "category", "") or "")


def _question(item) -> dict:
    q = _get(item, "question", None)
    if isinstance(q, dict):
        return q
    import json
    raw = _get(item, "question_json", None)
    try:
        return json.loads(raw) if raw else {}
    except Exception:
        return {}


def series_of(item) -> Optional[str]:
    s = _question(item).get("series")
    return s.get("id") if isinstance(s, dict) else None


def matches_theme(item, theme: Optional[str]) -> bool:
    """Le thème (texte libre : catégorie, famille de fuite, morceau de clé de nœud, mot-clé) est cherché, sans casse,
    dans la catégorie, la clé de nœud, la famille de fuite, le type de drill et les étiquettes de l'item."""
    if not theme:
        return False
    t = theme.strip().lower()
    q = _question(item)
    hay = [category_of(item), node_of(item), str(q.get("leak_family") or ""), str(q.get("kind") or ""),
           str(q.get("position") or ""), str(q.get("street") or "")] + [str(x) for x in (q.get("tags") or [])]
    return any(t in h.lower() for h in hay if h)


# ----------------------------------------------------------------------------------------------------------------
# entrelacement
# ----------------------------------------------------------------------------------------------------------------
def _trailing_run(seq: list, value, key: Callable) -> int:
    n = 0
    for it in reversed(seq):
        if key(it) == value:
            n += 1
        else:
            break
    return n


def _units(items: Sequence) -> list[list]:
    """Regroupe les items d'une même série de transition (ils restent consécutifs et dans l'ordre)."""
    groups: dict[str, list] = {}
    order: list[list] = []
    for it in items:
        sid = series_of(it)
        if sid:
            if sid not in groups:
                groups[sid] = []
                order.append(groups[sid])
            groups[sid].append(it)
        else:
            order.append([it])
    for g in groups.values():
        g.sort(key=lambda it: (_question(it).get("series") or {}).get("step", 0))
    return order


def _unit_ok(out: list, unit: list, key: Callable, max_run: int) -> bool:
    trial = list(out)
    for it in unit:
        if _trailing_run(trial, key(it), key) >= max_run:
            return False
        trial.append(it)
    return True


def _greedy(units: list, max_run: int, rng: random.Random, key: Callable, secondary: Callable) -> list:
    units = list(units)
    rng.shuffle(units)
    out: list = []
    while units:
        node_counts = Counter(key(it) for u in units for it in u)
        cat_counts = Counter(secondary(it) for u in units for it in u)
        last_key = key(out[-1]) if out else None
        last_cat = secondary(out[-1]) if out else None
        admissible = [u for u in units if _unit_ok(out, u, key, max_run)]
        pool = admissible or units                                  # insatisfiable : on relâche (documenté)
        soft = [u for u in pool if _unit_ok(out, u, secondary, max_run)]
        pool = soft or pool
        # on évite de répéter le dernier nœud / la dernière catégorie, puis on sert ce qui reste le plus fourni
        pool.sort(key=lambda u: (key(u[0]) == last_key, secondary(u[0]) == last_cat,
                                 -(node_counts[key(u[0])] + cat_counts[secondary(u[0])])))
        pick = pool[0]
        out.extend(pick)
        units.pop(next(i for i, u in enumerate(units) if u is pick))
    return out


def _violations(seq: list, max_run: int, key: Callable) -> int:
    return sum(max(0, run - max_run) for run in _runs(seq, key))


def _runs(seq: list, key: Callable) -> list[int]:
    runs: list[int] = []
    prev = object()
    for it in seq:
        k = key(it)
        if k == prev:
            runs[-1] += 1
        else:
            runs.append(1)
            prev = k
    return runs


def _score(seq: list, max_run: int, key: Callable, secondary: Callable) -> int:
    return 10 * _violations(seq, max_run, key) + _violations(seq, max_run, secondary)


def _repair(seq: list, max_run: int, key: Callable, secondary: Callable, max_passes: int = 50) -> list:
    """Échanges locaux : tant qu'une série dépasse `max_run`, on échange l'item fautif avec un autre item (hors séries
    de transition) si cela réduit le nombre de dépassements."""
    seq = list(seq)
    locked = {i for i, it in enumerate(seq) if series_of(it)}
    n = len(seq)
    for _ in range(max_passes):
        score = _score(seq, max_run, key, secondary)
        if score == 0:
            break
        improved = False
        for i in range(n):
            if i in locked:
                continue
            run_k = _trailing_run(seq[:i + 1], key(seq[i]), key)
            run_c = _trailing_run(seq[:i + 1], secondary(seq[i]), secondary)
            if run_k <= max_run and run_c <= max_run:
                continue
            for j in range(n):
                if j == i or j in locked or (key(seq[j]) == key(seq[i]) and secondary(seq[j]) == secondary(seq[i])):
                    continue
                seq[i], seq[j] = seq[j], seq[i]
                if _score(seq, max_run, key, secondary) < score:
                    improved = True
                    break
                seq[i], seq[j] = seq[j], seq[i]
            if improved:
                break
        if not improved:
            break
    return seq


def interleave(items: Sequence, max_run: int = 3, seed: Optional[int] = None,
               key: Callable = node_of, secondary: Callable = category_of, tries: int = 6) -> list:
    """Ordonne les items pour qu'il n'y ait jamais plus de `max_run` items consécutifs du même nœud (contrainte dure
    quand elle est satisfiable) ni de la même catégorie (contrainte douce). Glouton : parmi les candidats admissibles,
    on évite de répéter le dernier nœud et la dernière catégorie puis on sert les plus fournis ; `tries` mélanges
    reproductibles (dérivés de `seed`), réparation par échanges locaux, et on garde l'ordre avec le moins de
    dépassements (nœud compté 10 ×)."""
    units = _units(items)
    base = random.Random(seed)
    best, best_score = None, None
    for _ in range(max(1, tries)):
        out = _greedy(units, max_run, random.Random(base.random()), key, secondary)
        score = _score(out, max_run, key, secondary)
        if score:
            out = _repair(out, max_run, key, secondary)
            score = _score(out, max_run, key, secondary)
        if best is None or score < best_score:
            best, best_score = out, score
        if score == 0:
            break
    return best


def max_run(items: Sequence, key: Callable = node_of) -> int:
    best = cur = 0
    prev = object()
    for it in items:
        k = key(it)
        cur = cur + 1 if k == prev else 1
        prev = k
        best = max(best, cur)
    return best


# ----------------------------------------------------------------------------------------------------------------
# séance
# ----------------------------------------------------------------------------------------------------------------
def build_session(items_due: Sequence, items_new: Sequence, n: int = 30, max_same_node_run: int = 3,
                  theme: Optional[str] = None, seed: Optional[int] = None, theme_share: float = THEME_SHARE,
                  new_share: float = NEW_SHARE) -> list:
    """Compose une séance de `n` items (15 min ≈ 30 décisions) : ≈ `theme_share` sur le thème (révisions dues d'abord,
    puis nouveaux), le reste en mélange révisions dues (par échéance) / nouveaux (`new_share`), puis entrelacement.
    Si une source manque, l'autre complète. Les séries de transition restent groupées et comptent pour leur taille."""
    rng = random.Random(seed)
    due = sorted(items_due, key=lambda it: str(_get(it, "due_at", "") or ""))
    new = list(items_new)
    rng.shuffle(new)
    chosen: list = []
    seen: set = set()

    def take(pool: list, k: int) -> int:
        taken = 0
        for it in pool:
            if taken >= k:
                break
            ident = id(it) if _get(it, "id", None) is None else ("id", _get(it, "id"))
            if ident in seen:
                continue
            sid = series_of(it)
            group = [x for x in pool if sid and series_of(x) == sid] or [it]
            for x in group:
                idx = id(x) if _get(x, "id", None) is None else ("id", _get(x, "id"))
                if idx not in seen:
                    seen.add(idx)
                    chosen.append(x)
                    taken += 1
        return taken

    n_theme = int(round(theme_share * n)) if theme else 0
    if n_theme:
        got = take([it for it in due if matches_theme(it, theme)], n_theme)
        if got < n_theme:
            take([it for it in new if matches_theme(it, theme)], n_theme - got)
    rest = max(0, n - len(chosen))
    n_new = int(round(new_share * rest))
    off_new = [it for it in new if not matches_theme(it, theme)] if theme else new   # le reste : hors thème d'abord
    off_due = [it for it in due if not matches_theme(it, theme)] if theme else due
    got_new = take(off_new, n_new)
    got_due = take(off_due, rest - got_new)
    if got_new + got_due < rest:
        take(off_new, rest - got_new - got_due)
    if len(chosen) < n:                                    # pas assez d'items hors thème : on complète avec tout
        take(new, n - len(chosen))
    if len(chosen) < n:
        take(due, n - len(chosen))
    return interleave(chosen, max_run=max_same_node_run, seed=seed)


# ----------------------------------------------------------------------------------------------------------------
# mode pression
# ----------------------------------------------------------------------------------------------------------------
def ev_at_stake(item) -> float:
    fn = getattr(item, "ev_at_stake", None)
    if callable(fn):
        return float(fn())
    import json
    table = _get(item, "ev_table", None)
    if table is None:
        raw = _get(item, "ev_table_json", None)
        table = json.loads(raw) if raw else []
    evs = [float(r["ev_bb"]) for r in table or [] if r.get("ev_bb") is not None]
    return round(max(evs) - min(evs), 3) if len(evs) >= 2 else 0.0


def pressure_batches(items: Sequence, size: int = 3, seconds_each: int = PRESSURE_SECONDS) -> list[dict]:
    """Lots du mode pression : 2–4 spots simultanés, 8 s chacun, « enjeu affiché » = EV en jeu (somme des écarts
    meilleure − pire option), « série à risque » = la série de bonnes réponses est perdue à la première erreur."""
    size = max(PRESSURE_MIN, min(PRESSURE_MAX, int(size)))
    items = list(items)
    batches: list[dict] = []
    i = 0
    while i < len(items):
        chunk = items[i:i + size]
        i += size
        if len(chunk) < PRESSURE_MIN and batches and len(batches[-1]["items"]) + len(chunk) <= PRESSURE_MAX:
            batches[-1]["items"].extend(chunk)
        elif len(chunk) < PRESSURE_MIN and batches:
            batches[-1]["items"].extend(chunk)        # dernier lot : on tolère 1 de plus que la cible
        else:
            batches.append({"items": chunk})
    for b in batches:
        stake = round(sum(ev_at_stake(it) for it in b["items"]), 2)
        b.update({"seconds_each": seconds_each, "seconds_total": seconds_each * len(b["items"]), "stake_bb": stake,
                  "stake_fr": f"enjeu : {stake:.1f} BB".replace(".", ","), "streak_at_risk": True,
                  "rule_fr": "série à risque : ta série de bonnes réponses est perdue à la première erreur"})
    return batches


# ----------------------------------------------------------------------------------------------------------------
# cursus et déblocage
# ----------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def load_curriculum(path: Optional[str] = None) -> dict:
    p = Path(path) if path else CURRICULUM_PATH
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _mean(xs: list[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def unlock_status(attempts_by_category: dict, curriculum: Optional[dict] = None, window: Optional[int] = None,
                  min_accuracy: Optional[float] = None, max_ev_lost: Optional[float] = None) -> dict:
    """Déblocage du cursus (§3.9) : un niveau est **validé** à ≥ 90 % de bonnes réponses et EV perdue moyenne < 0,2 BB
    sur ses 200 dernières questions (les séances étant entrelacées par `build_session`) ; il est **débloqué** quand tous
    ses prérequis sont validés (le niveau 1 l'est toujours). `attempts_by_category` : {catégorie: [tentatives]} avec
    `correct` et `ev_lost_bb` (dicts, lignes SQLite ou objets)."""
    cur = curriculum or load_curriculum()
    crit = cur.get("unlock", {})
    window = int(window or crit.get("window_questions", 200))
    min_acc = float(min_accuracy if min_accuracy is not None else crit.get("min_accuracy", 0.90))
    max_ev = float(max_ev_lost if max_ev_lost is not None else crit.get("max_ev_lost_bb", 0.20))
    status: dict[str, dict] = {}
    for lvl in cur.get("levels", []):
        key = lvl["key"]
        atts = list(attempts_by_category.get(key, []))[-window:]
        n = len(atts)
        acc = _mean([1.0 if _get(a, "correct") else 0.0 for a in atts])
        ev = _mean([float(_get(a, "ev_lost_bb", 0.0) or 0.0) for a in atts])
        passed = n >= window and acc is not None and acc >= min_acc and ev is not None and ev < max_ev
        missing = []
        if n < window:
            missing.append(f"{window - n} questions manquantes (sur {window})")
        if acc is not None and acc < min_acc:
            missing.append(f"bonnes réponses {acc:.0%} < {min_acc:.0%}")
        if ev is not None and ev >= max_ev:
            missing.append(f"EV perdue moyenne {ev:.2f} BB ≥ {max_ev:.2f} BB".replace(".", ","))
        status[key] = {"level": lvl.get("level"), "name": lvl.get("name"), "n": n, "window": window,
                       "accuracy": None if acc is None else round(acc, 4), "ev_lost_mean": None if ev is None else round(ev, 4),
                       "passed": bool(passed), "prerequisites": list(lvl.get("prerequisites", [])), "missing": missing}
    for key, st in status.items():
        prereqs = st["prerequisites"]
        st["unlocked"] = all(status.get(p, {}).get("passed", False) for p in prereqs)
        st["blocked_by"] = [p for p in prereqs if not status.get(p, {}).get("passed", False)]
        if st["unlocked"] and st["passed"]:
            st["status_fr"] = "validé"
        elif st["unlocked"]:
            st["status_fr"] = "en cours : " + " ; ".join(st["missing"]) if st["missing"] else "en cours"
        else:
            names = [status[p]["name"] or p for p in st["blocked_by"]]
            st["status_fr"] = "verrouillé (valider d'abord : " + ", ".join(names) + ")"
    return status


def current_level(status: dict) -> Optional[str]:
    """Premier niveau débloqué et non validé (celui à travailler)."""
    for key, st in sorted(status.items(), key=lambda kv: kv[1].get("level") or 0):
        if st.get("unlocked") and not st.get("passed"):
            return key
    return None
