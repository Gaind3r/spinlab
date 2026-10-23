"""`spinlab` : import | watch | bilan | validate | weekly | serve. Tout passe par `core/` et `db/`."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from db import connect

PARIS = ZoneInfo("Europe/Paris")


def parse_date(text: str | None, end: bool = False) -> datetime | None:
    """`JJ/MM`, `JJ/MM/AAAA`, `AAAA-MM-JJ`, avec heure optionnelle `JJ/MM HHhMM` (heure de Paris)."""
    if not text:
        return None
    t = text.strip()
    hour = minute = None
    if " " in t:
        t, h = t.split(" ", 1)
        h = h.replace("h", ":")
        parts = h.split(":")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 and parts[1] else 0
    now = datetime.now(PARIS)
    if "-" in t:
        y, m, d = (int(x) for x in t.split("-"))
    else:
        parts = t.split("/")
        d, m = int(parts[0]), int(parts[1])
        y = int(parts[2]) if len(parts) > 2 else now.year
        if y < 100:
            y += 2000
    if hour is None:
        dt = datetime(y, m, d, 23, 59, 59, tzinfo=PARIS) if end else datetime(y, m, d, 0, 0, 0, tzinfo=PARIS)
    else:
        dt = datetime(y, m, d, hour, minute, 59 if end else 0, tzinfo=PARIS)
    return dt.astimezone(timezone.utc)


def cmd_import(args) -> int:
    conn = connect(args.db)
    from core.adapt import run_import
    rep = run_import(conn, Path(args.source), log=print)
    print(f"terminé en {rep.duration_s} s")
    return 0


def cmd_watch(args) -> int:
    conn = connect(args.db)
    from core.adapt import watch_folder
    watch_folder(conn, Path(args.folder), log=print, min_minutes=args.min_minutes,
                 loop_seconds=args.interval if args.loop else None)
    return 0


def cmd_bilan(args) -> int:
    conn = connect(args.db)
    from core.luck.report import period_report
    since = parse_date(args.since)
    until = parse_date(args.until, end=True)
    rep = period_report(conn, since=since, until=until, stake=args.stake, method=args.method, w_mode=args.w_mode,
                        n_boot=args.boot)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0
    print_bilan(rep)
    return 0


def print_bilan(rep: dict) -> None:
    if rep.get("games", 0) == 0:
        print("aucune partie dans la période")
        return
    g = rep["games"]
    print(f"=== Bilan : {g} parties" + (f" à {rep['stake']:g} €" if rep.get("stake") else "") + " ===")
    print(f"Méthode CEV : {rep['method']} ; mode euros : {rep['w_mode']} ; fourchettes à 95 % (bootstrap)")
    print(f"Niveau de jeu, chance retirée : CEV {rep['cev']:+.1f} jetons/partie  [{rep['cev_ci95'][0]:+.0f} ; {rep['cev_ci95'][1]:+.0f}]")
    print(f"  corrigé des cartes reçues : {rep['cev_corrected']:+.1f}  [{rep['cev_corrected_ci95'][0]:+.0f} ; {rep['cev_corrected_ci95'][1]:+.0f}]"
          f"   (chance des cartes {rep['card_luck_per_game']:+.1f}/partie)")
    print(f"  point mort : {rep['breakeven']['places']:+.1f} (places) ; P(niveau > +38) = {rep['p_above_38']:.0%} ; P(> +55) = {rep['p_above_55']:.0%}")
    print(f"Résultat : {rep['real_eur']:+.2f} €  = mérité {rep['merit_corrected_eur']:+.2f} + tapis {rep['allin_luck_eur']:+.2f}"
          f" + multiplicateurs {rep['multiplier_luck_eur']:+.2f} (x2 {rep['multiplier_luck_x2_eur']:+.2f} ; x4+ {rep['multiplier_luck_x4plus_eur']:+.2f})"
          f" + cartes {rep['cards_luck_eur']:+.2f}")
    print(f"Victoires : {rep['wins']} réelles / {rep['expected_wins']:.1f} attendues ; tapis : {rep['allins']} all-in, "
          f"{rep['allins_won']:.0f} gagnés / {rep['allins_expected']:.0f} attendus")
    print("Zones (jetons/partie) : " + " ; ".join(f"{k} {v:+.0f}" for k, v in sorted(rep["zones"].items(), key=lambda kv: -kv[1])))
    print("Positions : " + " ; ".join(f"{k} {v:+.0f}" for k, v in sorted(rep["positions"].items(), key=lambda kv: -kv[1])))
    print("Repères : " + " ; ".join(f"{n} = {l}" for n, l in rep["landmarks"]))


def cmd_validate(args) -> int:
    conn = connect(args.db)
    from core.validate import validate_all
    groups = set(args.groups.split(",")) if args.groups else None
    checks = validate_all(conn, groups=groups)
    ko = 0
    for c in checks:
        print(c.line())
        ko += 0 if c.ok else 1
    if len(checks) <= 8:
        print("(données de référence absentes de la base : seuls les contrôles de constantes ont tourné ; importe les historiques)")
    print(f"{len(checks) - ko}/{len(checks)} contrôles dans la tolérance")
    return 1 if ko else 0


def cmd_weekly(args) -> int:
    conn = connect(args.db)
    try:
        from core.coach.weekly import weekly_report, save_weekly
    except ImportError:
        print("rapport hebdomadaire : module coach absent")
        return 1
    rep = weekly_report(conn, week=args.week)
    save_weekly(conn, rep)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
    else:
        from core.coach.weekly import format_weekly
        print(format_weekly(rep))
    return 0


def cmd_leaks(args) -> int:
    conn = connect(args.db)
    from core.coach.leaks import leak_table, choose_theme
    t = leak_table(conn, stake=args.stake, since_iso=parse_date(args.since).isoformat() if args.since else None)
    print(f"=== Fuites sur {t['games']} parties (jetons par 100 parties, contre la population) ===")
    for d in t["leaks"][:15]:
        trend = f"{d['trend_4w']:+.1f}" if d.get("trend_4w") is not None else "—"
        print(f"{d['chips_per_100']:+8.1f}  n = {d['n']:4d}  ({d['freq_per_100']:.1f}/100)  tendance 4 sem. {trend}  {d['label']}")
    th = choose_theme(conn, stake=args.stake)
    print(f"Thème de la semaine : {th.get('label')} — {th.get('reason')}")
    return 0


def cmd_theme(args) -> int:
    conn = connect(args.db)
    from db import get_setting, set_setting
    if args.set:
        set_setting(conn, "theme_override", args.set)
        print(f"thème forcé : {args.set}")
    cur = get_setting(conn, "theme_current")
    print(cur or "aucun thème calculé (lance un import)")
    return 0


def cmd_serve(args) -> int:
    import uvicorn
    uvicorn.run("api.main:app", host="127.0.0.1", port=args.port, reload=False)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="spinlab", description="SpinLab — analyse et entraînement Expresso (hors ligne)")
    p.add_argument("--db", default=None, help="chemin de la base SQLite (défaut data/spinlab.db ou $SPINLAB_DB)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("import", help="importer un zip ou un dossier d'historiques Winamax")
    s.add_argument("source")
    s.set_defaults(fn=cmd_import)
    s = sub.add_parser("watch", help="surveiller le dossier d'export (refuse si une main < 10 min)")
    s.add_argument("folder")
    s.add_argument("--loop", action="store_true")
    s.add_argument("--interval", type=int, default=300)
    s.add_argument("--min-minutes", type=int, default=10)
    s.set_defaults(fn=cmd_watch)
    s = sub.add_parser("bilan", help="bilan d'une période")
    s.add_argument("--since", help="JJ/MM[/AAAA] [HHhMM] heure de Paris")
    s.add_argument("--until", help="JJ/MM[/AAAA] [HHhMM] heure de Paris")
    s.add_argument("--stake", type=float)
    s.add_argument("--method", default="hero_called", choices=["hero_called", "last_action"])
    s.add_argument("--w-mode", default="places", choices=["places", "winner", "pool"])
    s.add_argument("--boot", type=int, default=2000)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_bilan)
    s = sub.add_parser("validate", help="tests de validation (section 8)")
    s.add_argument("--groups", help="ex. V1,V2,V3")
    s.set_defaults(fn=cmd_validate)
    s = sub.add_parser("weekly", help="rapport hebdomadaire")
    s.add_argument("--week", help="semaine ISO ex. 2026-W42 (défaut : dernière complète)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_weekly)
    s = sub.add_parser("leaks", help="fuites, forces, manques")
    s.add_argument("--stake", type=float)
    s.add_argument("--since")
    s.set_defaults(fn=cmd_leaks)
    s = sub.add_parser("theme", help="thème de la semaine (--set famille pour forcer)")
    s.add_argument("--set")
    s.set_defaults(fn=cmd_theme)
    s = sub.add_parser("serve", help="lancer l'API")
    s.add_argument("--port", type=int, default=8765)
    s.set_defaults(fn=cmd_serve)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
