# =============================================================================
# UpDress Makefile — common dev commands
# Run `make help` to see all targets
# =============================================================================

.PHONY: help start stop reset test seed logs build migrate frontend shell-backend

PYTHON := backend/.venv-test/bin/python
PYTEST  := backend/.venv-test/bin/python -m pytest

# ── Help ─────────────────────────────────────────────────────────────────────
help:
	@echo ""
	@echo "  UpDress Dev Commands"
	@echo "  ────────────────────────────────────────"
	@echo "  make start        Start everything (Docker + frontend)"
	@echo "  make stop         Stop all Docker services"
	@echo "  make reset        Wipe DB and restart fresh"
	@echo "  make test         Run the full backend test suite"
	@echo "  make test-watch   Run tests and re-run on file change"
	@echo "  make seed         Insert sample data into the database"
	@echo "  make logs         Tail all service logs"
	@echo "  make migrate      Run Alembic migrations"
	@echo "  make build        Rebuild Docker images"
	@echo "  make frontend     Start only the frontend dev server"
	@echo "  make shell        Open a shell in the backend container"
	@echo ""

# ── Dev lifecycle ─────────────────────────────────────────────────────────────
start:
	@./scripts/dev.sh start

stop:
	@./scripts/dev.sh stop

reset:
	@./scripts/dev.sh reset

logs:
	@docker compose logs -f --tail=50

build:
	@docker compose build

# ── Database ──────────────────────────────────────────────────────────────────
migrate:
	@docker compose exec backend alembic upgrade head

seed:
	@./scripts/dev.sh seed

# ── Tests ─────────────────────────────────────────────────────────────────────
test:
	@./scripts/dev.sh test

test-watch:
	@./scripts/dev.sh test --looponfail 2>/dev/null || \
	 ./scripts/dev.sh test -f  # fallback if looponfail not supported

# Specific test groups
test-unit:
	@./scripts/dev.sh test tests/test_preference_engine.py tests/test_deck_curator.py \
	  tests/test_brand_recommender.py tests/test_similar_items.py

test-scrapers:
	@./scripts/dev.sh test tests/test_scraper_*.py

test-api:
	@./scripts/dev.sh test tests/test_api_*.py

test-security:
	@./scripts/dev.sh test tests/test_api_security.py -v

# ── Frontend ──────────────────────────────────────────────────────────────────
frontend:
	@cd frontend && npm install && npm run dev

# ── Utilities ─────────────────────────────────────────────────────────────────
shell:
	@docker compose exec backend bash

shell-db:
	@docker compose exec db psql -U clothss -d clothss
