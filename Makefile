PY := analysis/.venv/bin/python

.PHONY: setup load analysis model export test

setup:
	python3 -m venv analysis/.venv
	$(PY) -m pip install -r analysis/requirements.txt
	cd web && npm install

load:
	$(PY) analysis/src/run_sql.py load

analysis:
	$(PY) analysis/src/run_sql.py analysis

model:
	$(PY) analysis/src/model.py

export:
	$(PY) analysis/src/export_json.py

test:
	$(PY) -m pytest analysis/tests -q
