#!/bin/bash
# SpinLab — double-clique ce fichier sur ton Mac : il installe ce qui manque (Homebrew, Python 3.12, Node 22),
# prépare l'application, importe tes historiques si tu lui donnes le dossier, puis ouvre SpinLab dans le navigateur.
# Tout reste sur ton Mac : aucun compte, aucun cloud, aucune IA à l'exécution. À utiliser AVANT ou APRÈS une séance,
# jamais pendant.
set -u
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"
LOG="$ROOT/data/lancer.log"
mkdir -p "$ROOT/data"
exec > >(tee -a "$LOG") 2>&1

titre() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }
ok() { printf '  ✓ %s\n' "$1"; }
ko() { printf '  ✗ %s\n' "$1"; }

titre "SpinLab — vérification de l'environnement"
case "$(uname -s)" in
  Darwin) ok "macOS détecté" ;;
  *) echo "Ce script est prévu pour macOS. Sur un autre système : make install && make install-web && make dev" ;;
esac

# ---------------------------------------------------------------- Homebrew (seulement si Python ou Node manquent)
need_brew=0
PYTHON=""
for cand in python3.12 /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    v="$("$cand" -c 'import sys; print(sys.version_info[0]*100+sys.version_info[1])' 2>/dev/null || echo 0)"
    if [ "$v" -ge 311 ]; then PYTHON="$(command -v "$cand")"; break; fi
  fi
done
[ -z "$PYTHON" ] && need_brew=1
NODE_OK=0
if command -v node >/dev/null 2>&1; then
  nv="$(node -v | sed 's/v//' | cut -d. -f1)"
  [ "$nv" -ge 18 ] && NODE_OK=1
fi
[ "$NODE_OK" -eq 0 ] && need_brew=1

if [ "$need_brew" -eq 1 ]; then
  titre "Installation des outils manquants"
  if ! command -v brew >/dev/null 2>&1; then
    echo "  Homebrew n'est pas installé : installation (mot de passe du Mac demandé par l'installeur)."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || { ko "Homebrew n'a pas pu être installé"; read -r -p "Appuie sur Entrée pour fermer"; exit 1; }
    eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv)"
  fi
  if [ -z "$PYTHON" ]; then
    echo "  Installation de Python 3.12…"
    brew install python@3.12 >/dev/null && ok "Python 3.12 installé"
    PYTHON="$(brew --prefix python@3.12)/bin/python3.12"
  fi
  if [ "$NODE_OK" -eq 0 ]; then
    echo "  Installation de Node 22…"
    brew install node@22 >/dev/null && ok "Node 22 installé"
    export PATH="$(brew --prefix node@22)/bin:$PATH"
  fi
fi
ok "Python : $PYTHON ($("$PYTHON" --version 2>&1))"
ok "Node : $(node -v 2>/dev/null || echo 'absent')"

# ---------------------------------------------------------------- environnement Python
titre "Préparation de l'application"
if [ ! -x "$ROOT/.venv/bin/python" ]; then
  "$PYTHON" -m venv "$ROOT/.venv" || { ko "impossible de créer l'environnement Python"; read -r -p "Entrée pour fermer"; exit 1; }
fi
VPY="$ROOT/.venv/bin/python"
"$VPY" -m pip install --quiet --upgrade pip >/dev/null 2>&1
if ! "$VPY" -c "import eval7, fastapi, uvicorn, yaml, jinja2, numpy" >/dev/null 2>&1; then
  echo "  Installation des dépendances Python (une seule fois, 1 à 3 min)…"
  "$VPY" -m pip install --quiet -e "$ROOT[dev]" || { ko "installation Python échouée (voir $LOG)"; read -r -p "Entrée pour fermer"; exit 1; }
fi
ok "dépendances Python prêtes"

# ---------------------------------------------------------------- interface web (construite une fois, servie par l'API)
if [ -d "$ROOT/web" ] && command -v npm >/dev/null 2>&1; then
  if [ ! -d "$ROOT/web/node_modules" ]; then
    echo "  Installation des dépendances web (une seule fois)…"
    (cd "$ROOT/web" && npm install --silent --no-audit --no-fund) || ko "npm install a échoué (l'API fonctionnera sans l'interface)"
  fi
  if [ ! -f "$ROOT/web/dist/index.html" ] || [ -n "$(find "$ROOT/web/src" -newer "$ROOT/web/dist/index.html" -type f 2>/dev/null | head -1)" ]; then
    echo "  Construction de l'interface…"
    (cd "$ROOT/web" && npm run build --silent) && ok "interface construite" || ko "construction de l'interface échouée"
  else
    ok "interface déjà construite"
  fi
fi

# ---------------------------------------------------------------- import des historiques (optionnel)
titre "Historiques Winamax"
EXPORT_DIR_FILE="$ROOT/data/export_dir.txt"
if [ -f "$EXPORT_DIR_FILE" ]; then
  EXPORT_DIR="$(cat "$EXPORT_DIR_FILE")"
else
  echo "  Où sont tes historiques Winamax ? (dossier d'export du client, ou un zip)."
  echo "  Laisse vide pour importer plus tard depuis l'écran d'accueil."
  read -r -p "  Chemin : " EXPORT_DIR
  [ -n "$EXPORT_DIR" ] && echo "$EXPORT_DIR" > "$EXPORT_DIR_FILE"
fi
if [ -n "${EXPORT_DIR:-}" ] && [ -e "$EXPORT_DIR" ]; then
  echo "  Import de $EXPORT_DIR (refusé automatiquement si une main a moins de 10 minutes)…"
  "$VPY" -m cli.main import "$EXPORT_DIR" || ko "import non effectué (séance en cours ? voir le message ci-dessus)"
else
  echo "  Pas d'import automatique."
fi

# ---------------------------------------------------------------- lancement
titre "Lancement"
PORT=8765
if lsof -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  ok "SpinLab tourne déjà sur le port $PORT"
else
  "$VPY" -m uvicorn api.main:app --host 127.0.0.1 --port $PORT >> "$ROOT/data/api.log" 2>&1 &
  sleep 2
fi
URL="http://127.0.0.1:$PORT/"
ok "SpinLab : $URL"
open "$URL" 2>/dev/null || true
echo
echo "Laisse cette fenêtre ouverte pendant que tu utilises SpinLab (ferme-la pour arrêter)."
echo "Rappel : jamais pendant une séance de jeu."
wait
