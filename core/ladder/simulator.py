"""Simulateur de bankroll Monte Carlo (7.5, test V10) : trajectoires vectorisées numpy, graine fixée.

Modèle par partie (paramétrique) :
- P(victoire) = (500 + CEV) / 1500, bornée [0, 1] (6.2) ; P(2e) = P(3e) = (1 − P(victoire)) / 2 (mode `places`) ;
- multiplicateur tiré dans la table officielle datée (`knowledge/stakes.yaml`, version courante, table 2 € appliquée à
  toutes les caves faute de détail publié) ;
- gain = multiplicateur × cave si victoire ; partage 80/12/8 seulement à partir de x100 (le 2e et le 3e touchent alors
  12 % et 8 % du pool, 0 sinon) ; perte = cave sinon ;
- règle de descente / remontée : départ `start_eur` à `start_stake` ; sous `move_down_below` on joue la limite inférieure
  jusqu'à `move_up_at` ; objectif `target` ; faillite = bankroll < une cave de la plus petite limite.

Variante bootstrap : `results_eur` (résultats nets € par partie, réels) rééchantillonnés avec remise à la place du
modèle paramétrique ; ils sont mis à l'échelle de la cave jouée (× cave / `results_stake`).
"""
from __future__ import annotations

from typing import Optional, Sequence

import numpy as np

from core.luck.stakes import StakeTables, load_stakes

START_CHIPS = 500
TOTAL_CHIPS = 1500
_CHUNK = 256          # parties tirées d'un coup (RNG par blocs : moins d'appels, même résultat à graine fixée)


# ----------------------------------------------------------------------------------------------------------------
# briques
# ----------------------------------------------------------------------------------------------------------------
def p_win(cev: float, clip: bool = True) -> float:
    """P(victoire) = (500 + CEV) / 1500, bornée [0, 1] par défaut (6.2)."""
    p = (START_CHIPS + cev) / TOTAL_CHIPS
    return float(min(1.0, max(0.0, p))) if clip else float(p)


def _default_down_stake(start_stake: float) -> float:
    """Limite de repli : celle du palier de `config/ladder.yaml` dont la cave est `start_stake`, sinon la moitié."""
    try:
        from core.ladder.ladder import load_ladder
        for st in load_ladder().get("steps", []):
            if float(st.get("stake", -1)) == float(start_stake) and st.get("move_down"):
                return float(st["move_down"]["stake"])
    except Exception:          # pragma: no cover — config absente : repli raisonnable
        pass
    return float(start_stake) / 2.0


PAYOUT_MODES = ("places", "winner", "pool")


def _payout_arrays(tables: StakeTables, stake: float, mode: str = "places") -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(cumul des probabilités, part du 1er, part du 2e, part du 3e) en caves, par multiplicateur de la table, selon le
    mode de paiement de 6.2 : `places` (80/12/8 dès x100, défaut), `winner` (80 % au vainqueur dès x100, rien aux
    places), `pool` (tout le pool au vainqueur, bilan 8)."""
    if mode not in PAYOUT_MODES:
        raise ValueError(mode)
    dist = tables.distribution(stake)
    mults = np.array(sorted(dist), dtype=float)
    probs = np.array([dist[m] for m in mults], dtype=float)
    cum = np.cumsum(probs)
    cum[-1] = 1.0
    split = np.array([tables.prize_split(float(m)) for m in mults], dtype=float)   # (k, 3)
    if mode == "pool":
        split = np.stack([mults, np.zeros_like(mults), np.zeros_like(mults)], axis=1)
    elif mode == "winner":
        split[:, 1:] = 0.0
    return cum, split[:, 0], split[:, 1], split[:, 2]


def ev_eur_per_game(cev: float, stake: float, tables: Optional[StakeTables] = None, clip: bool = True,
                    mode: str = "places") -> float:
    """Espérance en € par partie du modèle paramétrique : cave × (p W1 + (1 − p)/2 (W2 + W3) − 1), W selon le mode."""
    t = tables or load_stakes()
    p = p_win(cev, clip)
    w1, w2, w3 = t.W(mode, stake)
    return float(stake * (p * w1 + (1 - p) / 2 * (w2 + w3) - 1))


# ----------------------------------------------------------------------------------------------------------------
# simulation
# ----------------------------------------------------------------------------------------------------------------
def simulate(cev: float, start_eur: float = 150, start_stake: float = 2, move_down_below: float = 100,
             move_up_at: float = 150, target: float = 375, max_games: int = 8000, runs: int = 4000, seed: int = 7,
             cev_by_stake: Optional[dict] = None, results_eur: Optional[Sequence[float]] = None,
             results_stake: Optional[float] = None, down_stake: Optional[float] = None,
             tables: Optional[StakeTables] = None, clip_p: bool = True, payout_mode: str = "places",
             checkpoints: Sequence[int] = (500, 1000, 2000, 3000, 5000, 8000)) -> dict:
    """Monte Carlo vectorisé : `runs` trajectoires × au plus `max_games` parties.

    - `cev` : CEV (jetons/partie) supposé identique aux deux limites, sauf `cev_by_stake` = {cave: CEV} ;
    - `results_eur` : variante bootstrap (résultats nets € par partie, à la cave `results_stake`, par défaut
      `start_stake`) ; le CEV n'intervient alors plus ;
    - `payout_mode` : `places` (défaut, 6.2), `winner` ou `pool` (voir `_payout_arrays`).

    Rend un dict : P(objectif avant `max_games`), médiane et quartiles du nombre de parties jusqu'à l'objectif (parmi les
    trajectoires qui l'atteignent), P(retour à la limite inférieure au moins une fois), P(faillite), P(objectif) par
    jalon de parties, bankroll finale des trajectoires non abouties, paramètres et étiquette de la table utilisée.
    """
    if runs <= 0 or max_games <= 0:
        raise ValueError("runs et max_games doivent être > 0")
    t = tables or load_stakes()
    rng = np.random.default_rng(seed)
    high = float(start_stake)
    low = float(down_stake) if down_stake is not None else _default_down_stake(high)
    if low > high:
        raise ValueError("la limite de repli doit être inférieure ou égale à la limite de départ")
    stakes = np.array([high, low], dtype=float)
    bust_level = float(min(stakes))          # on ne peut plus payer une cave de la plus petite limite

    bootstrap = results_eur is not None
    if bootstrap:
        res = np.asarray(list(results_eur), dtype=float)
        if res.size == 0:
            raise ValueError("results_eur est vide")
        res_stake = float(results_stake or high)
        scale = stakes / res_stake                       # résultat mis à l'échelle de la cave jouée
        pwin = np.array([float("nan"), float("nan")])
    else:
        cevs = [float(cev), float(cev)]
        if cev_by_stake:
            for i, s in enumerate(stakes):
                for k, v in cev_by_stake.items():
                    if float(k) == float(s):
                        cevs[i] = float(v)
        pwin = np.array([p_win(c, clip_p) for c in cevs], dtype=float)
        cum, w1, w2, w3 = _payout_arrays(t, high, payout_mode)

    br = np.full(runs, float(start_eur))
    at_low = br < move_down_below                        # True = limite de repli, False = limite de départ
    live = np.ones(runs, dtype=bool)
    reached = np.zeros(runs, dtype=bool)
    bust = np.zeros(runs, dtype=bool)
    ever_down = at_low.copy()
    t_end = np.zeros(runs, dtype=np.int64)               # partie de l'arrivée (objectif ou faillite), 0 sinon
    n_down = np.zeros(runs, dtype=np.int32)              # nombre de descentes
    games_low = np.zeros(runs, dtype=np.int64)           # parties jouées à la limite de repli
    cps = sorted(int(c) for c in checkpoints if 0 < int(c) <= max_games)
    reached_by: dict[int, float] = {}

    g = 0
    while g < max_games:
        n = min(_CHUNK, max_games - g)
        if bootstrap:
            r_chunk = res[rng.integers(0, res.size, size=(n, runs))]
        else:
            u_win = rng.random((n, runs))
            m = np.minimum(np.searchsorted(cum, rng.random((n, runs)), side="right"), cum.size - 1)
            p1 = w1[m]                                                  # part du vainqueur (en caves)
            p23 = np.where(rng.random((n, runs)) < 0.5, w2[m], w3[m])   # part du 2e ou du 3e (P(2e) = P(3e))
        for k in range(n):
            if not live.any():
                g = max_games
                break
            st = np.where(at_low, stakes[1], stakes[0])
            if bootstrap:
                gain = r_chunk[k] * np.where(at_low, scale[1], scale[0])
            else:
                win = u_win[k] < np.where(at_low, pwin[1], pwin[0])
                gain = (np.where(win, p1[k], p23[k]) - 1.0) * st
            gain *= live
            br += gain
            games_low += at_low
            g += 1
            hit = (br >= target) & live
            dead = (br < bust_level) & live
            ended = hit | dead
            reached |= hit
            bust |= dead
            t_end = np.where(ended, g, t_end)
            live &= ~ended
            # règle de limite (après la partie, trajectoires encore en cours ; `at_low` repasse à False quand c'est fini)
            go_down = live & ~at_low & (br < move_down_below)
            go_up = at_low & (br >= move_up_at)
            at_low = (at_low | go_down) & ~go_up & live
            n_down += go_down
            ever_down |= go_down
            if g in cps:
                reached_by[g] = float(reached.mean())
    for c in cps:
        reached_by.setdefault(c, float(reached.mean()))
    done = reached | bust
    t_reach = np.where(reached, t_end, -1)
    t_bust = np.where(bust, t_end, -1)
    still = live

    tr = t_reach[reached]
    if tr.size:
        q25, med, q75 = (float(x) for x in np.percentile(tr, [25, 50, 75]))
        mean_t = float(tr.mean())
    else:
        q25 = med = q75 = mean_t = float("nan")
    final_live = br[still]
    out = {
        "model": "bootstrap" if bootstrap else "parametric",
        "runs": int(runs),
        "max_games": int(max_games),
        "seed": int(seed),
        "params": {
            "cev": None if bootstrap else float(cev),
            "cev_by_stake": None if bootstrap else {float(s): float(c) for s, c in zip(stakes, cevs)},
            "p_win_by_stake": None if bootstrap else {float(s): float(p) for s, p in zip(stakes, pwin)},
            "ev_eur_per_game_by_stake": None if bootstrap else {
                float(s): ev_eur_per_game(c, float(s), t, clip_p, payout_mode) for s, c in zip(stakes, cevs)},
            "results_n": int(res.size) if bootstrap else None,
            "results_stake": float(res_stake) if bootstrap else None,
            "results_mean_eur": float(res.mean()) if bootstrap else None,
            "start_eur": float(start_eur), "start_stake": high, "down_stake": low,
            "move_down_below": float(move_down_below), "move_up_at": float(move_up_at), "target": float(target),
            "bust_below_eur": bust_level, "clip_p": bool(clip_p),
            "table": t.label,
            "payout_mode": {"places": "places (P(2e) = P(3e) = (1 − P(win))/2 ; 80/12/8 dès x100)",
                            "winner": "winner (80 % au vainqueur dès x100, rien aux places)",
                            "pool": "pool (tout le pool au vainqueur)"}[payout_mode],
        },
        "p_target": float(reached.mean()),
        "p_bust": float(bust.mean()),
        "p_move_down": float(ever_down.mean()),
        "p_unfinished": float(still.mean()),
        "games_to_target": {"n": int(tr.size), "q25": q25, "median": med, "q75": q75, "mean": mean_t},
        "games_to_bust": {"n": int(bust.sum()),
                          "median": float(np.median(t_bust[bust])) if bust.any() else float("nan")},
        "p_target_by_games": reached_by,
        "move_downs_mean": float(n_down.mean()),
        "share_games_at_down_stake": float(games_low.sum() / max(1, np.where(done, t_end, max_games).sum())),
        "final_bankroll_unfinished": {
            "n": int(final_live.size),
            "q25": float(np.percentile(final_live, 25)) if final_live.size else float("nan"),
            "median": float(np.median(final_live)) if final_live.size else float("nan"),
            "q75": float(np.percentile(final_live, 75)) if final_live.size else float("nan"),
        },
    }
    return out


def summary_lines(sim: dict) -> list[str]:
    """Phrases prêtes à afficher (gabarit sans IA), chiffres du simulateur."""
    p = sim["params"]
    gt = sim["games_to_target"]
    head = (f"Bootstrap sur {p['results_n']} parties réelles" if sim["model"] == "bootstrap"
            else f"CEV {p['cev']:+.0f} (P(victoire) {100 * p['p_win_by_stake'][p['start_stake']]:.1f} %)")
    lines = [
        f"{head} — départ {p['start_eur']:.0f} € à {p['start_stake']:g} €, repli à {p['down_stake']:g} € sous "
        f"{p['move_down_below']:.0f} € jusqu'à {p['move_up_at']:.0f} €, objectif {p['target']:.0f} €, "
        f"{sim['runs']} trajectoires × {sim['max_games']} parties (graine {sim['seed']}).",
        f"P(objectif avant {sim['max_games']} parties) = {100 * sim['p_target']:.1f} %.",
    ]
    if gt["n"]:
        lines.append(f"Parties jusqu'à l'objectif (trajectoires abouties, n = {gt['n']}) : médiane {gt['median']:.0f}, "
                     f"25–75 % : {gt['q25']:.0f}–{gt['q75']:.0f}.")
    lines.append(f"P(retour à {p['down_stake']:g} € au moins une fois) = {100 * sim['p_move_down']:.1f} %.")
    lines.append(f"P(faillite : bankroll < {p['bust_below_eur']:g} €) = {100 * sim['p_bust']:.1f} %.")
    lines.append(f"Table : {p['table']}.")
    return lines


# ----------------------------------------------------------------------------------------------------------------
# V10
# ----------------------------------------------------------------------------------------------------------------
def v10_checks(runs: Optional[int] = None, max_games: Optional[int] = None, seed: Optional[int] = None) -> list[dict]:
    """Recalcule les cibles V10 de `config/ladder.yaml` (`simulator.v10_targets`) et rend une liste de contrôles
    {name, value, target, tol, ok} (probabilités en points, parties en % de la cible)."""
    from core.ladder.ladder import load_ladder
    cfg = load_ladder()["simulator"]
    tol = cfg.get("v10_tolerance", {"probability_points": 3, "games_pct": 15})
    kw = dict(start_eur=cfg["start_bankroll_eur"], start_stake=cfg["start_stake"], move_down_below=cfg["move_down_below_eur"],
              move_up_at=cfg["move_up_again_at_eur"], target=cfg["target_eur"], max_games=max_games or cfg["max_games"],
              runs=runs or cfg["runs"], seed=cfg.get("seed", 7) if seed is None else seed, down_stake=cfg.get("down_stake"))
    out: list[dict] = []

    def add(name, value, target, tol_abs):
        out.append({"name": name, "value": float(value), "target": float(target), "tol": float(tol_abs),
                    "ok": abs(float(value) - float(target)) <= float(tol_abs) + 1e-9})

    for tg in cfg.get("v10_targets", []):
        s = simulate(float(tg["cev"]), **kw)
        pre = f"CEV {tg['cev']:+} "
        gt = s["games_to_target"]
        pp = float(tol["probability_points"]) / 100
        pct = float(tol["games_pct"]) / 100
        if "p_target" in tg:
            add(pre + "P(objectif)", s["p_target"], tg["p_target"], pp)
        if "median_games" in tg:
            add(pre + "médiane parties", gt["median"], tg["median_games"], pct * tg["median_games"])
        if "q25_games" in tg:
            add(pre + "quartile 25 % parties", gt["q25"], tg["q25_games"], pct * tg["q25_games"])
        if "q75_games" in tg:
            add(pre + "quartile 75 % parties", gt["q75"], tg["q75_games"], pct * tg["q75_games"])
        if "p_move_down" in tg:
            add(pre + "P(retour à la limite inférieure)", s["p_move_down"], tg["p_move_down"], pp)
        if "p_bust" in tg:
            add(pre + "P(faillite)", s["p_bust"], tg["p_bust"], pp)
    return out
