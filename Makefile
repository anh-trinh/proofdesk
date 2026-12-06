# Recipes start with ">" instead of a tab, so copy-paste cannot break the file.
.RECIPEPREFIX = >
PY = services/proofdesk
INFRA = infra
LOGS = .logs

.PHONY: setup test lint fmt check check-fast infra-test infra-synth

# run <step> <command>: log everything to .logs/<step>.log, print one PASS or FAIL line,
# and on failure print the last 30 lines of the log.
define run
@mkdir -p $(LOGS); if ( $(2) ) > $(LOGS)/$(1).log 2>&1; then echo "PASS $(1)"; else echo "FAIL $(1)"; tail -n 30 $(LOGS)/$(1).log; exit 1; fi
endef

setup:
> cd $(PY) && uv sync

test:
> $(call run,test,cd $(PY) && uv run pytest)

lint:
> $(call run,ruff-check,cd $(PY) && uv run ruff check .)
> $(call run,ruff-format,cd $(PY) && uv run ruff format --check .)
> $(call run,mypy,cd $(PY) && uv run mypy src tests)
> $(call run,lint-imports,cd $(PY) && uv run lint-imports)

fmt:
> cd $(PY) && uv run ruff check --fix . && uv run ruff format .

infra-test:
> $(call run,infra-ruff-check,cd $(INFRA) && uv run ruff check .)
> $(call run,infra-ruff-format,cd $(INFRA) && uv run ruff format --check .)
> $(call run,infra-mypy,cd $(INFRA) && uv run mypy .)
> $(call run,infra-pytest,cd $(INFRA) && uv run pytest)

# cdk reads cdk.json from the working directory, so it runs inside infra/. Needs `npm ci --prefix infra`.
infra-synth:
> $(call run,infra-synth,cd $(INFRA) && npx cdk synth --quiet)

# The same gate as CI: run it before every push.
check: lint test infra-test

# Fast feedback for the Claude Code Stop hook: no coverage gate, stop at the first failure.
check-fast: lint
> $(call run,unit,cd $(PY) && uv run pytest tests/unit --no-cov -x -q)
