import sqlite3

from config import settings


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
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

    # Один замер в день на период. Повторная запись — обновление.
    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_weight_date_period
        ON weight_log(date, period)
    """)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_food_log_date ON food_log(date)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_weight_log_date ON weight_log(date)")

    conn.commit()
    conn.close()


def get_food_from_cache(name: str, brand: str | None = None) -> dict | None:
    """Трёхуровневый поиск: name+brand -> name -> подстрока."""
    conn = get_conn()

    if brand:
        row = conn.execute(
            "SELECT * FROM food_cache WHERE LOWER(name)=LOWER(?) AND LOWER(brand)=LOWER(?)",
            (name, brand),
        ).fetchone()
        if row:
            conn.close()
            return dict(row)

    row = conn.execute(
        "SELECT * FROM food_cache WHERE LOWER(name)=LOWER(?) "
        "ORDER BY verified DESC, LENGTH(name) ASC LIMIT 1",
        (name,),
    ).fetchone()
    if row:
        conn.close()
        return dict(row)

    row = conn.execute(
        "SELECT * FROM food_cache "
        "WHERE LOWER(name) LIKE '%' || LOWER(?) || '%' "
        "   OR LOWER(?) LIKE '%' || LOWER(name) || '%' "
        "ORDER BY verified DESC, LENGTH(name) ASC LIMIT 1",
        (name, name),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def save_food_to_cache(
    name: str,
    brand: str | None,
    kcal: float,
    protein: float,
    fat: float,
    carbs: float,
    fiber: float,
    source: str,
    verified: int,
) -> None:
    """NULL в brand ломает UNIQUE(name, brand) — нормализуем в пустую строку."""
    conn = get_conn()
    conn.execute("""
        INSERT OR REPLACE INTO food_cache
        (name, brand, kcal, protein, fat, carbs, fiber, source, verified)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, brand or "", kcal, protein, fat, carbs, fiber or 0, source, verified))
    conn.commit()
    conn.close()


def upsert_weight(date: str, time: str, weight_kg: float, period: str) -> None:
    conn = get_conn()
    conn.execute("""
        INSERT INTO weight_log (date, time, weight_kg, period)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(date, period) DO UPDATE SET
            time=excluded.time,
            weight_kg=excluded.weight_kg
    """, (date, time, weight_kg, period))
    conn.commit()
    conn.close()


def insert_food_log(
    date: str,
    time: str,
    slot: str,
    items_json: str,
    kcal: float,
    protein: float,
    fat: float,
    carbs: float,
    fiber: float,
) -> None:
    conn = get_conn()
    conn.execute("""
        INSERT INTO food_log (date, time, slot, items_json, kcal, protein, fat, carbs, fiber)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (date, time, slot, items_json, kcal, protein, fat, carbs, fiber))
    conn.commit()
    conn.close()