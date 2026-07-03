.PHONY: dev down test lint migrate

dev:
	docker compose up --build

down:
	docker compose down

test:
	python -m pytest
	cd services/teams-bot && npm test

lint:
	python -m ruff check .
	cd services/teams-bot && npm run lint

migrate:
	docker compose run --rm agent-api alembic upgrade head

