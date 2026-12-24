# TraceRoute commands. Run them from the repo root.
FAULT ?= random
PY := $(shell test -x .venv/bin/python && echo .venv/bin/python || echo python3)
WORKERS := generator ingestion etl alert
RUN := docker compose exec -T generator python

.PHONY: up down reset inject reveal check demo eval live logs clean

up:
	@test -f .env || cp .env.example .env
	docker compose build generator
	docker compose up -d
	@$(RUN) platform/check.py --wait

down:
	docker compose down

reset:
	docker compose stop $(WORKERS)
	docker compose run --rm -T generator python platform/reset.py
	docker compose up -d
	@$(RUN) platform/check.py --wait

inject:
	@$(RUN) platform/inject_fault.py $(FAULT)

reveal:
	@$(RUN) platform/inject_fault.py --reveal

check:
	@$(RUN) platform/check.py

demo:
	@$(MAKE) reset
	@$(MAKE) inject FAULT=$(FAULT)
	@ALERT=$$($(RUN) platform/wait_alert.py) && cat $$ALERT && $(PY) -m agent.run --alert $$ALERT

eval:
	$(PY) -m eval.run

# Tests the agent on real faults, about 6 minutes each: make live, or make live FAULTS="schema_change"
live:
	$(PY) -m eval.live $(FAULTS)

logs:
	tail -n 20 logs/generator.log logs/ingestion.log logs/etl.log

# Also deletes the database. Use it if passwords in .env have changed.
clean:
	docker compose down -v
	rm -f logs/*.log logs/alerts.jsonl alerts/ALT-*.json platform/.runtime/*.json
