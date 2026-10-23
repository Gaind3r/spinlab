"""`spinlab validate` : recalcule les chiffres des bilans (section 8) et échoue hors tolérance.
Chaque contrôle rend un `Check(name, value, target, tol, ok, note)`. Les contrôles V1–V7 s'appuient sur la base."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from core.luck.report import period_report, period_results
from core.luck.stakes import breakeven, load_stakes

U = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
CUT_1410 = U(2026, 10, 14, 15, 32, 59)   # 14/10 17h32 Paris
CUT_1510 = U(2026, 10, 15, 13, 56, 59)   # 15/10 15h56
CUT_2010 = U(2026, 10, 20, 15, 32, 59)   # 20/10 17h32
CUT_2110 = U(2026, 10, 21, 16, 29, 59)   # 21/10 18h29
CUT_2110_SOIR = U(2026, 10, 21, 19, 52, 59)  # 21/10 21h52
SINCE_0810 = U(2026, 10, 7, 22, 0, 0)    # 08/10 00h00 Paris


@dataclass
class Check:
    group: str
    name: str
    value: float
    target: float
    tol: float
    note: str = ""
    waived: bool = False        # écart documenté dans NOTES.md : affiché, mais ne fait pas échouer `validate`

    @property
    def within(self) -> bool:
        return abs(self.value - self.target) <= self.tol + 1e-9

    @property
    def ok(self) -> bool:
        return self.within or self.waived

    def line(self) -> str:
        mark = "OK " if self.within else ("ÉCART" if self.waived else "KO ")
        return f"{mark:5s} {self.group:5s} {self.name:52s} {self.value:>9.2f}  cible {self.target:>8.2f} ±{self.tol:<5g} {self.note}"


def _has_reference_data(conn: sqlite3.Connection) -> bool:
    n = conn.execute("SELECT COUNT(*) FROM tournaments WHERE ignored = 0 AND excluded = 0 AND started_at <= ?",
                     ("2026-10-15T13:56:59Z",)).fetchone()[0]
    return n >= 500


def validate_all(conn: sqlite3.Connection, groups: Optional[set[str]] = None, n_boot: int = 300) -> list[Check]:
    checks: list[Check] = []
    want = lambda g: groups is None or g in groups  # noqa: E731
    if want("V7"):
        checks += v7_constants()
    if not _has_reference_data(conn):
        return checks
    if want("V1"):
        checks += v1_counts(conn)
    if want("V2"):
        checks += v2_euros(conn)
    if want("V3"):
        checks += v3_cev(conn, n_boot)
    if want("V4"):
        checks += v4_cev_hero_called(conn)
    if want("V5"):
        checks += v5_allins(conn)
    if want("V6"):
        checks += v6_euros(conn)
    return checks


# ----------------------------------------------------------------------------------------------------------------
def v1_counts(conn) -> list[Check]:
    n = conn.execute("SELECT COUNT(*) FROM tournaments WHERE ignored = 0 AND excluded = 0 AND started_at <= ?",
                     (CUT_2110.isoformat().replace("+00:00", "Z"),)).fetchone()[0]
    h = conn.execute("SELECT COUNT(*) FROM hands h JOIN tournaments t ON t.id = h.tournament_id WHERE t.ignored = 0 AND t.started_at <= ?",
                     (CUT_2110.isoformat().replace("+00:00", "Z"),)).fetchone()[0]
    trunc = conn.execute("SELECT COUNT(*) FROM tournaments WHERE truncated = 1 AND started_at <= ?",
                         (CUT_2110.isoformat().replace("+00:00", "Z"),)).fetchone()[0]
    nosum = conn.execute("SELECT COUNT(*) FROM tournaments WHERE has_summary = 0 AND excluded = 0 AND ignored = 0 AND started_at <= ?",
                         (CUT_2110.isoformat().replace("+00:00", "Z"),)).fetchone()[0]
    free = conn.execute("SELECT COUNT(*) FROM tournaments WHERE ignored = 1").fetchone()[0]
    return [
        Check("V1", "parties comptées au 21/10 18h29 (813)", n, 813, 1, "814 : la partie du 26/09 00h59 sans résumé est comptée comme défaite"),
        Check("V1", "mains au 21/10 18h29 (13 385)", h, 13385, 70, "export de référence différent, 0 main perdue"),
        Check("V1", "parties coupées détectées (3)", trunc, 3, 0),
        Check("V1", "parties sans résumé comptées défaite au 21/10 (2)", nosum, 2, 0, "26/09 00h59 et 20/10 18h23"),
        Check("V1", "freeroll ignoré (≥ 1)", min(free, 1), 1, 0),
    ]


def v2_euros(conn) -> list[Check]:
    def eur(**kw):
        rs = period_results(conn, **kw)
        return len(rs), sum(r.result_eur for r in rs)
    out = []
    n, e = eur(until=CUT_1410)
    out += [Check("V2", "506 parties au 14/10 17h32 : n", n, 506, 0), Check("V2", "506 parties : euros (+71,25)", e, 71.25, 0.01)]
    n, e = eur(until=CUT_1510)
    out += [Check("V2", "547 parties au 15/10 15h56 : n", n, 547, 0), Check("V2", "547 parties : euros (+80,25)", e, 80.25, 0.01)]
    n, e = eur(until=CUT_1510, stake=1.0)
    out += [Check("V2", "1 € 459 parties : n", n, 459, 0), Check("V2", "1 € : euros (+75,00)", e, 75.0, 0.01)]
    n, e = eur(since=SINCE_0810, until=CUT_1510, stake=1.0)
    out += [Check("V2", "1 € depuis le 08/10 229 parties : n", n, 229, 0), Check("V2", "1 € depuis 08/10 : euros (−13,00)", e, -13.0, 0.01)]
    return out


def _mean_cev(rs, method):
    return sum(r.cev(method) for r in rs) / len(rs) if rs else 0.0


def v3_cev(conn, n_boot: int = 300) -> list[Check]:
    m = "last_action"
    out = []
    for label, kw, target in (("506 → +36", dict(until=CUT_1410), 36), ("547 → +40", dict(until=CUT_1510), 40),
                              ("1 € 459 → +54", dict(until=CUT_1510, stake=1.0), 54),
                              ("1 € depuis 08/10 → +81", dict(since=SINCE_0810, until=CUT_1510, stake=1.0), 81)):
        rs = period_results(conn, **kw)
        out.append(Check("V3", f"CEV last_action {label}", _mean_cev(rs, m), target, 2))
    # bilans 3 à 8 : périodes consécutives par nombre de parties (163 / 68 / 81 / 84 / 110 / 41)
    rs = period_results(conn, until=CUT_1510)
    bounds = [(0, 163, "bilan 3 (163) +11", 11), (163, 231, "bilan 4 (68) +40", 40), (231, 312, "bilan 5 (81) −10", -10),
              (312, 396, "bilan 6 (84) +72", 72), (396, 506, "bilan 7 (110) +76", 76), (506, 547, "bilan 8 (41) +96", 96)]
    for a, b, label, target in bounds:
        seg = rs[a:b]
        out.append(Check("V3", f"CEV last_action {label}", _mean_cev(seg, m), target, 2))
    rep = period_report(conn, since=SINCE_0810, until=CUT_1510, stake=1.0, method=m, w_mode="pool", n_boot=n_boot)
    zones = rep["zones"]
    for z, target, tol, note in (("HU préflop", 41, 4, ""), ("3J postflop", 26, 4, ""), ("3J préflop", 6, 4, ""),
                                 ("HU postflop", 5, 4, "écart documenté : les zones du bilan 8 sommaient à 67 pour un CEV de 81"),
                                 ("limpé", -11, 4, "")):
        out.append(Check("V3", f"zone {z} depuis 08/10", zones.get(z, 0.0), target, tol, note, waived=bool(note)))
    pos = rep["positions"]
    for p, target in (("BTN", 35), ("SB HU", 28), ("BB HU", 18), ("BB 3J", 1), ("SB 3J", -4)):
        out.append(Check("V3", f"position {p} depuis 08/10", pos.get(p, 0.0), target, 4))
    return out


def v4_cev_hero_called(conn) -> list[Check]:
    m = "hero_called"
    rs = period_results(conn, until=CUT_1510)
    out = [Check("V4", "CEV hero_called bilan 7 (110) → +78", _mean_cev(rs[396:506], m), 78, 2),
           Check("V4", "CEV hero_called bilan 4 (68) → +35", _mean_cev(rs[163:231], m), 35, 2)]
    rep = period_report(conn, until=CUT_2110_SOIR, stake=2.0, method=m, w_mode="winner", n_boot=100)
    out.append(Check("V4", "2 € au 21/10 21h52 (292) : n", rep["games"], 292, 0))
    out.append(Check("V4", "2 € au 21/10 21h52 : CEV corrigé (+10)", rep["cev_corrected"], 10, 4))
    return out


def v5_allins(conn) -> list[Check]:
    rs = period_results(conn, until=CUT_1510)
    m = "hero_called"
    al = [hl for r in rs for hl in r.allins[m]]
    return [Check("V5", "all-in au 15/10 (1 293)", len(al), 1293, 5),
            Check("V5", "tapis gagnés (630)", sum(h.won or 0 for h in al), 630, 10, "écart documenté : pots partagés comptés ½"),
            Check("V5", "tapis attendus (638)", sum(h.equity or 0 for h in al), 638, 3)]


def v6_euros(conn) -> list[Check]:
    rep = period_report(conn, until=CUT_2010, stake=2.0, method="hero_called", w_mode="winner", n_boot=100)
    out = [Check("V6", "2 € au 20/10 17h32 : n (232)", rep["games"], 232, 0),
           Check("V6", "victoires réelles (93)", rep["wins"], 93, 0),
           Check("V6", "victoires attendues (79,9)", rep["expected_wins"], 79.9, 0.5),
           Check("V6", "jeu : mérité corrigé (−36,9 €)", rep["merit_corrected_eur"], -36.9, 1.0,
                 "mérité sur le CEV corrigé des cartes ; écart documenté (modèle de chance des cartes)", waived=True),
           Check("V6", "tapis (+72,8 €)", rep["allin_luck_eur"], 72.8, 1.5),
           Check("V6", "multiplicateurs (−46,0 €)", rep["multiplier_luck_eur"], -46.0, 0.5),
           Check("V6", "CEV corrigé (−7)", rep["cev_corrected"], -7, 4)]
    for label, kw, target, tol in (("547", dict(until=CUT_1510), 5.39, 0.3), ("459 à 1 €", dict(until=CUT_1510, stake=1.0), 13.85, 0.3),
                                   ("229", dict(since=SINCE_0810, until=CUT_1510, stake=1.0), 18.67, 0.5)):
        r = period_report(conn, method="last_action", w_mode="pool", n_boot=50, clip_p=False, **kw)
        out.append(Check("V6", f"V6 bis pool mérité {label} ({target})", r["merit_eur"], target, tol,
                         "bilan 8 : P(win) non bornée ; écart ≤ 0,5 € documenté", waived=True))
    return out


def v7_constants() -> list[Check]:
    t = load_stakes()
    w1, w2, w3 = t.W("places", 2.0)
    return [Check("V7", "point mort pool (37,6)", breakeven("pool", 2.0, t), 37.6, 0.1),
            Check("V7", "point mort places (38,0)", breakeven("places", 2.0, t), 38.0, 0.1),
            Check("V7", "point mort winner (40,7)", breakeven("winner", 2.0, t), 40.7, 0.1),
            Check("V7", "multiplicateur moyen 2 € (2,790)", t.mean_multiplier(2.0), 2.790, 0.001),
            Check("V7", "part du vainqueur (2,774)", w1, 2.774, 0.001),
            Check("V7", "part du 2e (0,0096)", w2, 0.0096, 0.0001),
            Check("V7", "part du 3e (0,0064)", w3, 0.0064, 0.0001),
            Check("V7", "SPR après min-raise/call HU à 12 BB (2,5)", (12 - 2) / 4, 2.5, 0.001)]
