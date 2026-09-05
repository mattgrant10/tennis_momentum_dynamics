PYTHON ?= /opt/anaconda3/envs/tennissignal2/bin/python
TEST_PYTHON ?= /opt/anaconda3/bin/python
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
