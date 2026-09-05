PYTHON ?= /opt/anaconda3/envs/tennissignal2/bin/python
TEST_PYTHON ?= $(PYTHON)
PYTHONPATH := src

.PHONY: test audit status verify

test:
	PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=$(PYTHONPATH) $(TEST_PYTHON) -m pytest -q

audit:
	MPLCONFIGDIR=work/matplotlib XDG_CACHE_HOME=work/cache PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m tennis_momentum.cli audit-data --mode dev

status:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m tennis_momentum.cli status --latest

verify: test
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m compileall -q src

.PHONY: unsafe-demo acquire-demo-data test-demo lint

unsafe-demo:
	MPLCONFIGDIR=work/matplotlib XDG_CACHE_HOME=work/cache PYTHONPATH=$(PYTHONPATH) $(PYTHON) -u -m tennis_momentum.cli unsafe-demo --allow-known-leakage --mode dev

acquire-demo-data:
	$(PYTHON) scripts/acquire_demo_data.py

test-demo:
	MPLCONFIGDIR=work/matplotlib TENNIS_DEMO_REAL_DATA=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=$(PYTHONPATH) $(TEST_PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check src tests scripts
	$(PYTHON) -m ruff check --select E4,E7,E9,F,I,UP,B,SIM src/tennis_momentum/orchestration/demo.py src/tennis_momentum/orchestration/demo_logging.py tests/unit/test_demo.py tests/unit/test_demo_logging.py tests/integration/test_real_demo.py scripts/acquire_demo_data.py
	$(PYTHON) -m ruff check --select E4,E7,E9,F,I,UP,B,SIM ../scripts/handoff.py tests/unit/test_handoff.py
