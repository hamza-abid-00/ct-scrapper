.PHONY: help up down build logs migrate scrape-now ps psql

help:
	@echo "Common commands:"
	@echo "  make up              -- start all services (db, redis, api, worker, scheduler, frontend)"
	@echo "  make down            -- stop everything"
	@echo "  make build           -- rebuild docker images"
	@echo "  make logs            -- tail logs for the API service"
	@echo "  make migrate         -- run alembic upgrade head"
	@echo "  make scrape-now      -- trigger an immediate scrape via the API"
	@echo "  make ps              -- list running containers"
	@echo "  make psql            -- open a psql shell inside the db container"

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f api

migrate:
	docker compose exec api alembic upgrade head

scrape-now:
	docker compose exec api curl -s -X POST -H "X-API-Key: $${API_KEY:-dev-api-key-change-me}" \
		-H "Content-Type: application/json" -d '{}' http://localhost:8000/api/scraper/run

ps:
	docker compose ps

psql:
	docker compose exec db psql -U $${POSTGRES_USER:-ctscraper} -d $${POSTGRES_DB:-ctscraper}
