"""SpinLab core : calculs purs (parser, équité, Nash, chance, population, typage, décision, explications, entraîneur).

`core/` ne dépend ni du web ni de la base : toutes les fonctions prennent et rendent des objets Python.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "knowledge"
CONFIG_DIR = ROOT / "config"
