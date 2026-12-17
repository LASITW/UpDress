"""
Copy the catalogue from this computer's database to the live one, so the first
import online has only new products to look at. Refuses if the live one has data.

Run by deploy.sh --first, with the live settings loaded.
"""
import asyncio
import os
import sys

import asyncpg
from sqlalchemy.engine import make_url

LOCAL = os.environ.get("LOCAL_DATABASE_URL", "postgresql://clothss:clothss@localhost:5432/clothss")


async def main(tables: list[str]) -> None:
    url = make_url(os.environ["DATABASE_URL"])
    local = await asyncpg.connect(LOCAL)
    live = await asyncpg.connect(
        user=url.username, password=url.password, host=url.host, port=url.port, database=url.database,
        ssl="require" if url.port == 6543 else None, statement_cache_size=0,
    )
    async with live.transaction():
        for table in tables:
            if await live.fetchval(f'SELECT EXISTS (SELECT 1 FROM "{table}")'):
                sys.exit(f"The live {table} table already has data; nothing was copied")
        for table in tables:
            # Sample products are never shown, so they stay behind
            rows = [r[0] for r in await local.fetch(f'SELECT t::text FROM "{table}" t' + {
                "listings": " WHERE available",
                "outfits": " WHERE available",
                "outfit_items": " WHERE listing_id IN (SELECT id FROM listings WHERE available)"
                                " AND outfit_id IN (SELECT id FROM outfits WHERE available)",
            }.get(table, ""))]
            names = [r["column_name"] for r in await local.fetch(
                "SELECT column_name FROM information_schema.columns WHERE table_name = $1 "
                "AND table_schema = 'public' ORDER BY ordinal_position", table)]
            columns = ", ".join(f'"{n}"' for n in names)
            fields = ", ".join(f'(s.r)."{n}"' for n in names)
            for i in range(0, len(rows), 200):
                await live.execute(
                    f'INSERT INTO "{table}" ({columns}) SELECT {fields} FROM '
                    f'(SELECT v::"{table}" AS r FROM unnest($1::text[]) v) s', rows[i : i + 200])
            print(f"{table}: {len(rows)} rows", flush=True)
    await local.close()
    await live.close()


asyncio.run(main(sys.argv[1].split(",")))
