COMPOSE = docker compose
PY = $(COMPOSE) exec -T backend python
# Alembic runs through the one-shot migrate service: it is the only container
# that holds owner (DDL) credentials (T-108).
ALEMBIC = $(COMPOSE) run --rm migrate alembic

.DEFAULT_GOAL := help
.PHONY: help up down restart ps logs logs-backend logs-nginx logs-db \
        build pull test lint fmt typecheck migrate revision seed \
        db-shell psql health dev-frontend clean-backup backup

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-18s\033[0m %s\n",$$1,$$2}'

up: ## Build and start the full stack
	$(COMPOSE) up -d --build

down: ## Stop the stack (data is kept in the pgdata volume)
	$(COMPOSE) down

restart: ## Restart the stack
	$(COMPOSE) restart

ps: ## Show container status
	$(COMPOSE) ps

logs: ## Tail all logs
	$(COMPOSE) logs -f --tail=100

logs-backend: ## Tail backend logs
	$(COMPOSE) logs -f --tail=100 backend

logs-nginx: ## Tail nginx logs
	$(COMPOSE) logs -f --tail=100 nginx

logs-db: ## Tail database logs
	$(COMPOSE) logs -f --tail=100 db

build: ## (Re)build images
	$(COMPOSE) build

pull: ## Pull base images
	$(COMPOSE) pull

test: ## Run backend tests (unit + integration) inside the compose network
	$(COMPOSE) up -d db
	. ./.env && $(COMPOSE) run --rm -e TEST_DATABASE_URL="postgresql+psycopg://$${POSTGRES_USER}:$${POSTGRES_PASSWORD}@db:5432/inventory_test" backend python -m pytest -q

lint: ## Backend lint (ruff)
	$(COMPOSE) exec -T backend ruff check app tests

fmt: ## Backend format (ruff format)
	$(COMPOSE) exec -T backend ruff format app tests

typecheck: ## Backend mypy
	$(COMPOSE) exec -T backend mypy app

migrate: ## Apply migrations up to head
	$(ALEMBIC) upgrade head

revision: ## Autogenerate a migration: make revision m="add table x"
	$(ALEMBIC) revision --autogenerate -m "$(m)"

seed: ## Seed reference data (permissions, roles, admin)
	$(PY) -m app.seed

seed-demo: ## Seed demo inventory data (categories, items, transactions)
	$(PY) -m app.seed_demo --profile demo

seed-volume: ## Seed volume data set (NFR-02): make seed-volume items=5000 tx=10000
	$(PY) -m app.seed_demo --profile volume --items $(or $(items),5000) --transactions $(or $(tx),10000)

docs-api: ## Export the OpenAPI spec to docs/api.md and review descriptions
	# streamed to stdout instead of a bind mount: Docker Desktop on this
	# host cannot mount WSL paths (silently becomes an empty dir)
	$(COMPOSE) run --rm -T backend sh -c "python -m app.docs_export /tmp/api.md >/dev/null && cat /tmp/api.md" > docs/api.md

db-shell: ## Open psql inside the db container
	$(COMPOSE) exec db psql -U $$POSTGRES_USER $$POSTGRES_DB

health: ## Check the API health endpoint through nginx
	@curl -fsS http://127.0.0.1:$${NGINX_HTTP_PORT:-8080}/api/v1/health && echo

dev-frontend: ## Run the Vite dev server with hot reload (host)
	cd frontend && npm run dev

clean-backup: ## Remove local backup artifacts (does not touch the DB volume)
	rm -f backups/*.dump backups/*.dump.sha256

backup: ## Dump the database to backups/ (scripts/backup.sh)
	scripts/backup.sh
