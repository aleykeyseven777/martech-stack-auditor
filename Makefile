# Spine — Standard-Kommandos
# Nutzung:  make <target>
# Windows: falls kein make vorhanden, sind die Kommandos 1:1 in der Doku.

.PHONY: help up down migrate scan report test tests clean api web

help:
	@echo "Spine targets:"
	@echo "  up        - PostgreSQL + Redis + API + Web starten (docker compose)"
	@echo "  down      - Stack stoppen"
	@echo "  migrate   - Schema anwenden + Demo-Tenant"
	@echo "  scan      - End-to-End Scan (Stub-Connectoren) + Report"
	@echo "  tests     - Guardrail-Tests T1-T4"
	@echo "  apitest   - API-Smoke-Test (analog zu tests)"
	@echo "  api       - FastAPI-Backend starten (Port 8000)"
	@echo "  web       - Next.js-Frontend starten (Port 3000)"
	@echo "  clean     - Demo-Artefakte loeschen"

up:
	docker compose up -d

down:
	docker compose down

migrate:
	python -m db.migrate

scan:
	python -m orchestrator.pipeline

tests:
	python -m orchestrator.test_guardrails

apitest:
	python -m api.test_smoke

api:
	uvicorn api.main:app --reload --port 8000

web:
	cd web && npm run dev

clean:
	-del /q report-demo.pdf 2>nul || rm -f report-demo.pdf
