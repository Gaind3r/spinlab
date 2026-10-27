# SpinLab — commandes de développement. `make dev` lance tout (API + web).
PY ?= .venv/bin/python
PIP ?= .venv/bin/pip
UV := $(shell command -v uv 2>/dev/null)

.PHONY: venv install install-web dev api web test test-full test-golden validate import bilan weekly clean

venv:
	@test -d .venv || (if [ -n "$(UV)" ]; then uv venv --python 3.12 .venv; else python3 -m venv .venv; fi)

install: venv
	@if [ -n "$(UV)" ]; then uv pip install --python $(PY) -e ".[dev]"; else $(PIP) install -e ".[dev]"; fi

install-web:
	cd web && npm install

api:
	$(PY) -m uvicorn api.main:app --host 127.0.0.1 --port 8765 --reload

web:
	cd web && npm run dev

dev:
	@echo "API : http://127.0.0.1:8765  —  Web : http://127.0.0.1:5173"
	@$(MAKE) -j2 api web

test:
	$(PY) -m pytest -q -m "not fulldata and not slow"

test-full:
	$(PY) -m pytest -q

test-golden:
	$(PY) -m pytest -q tests/test_golden.py

validate:
	$(PY) -m cli.main validate

import:
	$(PY) -m cli.main import $(SRC)

bilan:
	$(PY) -m cli.main bilan

weekly:
	$(PY) -m cli.main weekly

clean:
	rm -rf .pytest_cache core/**/__pycache__ web/dist
