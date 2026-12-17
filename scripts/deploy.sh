#!/usr/bin/env bash
# Test, back up, update the database and publish the live site.
#
#   ./scripts/deploy.sh            publish what's in this folder
#   ./scripts/deploy.sh --first    also copy this computer's catalogue up, once
#   ./scripts/deploy.sh --undo     go back to the previous version of the site
set -euo pipefail
cd "$(dirname "$0")/.."
VERCEL="npx --yes vercel@latest"
PYTHON="$PWD/backend/.venv-test/bin/python"
# Everything but people: swipes and saves made on this computer stay here
CATALOGUE="brands,listings,outfits,outfit_items,scrape_jobs"

[[ "${1:-}" == --undo ]] && exec $VERCEL rollback
[[ -f .env.production ]] || { echo "Run ./scripts/setup-production.sh first"; exit 1; }

live() { (cd backend && set -a && source ../.env.production && set +a && "$PYTHON" "$@"); }

(cd backend && "$PYTHON" -m pytest -q)
(cd frontend && npm run lint && npm run build)

if [[ "${1:-}" != --first ]]; then
  mkdir -p backups
  live -m app.services.upkeep backup "../backups/before-deploy-$(date +%Y%m%d-%H%M%S).jsonl.gz"
fi
live -P -m alembic upgrade head
if [[ "${1:-}" == --first ]]; then
  live ../scripts/copy_catalogue.py "$CATALOGUE"
fi
$VERCEL deploy --prod --yes
