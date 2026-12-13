import sqlite3

from config import settings


def get_conn():
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS food_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            brand TEXT NOT NULL DEFAULT '',
            kcal REAL NOT NULL,
            protein REAL NOT NULL,
            fat REAL NOT NULL,
            carbs REAL NOT NULL,
            fiber REAL DEFAULT 0,
            source TEXT DEFAULT 'manual',
            verified INTEGER DEFAULT 0,
            UNIQUE(name, brand)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS food_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            slot TEXT NOT NULL,
            items_json TEXT NOT NULL,
            kcal REAL NOT NULL,
            protein REAL NOT NULL,
            fat REAL NOT NULL,
            carbs REAL NOT NULL,
            fiber REAL DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS weight_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            weight_kg REAL NOT NULL,
            period TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def get_food_from_cache(name: str, brand: str | None = None):
    """Если brand задан — ищем строго по паре. Если нет — по имени (любой бренд)."""
    conn = get_conn()
    if brand:
        row = conn.execute(
            "SELECT * FROM food_cache WHERE LOWER(name)=LOWER(?) AND LOWER(brand)=LOWER(?)",
            (name, brand),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM food_cache WHERE LOWER(name)=LOWER(?) LIMIT 1",
            (name,),
        ).fetchone()
    conn.close()
    return dict(row) if row else None


def save_food_to_cache(name, brand, kcal, protein, fat, carbs, fiber, source, verified):
    """NULL заменяется на '' — иначе UNIQUE(name, brand) в SQLite не работает:
    два NULL считаются разными значениями, и в кеше появляются дубли."""
    conn = get_conn()
    conn.execute("""
        INSERT OR REPLACE INTO food_cache
        (name, brand, kcal, protein, fat, carbs, fiber, source, verified)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, brand or "", kcal, protein, fat, carbs, fiber, source, verified))
    conn.commit()
    conn.close()