#!/usr/bin/env bash
# One-time setup of the live site. Run it yourself: it asks for the database
# password, which goes only to this computer and your Vercel project.
# Safe to run again if it stops partway.
#
#   ./scripts/setup-production.sh <supabase-project-ref> [alert webhook link]
set -euo pipefail
cd "$(dirname "$0")/.."

REF="${1:?Usage: ./scripts/setup-production.sh <supabase-project-ref> [alert webhook link]}"
WEBHOOK="${2:-}"
NAME=updress          # Vercel allows lowercase only
REGION=pdx1           # next to the database, in Oregon
ENV_FILE=.env.production
PYTHON=backend/.venv-test/bin/python
VERCEL="npx --yes vercel@latest"

# ── Database ─────────────────────────────────────────────────────────────────
# Asked for first, so nothing is created until it works
DEFAULT_HOST=aws-1-us-west-2.pooler.supabase.com
echo "Press Return to accept the host, unless Supabase shows another one under Connect > Transaction pooler."
read -rp "Host [$DEFAULT_HOST]: " HOST
HOST="${HOST:-$DEFAULT_HOST}"
[[ "$HOST" =~ ^[a-z0-9.-]+\.pooler\.supabase\.com$ ]] || { echo "That isn't a pooler host"; exit 1; }
read -rsp "Database password (hidden): " PASSWORD; echo

echo "Checking the password"
DB_REF="$REF" DB_HOST="$HOST" DB_PASSWORD="$PASSWORD" "$PYTHON" - <<'PY' || exit 1
import asyncio, os, sys
import asyncpg

async def main():
    try:
        db = await asyncpg.connect(
            user=f"postgres.{os.environ['DB_REF']}", password=os.environ["DB_PASSWORD"], host=os.environ["DB_HOST"],
            port=6543, database="postgres", ssl="require", statement_cache_size=0, timeout=20)
        await db.fetchval("SELECT 1")
        await db.close()
    except Exception as e:
        sys.exit(f"Couldn't connect ({type(e).__name__}). Check the host and password, then run this again. "
                 "You can reset the password in Supabase under Database settings.")

asyncio.run(main())
PY
echo "Connected"
ENCODED=$(PASSWORD="$PASSWORD" python3 -c 'import os, urllib.parse; print(urllib.parse.quote(os.environ["PASSWORD"], safe=""))')

# ── Vercel project ───────────────────────────────────────────────────────────
if [[ ! -d .vercel ]]; then
  $VERCEL project inspect "$NAME" </dev/null >/dev/null 2>&1 || $VERCEL project create "$NAME" </dev/null
  $VERCEL link --yes --project "$NAME" </dev/null
fi

# ── Settings ─────────────────────────────────────────────────────────────────
SECRET=$(grep '^SECRET_KEY=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- || true)
umask 077   # only you can read the file
cat > "$ENV_FILE" <<VARS
DATABASE_URL=postgresql+asyncpg://postgres.$REF:$ENCODED@$HOST:6543/postgres
SECRET_KEY=${SECRET:-$(openssl rand -hex 32)}
ENVIRONMENT=production
CATALOG_SOURCES=stores
ALERT_WEBHOOK_URL=$WEBHOOK
VARS

# Read on descriptor 3, so the commands inside can't swallow the rest of the list
while IFS='=' read -r -u 3 name value; do
  [[ -n "$value" ]] || continue
  printf '%s' "$value" | $VERCEL env add "$name" --environment production --sensitive --force --yes >/dev/null
  echo "Saved $name"
done 3< "$ENV_FILE"

# ── Backup storage ───────────────────────────────────────────────────────────
if $VERCEL env ls production </dev/null 2>&1 | grep -q BLOB_; then
  echo "Backup storage is already there"
else
  $VERCEL blob create-store "$NAME-backups" --access private --region "$REGION" --environment production --yes </dev/null
fi
echo "Setup finished. Nothing is online yet."
