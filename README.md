# SpinLab

[![CI](https://github.com/tim-queriaux/spinlab/actions/workflows/ci.yml/badge.svg)](https://github.com/tim-queriaux/spinlab/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![React 18 · Vite · TypeScript](https://img.shields.io/badge/web-React%2018%20%C2%B7%20Vite%20%C2%B7%20TS-61dafb)
![No runtime AI](https://img.shields.io/badge/runtime%20AI-none-success)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**An offline analysis and training platform for Winamax Expresso (3-player Spin & Go, 25 BB), built like a poker
stable's "spot review": every recommendation is a computed, traceable number with its sample size.**

Hand histories are imported from the Winamax client, every decision the player took is re-evaluated against the opponent
population measured at that stake, errors and missed value are ranked in chips per 100 games, and a spaced-repetition trainer
drills the costliest spots. There is **no language model at runtime**: decisions come from Nash push/fold equilibria computed
in-house, published solver tables, population statistics with Wilson intervals and Bayesian shrinkage, and short explicit
guardrails; explanations are Jinja templates filled with the computed numbers.

> French-language project (UI, docs, specification). English overview below, détails en français ensuite.

<p align="center">
  <img src="docs/img/replayer.png" alt="Hand replayer: 3-max table, chip-EV luck decomposition, verdicts per decision" width="860">
</p>

## What it does

| Module | What it computes |
|---|---|
| **Import & luck** (`core/parser`, `core/luck`) | Winamax hand-history parser (incremental import, deduplication, truncated games), chip-EV with all-in luck removed layer by layer, luck of cards dealt and of prize multipliers, bootstrap 95 % intervals, break-even points. |
| **Population** (`core/population`) | Opponent frequencies per node × stack depth × player type (fold to bet by size, fold to iso, calls vs shove, shown ranges), Wilson intervals, shrinkage towards a labelled prior, drift alerts between windows. |
| **Opponent typing** (`core/typing`) | Event-based classifier (recreational / regular, with sub-labels: limper, maniac, station, sizing tell…) driven by a YAML marker table. |
| **Nash & knowledge** (`core/nash`, `knowledge/`) | Heads-up push/fold equilibrium solved by fixed point on the 169 hand classes (matches HoldemResources within 2 points), 3-way call equilibria vs the button's jam, RangeMyHand button grid (CC BY 4.0), solver target tables, every number with `source`, `label`, `date`. |
| **Decision engine** (`core/decision`) | EV of every option (fold / call / sizes / shove / 3-bet / iso) under the typed-opponent hypothesis *and* under equilibrium, playable pot, verdicts (mistake, missed value, good, borderline), guardrails when data is thin (n < 30), leak families, evidence level per decision. |
| **Trainer** (`core/trainer`) | Items from real mistakes and from grids (push/fold, calls, iso, transitions, unequal stacks), SM-2 spaced repetition, interleaving, pressure mode, RNG for mixed nodes, scoring in EV lost, Winamax-like action bar with free sizes mapped to evaluated options. |
| **Coach & ladder** (`core/coach`, `core/ladder`) | Weekly report, theme of the week, tilt detectors with sample sizes, personal session rules, bankroll ladder with a Monte Carlo simulator. |
| **API & web** (`api/`, `web/`) | FastAPI serving a React 18 + Vite + TypeScript single-page app (dark theme, hand-made SVG charts, poker table component, keyboard shortcuts). |

<p align="center">
  <img src="docs/img/entraineur.png" alt="Trainer: session modes, evidence levels of the questions served" width="430">
  <img src="docs/img/fuites.png" alt="Leaks: cost per 100 games with sample size, one theme at a time" width="430">
</p>
<p align="center">
  <img src="docs/img/bilan.png" alt="Report: chip-EV with luck removed, 95 % band, break-even and ladder thresholds" width="860">
</p>

## Why it is worth a look

- **Everything is validated against reality.** `spinlab validate` recomputes 102 figures from fifteen statistical reports
  produced independently on the same histories (euros to the cent, chip-EV per period within ±2, all-in luck, population
  frequencies within ±5 points, exact verdicts on 18 reference hands) and fails outside tolerance.
- **Adaptive by construction.** Each import re-estimates population statistics, priors, verdicts, leak ranking, training items
  and the weekly report, per stake and stack-depth band; nothing that should come from data is hard-coded.
- **Audited.** An independent engine audit (`docs/AUDIT_INDEPENDANT.md`) re-derived the Nash tables with a separate solver,
  audited the distribution of 24 000 recommendations, found and fixed eight systematic root causes (playable pot vs an
  oversized shove, guardrail-consistent teaching answers, published opening list, pot accounting, 3-bet sizing…), each with a
  regression test, and left a permanent golden set (`tests/golden/`, `make test-golden`) plus a calibrated blind-judging
  protocol (`tools/blind_judge.py`).
- **Safe by design.** Nothing reads the screen or the files during play (real-time assistance is banned by the room); the
  watcher refuses to run if a hand is less than ten minutes old.

## Quick start

```bash
make install            # Python 3.12 venv + dependencies (eval7, FastAPI, numpy, Jinja2)
make install-web        # npm install (Node 22)
make dev                # API on 127.0.0.1:8765 + web on 127.0.0.1:5173
.venv/bin/python -m cli.main import <zip-or-folder-of-Winamax-histories>
```
macOS one-click: `./lancer.command` installs what is missing, builds the UI, imports and opens the app.
No personal data is shipped: `data/` is git-ignored; the three anonymised fixtures in `tests/fixtures/` are enough to run
everything (`SPINLAB_DB=data/demo.db .venv/bin/python -m cli.main import tests/fixtures`).

## Tests and validation

```bash
make test          # 251 fast tests on anonymised fixtures (parser, equity, Nash, engine, trainer, coach, API)
make test-golden   # 55 judged situations replayed through the engine (fails above 5 % outside the acceptable actions)
make test-full     # + 27 tests on complete histories (skipped without data/raw) and slow Nash tests
make validate      # 102 checks against the historical reports (needs the imported database)
```

## Repository layout

```
core/        pure Python: parser, equity, nash, luck, population, typing, decision, explain, trainer, coach, ladder, adapt
knowledge/   labelled, dated tables: preflop targets, Nash caches, RangeMyHand grid (CC BY 4.0), postflop rules, priors
config/      guardrails (R1–R9), ladder, session rules, import exclusions
db/          SQLite schema and repository      api/   FastAPI routes      cli/   spinlab import|watch|bilan|validate|weekly
web/         React 18 + Vite + TypeScript      tools/ audit tooling (recommendation distributions, blind judge, judge briefs)
tests/       278 tests, anonymised fixtures, golden set      docs/  specification, user manual, audit brief and report
```
`core/` does not know the web exists. Stack: Python 3.12, eval7, numpy, FastAPI, SQLite, Jinja2, React 18, Vite, TypeScript.

## Status and limits

Personal project in active use (≈ 900 games imported). The decision engine is deliberately simple and transparent: preflop
EV formulas do not value the post-flop part of non-all-in lines (covered by explicit rules), post-flop ranges by hand class
rely on labelled priors until the population has 30 occasions, and the blind-judge measurement of the trainer's accuracy
(≥ 300 decisions × 3 independent judges) is set up and calibrated but not yet run. Details and open points: audit report §5.

## License and attribution

Code under the [MIT License](LICENSE). `knowledge/nash_btn_rangemyhand.csv` derives from « RangeMyHand Nash push/fold ranges »
(www.rangemyhand.com), CC BY 4.0. Solver references (GTO Wizard, GTO Gecko, HoldemResources) are cited in the knowledge
tables as published figures. Not affiliated with Winamax.

---

## En français

**SpinLab** est une plateforme personnelle, hors ligne, d'analyse et d'entraînement pour l'Expresso Winamax (Spin & Go à
3 joueurs, 500 jetons, 25 BB). Elle fait ce qu'un stable fait pour ses joueurs : montrer, chiffres à l'appui, ce qui fait
perdre ou gagner des jetons (chance retirée), entraîner dessus par répétition espacée, décider quand monter de limite, et
réapprendre à chaque import de parties.

Cinq contraintes dures guident le code : **zéro IA à l'exécution** (gabarits remplis de chiffres calculés) ; **jamais pendant
le jeu** ; **tout chiffre est calculé, traçable, avec son effectif** (jamais « fold 61 % » sans « n = 18 ») ; **validé contre
les bilans** (102 contrôles, `spinlab validate`) ; **adaptatif par construction** (stats, priors et seuils recalculés à chaque
import par limite × bande de tapis × type d'adversaire).

Documentation :
- [Cahier des charges](docs/CAHIER_DES_CHARGES.md) — la spécification complète (stratégie de référence, moteurs, validation).
- [Mode d'emploi](docs/LISEZMOI.md) — installation sur Mac, import, écrans.
- [Journal de construction](NOTES.md) — fait / reste / décisions / écarts, jalon par jalon.
- [Audit indépendant du moteur](docs/AUDIT_INDEPENDANT.md) et son [brief](docs/PROMPT_AUDIT_INDEPENDANT.md).
- Notes par module : `core/*/NOTES_*.md`, `web/NOTES_WEB.md` ; guide de l'agent de développement : `CLAUDE.md`.
