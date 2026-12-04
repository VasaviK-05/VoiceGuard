PYTHON ?= python3.12
VENV = .venv
PY = $(VENV)/bin/python
CALLS ?= 100000

.PHONY: run test dashboard benchmark replay
$(VENV)/.ready: requirements.txt
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --disable-pip-version-check --only-binary=:all: --no-deps -r requirements.txt
	$(PY) -m pip check
	touch $@

run: $(VENV)/.ready
	$(PY) -m src.main audit --output reports/sample_audit.jsonl

test: $(VENV)/.ready
	$(PY) -m pytest -q

dashboard: $(VENV)/.ready
	$(PY) -m uvicorn src.main:app --host 127.0.0.1 --port 8000

benchmark: $(VENV)/.ready
	$(PY) benchmark.py --calls $(CALLS)

replay: $(VENV)/.ready
	$(PY) -m src.main replay
