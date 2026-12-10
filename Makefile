PY ?= python3

.PHONY: help install install-dev test lint format format-check typecheck eval attribute baseline check coverage determinism precommit run clean

help:
	@printf '%s\n' \
		'install        install runtime dependencies' \
		'install-dev    install runtime + dev dependencies' \
		'test           run pytest' \
		'lint           ruff check' \
		'format         ruff format + autofix' \
		'format-check   verify formatting without writing' \
		'typecheck      mypy strict' \
		'eval           eval against eval/baseline.json' \
		'attribute      write eval/error_log.json' \
		'baseline       regenerate eval/baseline.json (intentional changes only)' \
		'check          full quality gate via scripts/verify.py' \
		'coverage       pytest with coverage' \
		'determinism    cross-seed eval output hashes' \
		'precommit      run pre-commit hooks on all files' \
		'run            python -m finonto run $(ARGS)'

install:
	$(PY) -m pip install -r requirements.txt

install-dev:
	$(PY) -m pip install -r requirements-dev.txt

test:
	$(PY) -m pytest tests/ -q

lint:
	ruff check finonto tests scripts

format:
	ruff format finonto tests scripts
	ruff check --fix finonto tests scripts

format-check:
	ruff format --check finonto tests scripts

typecheck:
	$(PY) -m mypy finonto scripts

eval:
	$(PY) -m finonto eval --baseline eval/baseline.json

attribute:
	$(PY) -m finonto attribute

baseline:
	$(PY) -m finonto eval --write-baseline

check:
	$(PY) scripts/verify.py

coverage:
	$(PY) -m pytest tests/ --cov=finonto --cov-report=term-missing

determinism:
	$(PY) scripts/verify.py --determinism --skip-eval

precommit:
	pre-commit run --all-files

run:
	$(PY) -m finonto run $(ARGS)

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type d -name '*.egg-info' -prune -exec rm -rf {} +
