.PHONY: up down backend-test frontend-test contracts
up:
	docker compose up --build -d
down:
	docker compose down
backend-test:
	cd backend && .venv/bin/pytest && .venv/bin/ruff check .
frontend-test:
	cd frontend && npm run typecheck && npm test && npm run build
contracts:
	cd backend && .venv/bin/python scripts/export_openapi.py
	cd frontend && npm run contracts
