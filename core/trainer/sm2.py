"""SM-2 adapté à l'entraîneur (§7.4, test V11) : intervalles fixes 1, 3, 7, 14, 30 jours, échec → retour à 1 jour,
facilité bornée [1,3 ; 2,5], qualité dérivée de la réponse (bonne et rapide / bonne / cas limite / mauvaise).

Au-delà du 5e succès consécutif (30 jours), l'intervalle suit SM-2 classique (intervalle × facilité), plafonné à
`MAX_INTERVAL_DAYS` : la spec ne fixe que l'échelle 1–30 ; le plafond évite qu'un item disparaisse pendant un an.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

INTERVALS_DAYS: tuple[int, ...] = (1, 3, 7, 14, 30)
MAX_INTERVAL_DAYS = 180
EASE_MIN, EASE_MAX, EASE_DEFAULT = 1.3, 2.5, 2.5
PASS_QUALITY = 3                      # qualité ≥ 3 = réussite (SM-2 classique)

# qualités SM-2 (0–5) retenues pour les quatre issues d'une réponse
Q_GOOD_FAST = 5                       # bonne et rapide
Q_GOOD = 4                            # bonne
Q_BORDERLINE = 3                      # cas limite : bonne réponse sur un nœud où deux options sont à < 0,3 BB,
                                      # ou réponse « acceptable » (tirage RNG respecté, option à < 0,1 BB de la meilleure)
Q_WRONG = 1                           # mauvaise
Q_WRONG_COSTLY = 0                    # mauvaise et coûteuse (≥ 1 BB perdue)

FAST_MS = 4000                        # « rapide » : réponse en moins de 4 s (mode pression : 8 s par spot)
COSTLY_BB = 1.0


def _now(now: Optional[datetime | str]) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, str):
        d = datetime.fromisoformat(now.replace("Z", "+00:00"))
    else:
        d = now
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def quality_from_attempt(correct: bool, response_ms: Optional[int] = None, borderline: bool = False,
                         ev_lost_bb: float = 0.0, fast_ms: int = FAST_MS) -> int:
    """Qualité SM-2 dérivée de la réponse : bonne et rapide → 5 ; bonne → 4 ; cas limite → 3 ; mauvaise → 1
    (0 si elle coûte ≥ 1 BB)."""
    if not correct:
        return Q_WRONG_COSTLY if (ev_lost_bb or 0.0) >= COSTLY_BB else Q_WRONG
    if borderline:
        return Q_BORDERLINE
    if response_ms is not None and response_ms <= fast_ms:
        return Q_GOOD_FAST
    return Q_GOOD


def next_ease(ease: float, quality: int) -> float:
    """Mise à jour SM-2 de la facilité : E' = E + 0,1 − (5 − q)(0,08 + (5 − q) × 0,02), bornée [1,3 ; 2,5]."""
    q = max(0, min(5, int(quality)))
    e = float(ease) + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    return round(max(EASE_MIN, min(EASE_MAX, e)), 3)


def next_schedule(interval: float, ease: float, reps: int, quality: int,
                  now: Optional[datetime | str] = None) -> tuple[float, float, int, str]:
    """Planifie la prochaine révision. Rend (intervalle en jours, facilité, répétitions réussies d'affilée, due_at ISO UTC).

    - qualité < 3 (mauvaise) : répétitions remises à 0, intervalle 1 jour, facilité baissée ;
    - qualité ≥ 3 : répétitions + 1 ; intervalle = 1, 3, 7, 14, 30 jours selon le rang, puis intervalle × facilité
      (plafond 180 jours).
    """
    q = max(0, min(5, int(quality)))
    ease2 = next_ease(ease if ease else EASE_DEFAULT, q)
    if q < PASS_QUALITY:
        reps2 = 0
        interval2 = float(INTERVALS_DAYS[0])
    else:
        reps2 = int(reps) + 1
        if reps2 <= len(INTERVALS_DAYS):
            interval2 = float(INTERVALS_DAYS[reps2 - 1])
        else:
            base = max(float(interval), float(INTERVALS_DAYS[-1]))
            interval2 = float(min(MAX_INTERVAL_DAYS, round(base * ease2)))
    due = _now(now) + timedelta(days=interval2)
    return interval2, ease2, reps2, due.isoformat(timespec="seconds")


def schedule_label_fr(interval_days: float) -> str:
    d = int(round(interval_days))
    return "demain" if d <= 1 else f"dans {d} jours"
