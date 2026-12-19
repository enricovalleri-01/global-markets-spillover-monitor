# Rebuild everything from the raw files in data/raw:
#
#   make setup   create the virtual environment and install the packages
#   make         build the database, run the estimates, draw the figures, build the
#                monitor, run the tests
#   make clean   delete the database (it is rebuilt by the next "make")
#
# make refresh builds a separate market snapshot in outputs/live/.

PYTHON = .venv/bin/python
# the Python used to create the environment; the results were produced with 3.12
SYSTEM_PYTHON ?= python3.12

.PHONY: all setup download refresh database estimates figure monitor test clean

all: figure monitor diagnostics test

.PHONY: diagnostics
diagnostics: database
	$(PYTHON) -m src.models.diagnostics

setup:
	$(SYSTEM_PYTHON) -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt

download: refresh

refresh:
	$(PYTHON) -m src.ingest.download

database:
	$(PYTHON) -m src.transform.build_database

estimates: database
	$(PYTHON) -m src.models.local_projections

figure: estimates
	$(PYTHON) -m src.models.plot_baseline
	$(PYTHON) -m src.models.plot_robustness
	$(PYTHON) -m src.models.plot_scatter

monitor: estimates
	$(PYTHON) -m src.dashboard.build_monitor

test: database
	$(PYTHON) -m pytest -q

clean:
	rm -rf data/processed
