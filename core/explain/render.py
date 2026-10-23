"""Explications sans IA (6.7) : gabarits Jinja2 remplis uniquement de champs calculés. Champ manquant → phrase omise.
Chaque explication nomme l'hypothèse d'adversaire et donne l'alternative sous l'équilibre."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from jinja2 import Environment, FileSystemLoader, StrictUndefined, Undefined

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

# situation → gabarit (les quatre premiers sont ceux de la v1.1, complétés du bloc « Hypothèse »)
TEMPLATES = {
    "postflop_vs_raise": "postflop_vs_raise.j2",      # relance / tapis après le flop
    "river_bet": "river_bet.j2",                      # mise river
    "preflop_pushfold": "preflop_pushfold.j2",        # tapis / jeter préflop
    "vs_limp": "vs_limp.j2",                          # face à un limp
    "call_shove": "call_shove.j2",                    # call face à tapis
    "cbet_bluff": "cbet_bluff.j2",                    # c-bet / bluff flop
    "turn_barrel": "turn_barrel.j2",                  # 2e mise turn
    "sizing": "sizing.j2",                            # taille
    "value_bet": "value_bet.j2",                      # value top paire+
    "sb_3way": "sb_3way.j2",                          # SB à 3
    "deep_open_shove": "deep_open_shove.j2",          # tapis d'ouverture profond
    "generic": "generic.j2",
}

FR = {
    "fold": "jeter", "check": "checker", "call": "payer", "limp": "limper", "complete": "compléter",
    "minraise": "relancer 2 BB", "raise": "relancer", "3bet": "sur-relancer", "shove": "faire tapis",
    "iso": "iso-relancer", "iso_shove": "iso à tapis", "bet": "miser", "bet_small": "miser petit (≈ ⅓ pot)",
    "bet_medium": "miser moyen (≈ ⅔ pot)", "bet_big": "miser gros (≈ pot)", "checkraise": "check-relancer", "donk": "donk-miser",
}
VILLAIN_FR = {"rec": "récréatif", "reg": "régulier", "unknown": "inconnu (traité en récréatif)", "equilibrium": "à l'équilibre"}
VERDICT_FR = {"mistake": "erreur", "missed_value": "manque à gagner", "good": "bonne décision", "strong": "très bonne décision",
              "neutral": "neutre (pas assez de données)", "borderline": "cas limite"}
HAND_CLASS_FR = {"nothing": "rien", "draw": "un tirage", "weak_pair": "une petite paire", "mid_pair": "une paire moyenne",
                 "top_pair": "la top paire", "overpair": "une overpaire", "two_pair": "deux paires", "set_plus": "un brelan ou mieux",
                 "straight_plus": "une quinte ou mieux"}


def fr_action(name: Optional[str]) -> str:
    if not name:
        return ""
    return FR.get(name, name)


class _OmitUndefined(Undefined):
    """Un champ manquant rend une chaîne vide ; les phrases qui en dépendent sont gardées par des `{% if %}`."""

    def __str__(self):
        return ""

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())

    def __getattr__(self, name):
        return _OmitUndefined(name=name)

    def __format__(self, spec):
        return ""


def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), undefined=_OmitUndefined, trim_blocks=False, lstrip_blocks=True,
                      autoescape=False)
    env.filters["bb"] = lambda v, d=1: "" if v is None or v == "" else f"{float(v):+.{d}f} BB".replace(".", ",")
    env.filters["bbabs"] = lambda v, d=1: "" if v is None or v == "" else f"{float(v):.{d}f} BB".replace(".", ",")
    env.filters["pct"] = lambda v, d=0: "" if v is None or v == "" else f"{float(v) * 100:.{d}f} %".replace(".", ",")
    env.filters["num"] = lambda v, d=1: "" if v is None or v == "" else f"{float(v):.{d}f}".replace(".", ",")
    env.filters["act"] = fr_action
    return env


@dataclass
class Slots:
    """Champs calculés passés au gabarit. Tout est optionnel : une phrase sans son champ est omise."""
    situation: str
    data: dict = field(default_factory=dict)

    def __getitem__(self, k):
        return self.data[k]


def template_for(situation: str) -> str:
    return TEMPLATES.get(situation, TEMPLATES["generic"])


def list_templates() -> list[str]:
    return sorted(TEMPLATES)


def render_explanation(situation: str, slots: dict[str, Any]) -> str:
    env = _env()
    tpl = env.get_template(template_for(situation))
    ctx = {k: v for k, v in slots.items() if v is not None and v != ""}
    ctx.setdefault("villain_type_fr", VILLAIN_FR.get(str(slots.get("villain_type", "")), ""))
    ctx.setdefault("verdict_fr", VERDICT_FR.get(str(slots.get("verdict", "")), ""))
    ctx.setdefault("hand_class_fr", HAND_CLASS_FR.get(str(slots.get("hero_hand_class", "")), slots.get("hero_hand_class", "")))
    text = tpl.render(**ctx)
    lines = []
    for line in text.splitlines():
        line = re.sub(r" {2,}", " ", line).strip()
        line = line.replace(" .", ".").replace(" ,", ",").replace("( ", "(").replace(" )", ")").replace(" ;", " ;")
        if line and line not in (".", ";"):
            lines.append(line)
    return "\n".join(lines)
