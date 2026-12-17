#!/usr/bin/env bash
# =============================================================================
# dev.sh — one-command UpDress dev environment
#
# Usage:
#   ./scripts/dev.sh          # start everything (Docker + frontend)
#   ./scripts/dev.sh stop     # stop all Docker services
#   ./scripts/dev.sh reset    # wipe DB volume and restart fresh
#   ./scripts/dev.sh test     # run the backend test suite
#   ./scripts/dev.sh test-db  # run the upkeep tests on a throwaway database
#   ./scripts/dev.sh seed     # seed the DB with sample outfits + listings
#   ./scripts/dev.sh logs     # tail all service logs
# =============================================================================

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# ── Colours ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
info()    { echo -e "${CYAN}▶ $*${NC}"; }
success() { echo -e "${GREEN}✓ $*${NC}"; }
warn()    { echo -e "${YELLOW}⚠ $*${NC}"; }
error()   { echo -e "${RED}✗ $*${NC}" >&2; }

# ── Helpers ───────────────────────────────────────────────────────────────────
require() {
  if ! command -v "$1" &>/dev/null; then
    error "Required tool not found: $1"
    echo "  Install it and try again."
    exit 1
  fi
}

wait_for_port() {
  local host=$1 port=$2 label=$3 retries=30
  info "Waiting for $label on $host:$port …"
  while ! nc -z "$host" "$port" 2>/dev/null; do
    retries=$((retries - 1))
    if [[ $retries -eq 0 ]]; then
      error "$label did not become ready in time"
      exit 1
    fi
    sleep 1
  done
  success "$label is ready"
}

# ── Docker Desktop ────────────────────────────────────────────────────────────
ensure_docker() {
  if docker info &>/dev/null; then
    return
  fi
  if [[ "$(uname)" != "Darwin" ]]; then
    error "Docker daemon not running. Start it and try again."
    exit 1
  fi
  info "Docker daemon not running — launching Docker Desktop …"
  open -a Docker
  local retries=30
  while ! docker info &>/dev/null; do
    retries=$((retries - 1))
    if [[ $retries -eq 0 ]]; then
      error "Docker Desktop did not start in time"
      exit 1
    fi
    sleep 2
  done
  success "Docker Desktop is ready"
}

# ── .env setup ────────────────────────────────────────────────────────────────
ensure_env() {
  if [[ ! -f .env ]]; then
    info "Creating .env from .env.example …"
    cp .env.example .env
    warn ".env created — add your HF_API_KEY if you want CLIP classification"
  fi
}

# ── Commands ─────────────────────────────────────────────────────────────────
cmd_start() {
  require docker
  require node
  ensure_docker
  ensure_env

  echo ""
  echo "╔══════════════════════════════════════╗"
  echo "║        UpDress Dev Environment       ║"
  echo "╚══════════════════════════════════════╝"
  echo ""

  # 1. Start Docker services
  info "Starting Docker services (Postgres, Redis, API, workers) …"
  docker compose up -d --build

  # 2. Wait for DB and API
  wait_for_port localhost 5432 "PostgreSQL"
  wait_for_port localhost 6379 "Redis"

  # 3. Run migrations
  info "Running database migrations …"
  docker compose exec -T backend alembic upgrade head
  success "Migrations applied"

  # 4. Seed if empty
  OUTFIT_COUNT=$(docker compose exec -T db psql -U clothss -d clothss -tAc \
    "SELECT COUNT(*) FROM outfits;" 2>/dev/null || echo "0")
  if [[ "${OUTFIT_COUNT// /}" == "0" ]]; then
    info "Database is empty — loading products from brand stores in the background"
    info "First run takes 20-30 minutes and downloads a 600 MB image model; items appear as each store finishes"
    docker compose exec -d backend python -m app.services.catalog
  else
    info "Database already has data ($OUTFIT_COUNT outfits) — skipping seed"
  fi

  # 5. Wait for API
  wait_for_port localhost 8000 "FastAPI"

  # 6. Start frontend
  info "Starting frontend dev server …"
  (cd frontend && npm install --silent && npm run dev) &
  FRONTEND_PID=$!

  sleep 3
  echo ""
  echo "╔══════════════════════════════════════════╗"
  echo "║   Everything is running                   ║"
  echo "║                                           ║"
  echo "║   App      →  http://localhost:5173        ║"
  echo "║   API docs →  http://localhost:8000/docs   ║"
  echo "║   Health   →  http://localhost:8000/health ║"
  echo "╚══════════════════════════════════════════╝"
  echo ""
  echo "Press Ctrl+C to stop the frontend dev server"
  echo "(Docker services keep running — use './scripts/dev.sh stop' to shut them down)"
  echo ""

  # Keep script alive until Ctrl+C
  trap "kill $FRONTEND_PID 2>/dev/null; echo ''; info 'Frontend stopped. Docker services still running.'" INT TERM
  wait $FRONTEND_PID
}

cmd_stop() {
  info "Stopping all Docker services …"
  docker compose down
  success "All services stopped"
}

cmd_reset() {
  warn "This will DELETE all data in the database!"
  read -rp "Are you sure? (yes/no): " confirm
  if [[ "$confirm" != "yes" ]]; then
    info "Aborted"
    exit 0
  fi
  info "Wiping volumes and restarting …"
  docker compose down -v
  cmd_start
}

# Upkeep tests against a throwaway database in the local Postgres
cmd_test_db() {
  local db=upkeep_test
  docker compose exec -T db psql -q -U clothss -d clothss \
    -c "DROP DATABASE IF EXISTS $db" -c "CREATE DATABASE $db"
  export TEST_DATABASE_URL="postgresql+asyncpg://clothss:clothss@localhost:5432/$db"
  (cd backend && DATABASE_URL="$TEST_DATABASE_URL" .venv-test/bin/python -P -m alembic upgrade head)
  cmd_test tests/test_upkeep_database.py "$@"
}

cmd_test() {
  require python3

  VENV="$ROOT/backend/.venv-test"
  if [[ ! -d "$VENV" ]]; then
    info "Creating test virtualenv (Python 3.11) …"
    python3.11 -m venv "$VENV" 2>/dev/null || python3 -m venv "$VENV"
    "$VENV/bin/pip" install -q -e "$ROOT/backend[dev,jobs,worker]"
  fi

  info "Running test suite …"
  cd "$ROOT/backend"
  "$VENV/bin/python" -m pytest tests/ -v --tb=short "$@"
}

cmd_seed() {
  info "Seeding sample data …"
  if docker compose ps backend 2>/dev/null | grep -q "Up"; then
    docker compose exec -T backend python /app/scripts/seed_db.py
  else
    cd backend
    PYTHONPATH=. python scripts/seed_db.py
  fi
  success "Seed complete"
}

cmd_logs() {
  docker compose logs -f --tail=50
}

cmd_help() {
  echo "Usage: ./scripts/dev.sh [command]"
  echo ""
  echo "Commands:"
  echo "  (none)   Start everything (Docker + frontend)"
  echo "  stop     Stop all Docker services"
  echo "  reset    Wipe database and restart fresh"
  echo "  test     Run the backend test suite"
  echo "  seed     Seed sample outfits + listings into the database"
  echo "  logs     Tail all service logs"
  echo "  help     Show this message"
}

# ── Dispatch ─────────────────────────────────────────────────────────────────
case "${1:-start}" in
  start|"")  cmd_start ;;
  stop)      cmd_stop ;;
  reset)     cmd_reset ;;
  test)      shift; cmd_test "$@" ;;
  test-db)   shift; cmd_test_db "$@" ;;
  seed)      cmd_seed ;;
  logs)      cmd_logs ;;
  help|--help|-h) cmd_help ;;
  *)
    error "Unknown command: $1"
    cmd_help
    exit 1
    ;;
esac
