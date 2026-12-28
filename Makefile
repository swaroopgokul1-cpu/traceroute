# TraceRoute commands. Run them from the repo root.
FAULT ?= random
PY := $(shell test -x .venv/bin/python && echo .venv/bin/python || echo python3)
WORKERS := generator ingestion etl carrier_api alert
RUN := docker compose exec -T generator python

.PHONY: setup up down reset inject random-incident reveal check demo eval live dashboard control test logs clean

# Makes .env and the Python environment if they are missing.
setup:
	@test -f .env || cp .env.example .env
	@test -x .venv/bin/python || for v in 3.11 3.12 3.13; do \
	  if command -v python$$v >/dev/null; then python$$v -m venv .venv; break; fi; done
	@test -x .venv/bin/python || { echo "Install Python 3.11 first: https://www.python.org/downloads/"; exit 1; }
	@.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt

up: setup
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

# Practice for the judges' hidden incidents. Breaks something secret at a random moment,
# waits for the alert and prints the command that starts the agent. Run "make reset" first.
random-incident:
	@$(RUN) platform/inject_fault.py --surprise
	@ALERT=$$($(RUN) platform/wait_alert.py) && cat $$ALERT && echo && \
	  echo "Now run:   python -m agent.run --alert $$ALERT" && \
	  echo "Afterwards, see what was really broken:   make reveal"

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

# Tests the agent on real faults, about 6 to 8 minutes each: make live, or make live FAULTS="schema_change"
live:
	$(PY) -m eval.live $(FAULTS)

# Approve, reject or send back the agent's suggestions, at http://localhost:8501.
dashboard:
	$(PY) -m dashboard

# The guided Level 1 page for breaking things, at http://localhost:8050.
control:
	$(PY) -m dashboard.server

# Runs every automatic test, then checks each part against CONTRACT.md.
test:
	$(PY) -m pytest -q
	$(PY) check_contract.py all

logs:
	tail -n 20 logs/generator.log logs/ingestion.log logs/etl.log logs/carrier_api.log

# Also deletes the database. Use it if passwords in .env have changed.
clean:
	docker compose down -v
	@cp platform/.runtime/configs/*.yaml platform/configs/ 2>/dev/null || true
	rm -rf platform/.runtime/configs
	rm -f logs/*.log logs/alerts.jsonl alerts/ALT-*.json platform/.runtime/*.json eval/ground_truth/*.json
