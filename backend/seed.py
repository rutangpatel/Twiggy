"""Load dataset/ into the empty restaurants and dishes tables. Run from backend/: uv run python seed.py"""
import asyncio
import json
from datetime import time
from decimal import Decimal
from pathlib import Path
from database_config import database

DATASET = Path(__file__).resolve().parent.parent / "dataset"
RESTAURANT_COLUMNS = ["id", "name", "city", "cuisine", "description", "lat", "lng", "rating", "open_time", "closing_time", "is_open", "price_band"]
DISH_COLUMNS = ["id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level", "allergens", "price", "prep_minutes", "rating"]

def load(filename):
    rows = json.loads((DATASET / filename).read_text(encoding = "utf-8"))
    for row in rows:
        row["rating"] = Decimal(str(row["rating"]))
        if "open_hours" in row:
            row["open_time"], row["closing_time"] = map(time.fromisoformat, row["open_hours"].split("-"))
    return rows

async def copy_and_check(conn, table, columns, rows):
    records = [tuple(row[column] for column in columns) for row in rows]
    await conn.copy_records_to_table(table, schema_name = "twiggy", columns = columns, records = records)
    stored = await conn.fetch(f"SELECT {', '.join(columns)} FROM twiggy.{table} ORDER BY id")
    if [tuple(row) for row in stored] != sorted(records, key = lambda record: record[0]):
        raise RuntimeError(f"{table}: stored rows do not match the dataset, rolling back")
    print(f"{table}: {len(stored)} rows loaded and verified")

async def main():
    restaurants, dishes = load("restaurants.json"), load("dishes.json")
    await database.connect()
    try:
        async with database.get_pool().acquire() as conn:
            async with conn.transaction():
                await copy_and_check(conn, "restaurants", RESTAURANT_COLUMNS, restaurants)
                await copy_and_check(conn, "dishes", DISH_COLUMNS, dishes)
    finally:
        await database.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
