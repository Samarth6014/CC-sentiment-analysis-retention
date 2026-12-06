"""
Storage layer for ShopSense.

Two interchangeable backends with the same methods:

    SupabaseStore  - used when SUPABASE_URL and SUPABASE_KEY are set in .env
    SQLiteStore    - local file database, used as a fallback (no setup needed)

The rest of the app only calls these methods, so it does not care which
database is in use.
"""

import os
import sqlite3
import threading


class SQLiteStore:
    name = "SQLite"

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    customer_name TEXT NOT NULL,
                    customer_email TEXT NOT NULL,
                    rating INTEGER NOT NULL,
                    review_text TEXT NOT NULL,
                    sentiment TEXT NOT NULL,
                    polarity REAL NOT NULL,
                    subjectivity REAL NOT NULL,
                    action TEXT NOT NULL,
                    coupon_code TEXT,
                    follow_up_status TEXT NOT NULL DEFAULT 'None',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS text_analyses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    input_text TEXT NOT NULL,
                    sentiment TEXT NOT NULL,
                    polarity REAL,
                    subjectivity REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def count_reviews(self):
        with self._connect() as db:
            return db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]

    def list_reviews(self, product_id=None):
        with self._connect() as db:
            if product_id is None:
                rows = db.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM reviews WHERE product_id = ? ORDER BY id DESC", (product_id,)
                ).fetchall()
        return [dict(r) for r in rows]

    def insert_review(self, review):
        columns = ", ".join(review.keys())
        marks = ", ".join("?" for _ in review)
        with self._lock, self._connect() as db:
            cursor = db.execute(
                f"INSERT INTO reviews ({columns}) VALUES ({marks})", tuple(review.values())
            )
            return cursor.lastrowid

    def mark_contacted(self, review_id):
        with self._connect() as db:
            db.execute("UPDATE reviews SET follow_up_status = 'Contacted' WHERE id = ?", (review_id,))

    def save_text_analysis(self, record):
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO text_analyses (input_text, sentiment, polarity, subjectivity) VALUES (?, ?, ?, ?)",
                (record["input_text"], record["sentiment"], record["polarity"], record["subjectivity"]),
            )
            return cursor.lastrowid


class SupabaseStore:
    name = "Supabase"

    def __init__(self, url, key):
        from supabase import create_client
        self.client = create_client(url, key)
        # Fail fast if the reviews table is missing, so we can fall back to SQLite
        self.client.table("reviews").select("id").limit(1).execute()

    def count_reviews(self):
        result = self.client.table("reviews").select("id", count="exact").limit(1).execute()
        return result.count or 0

    def list_reviews(self, product_id=None):
        query = self.client.table("reviews").select("*")
        if product_id is not None:
            query = query.eq("product_id", product_id)
        return query.order("id", desc=True).execute().data or []

    def insert_review(self, review):
        result = self.client.table("reviews").insert(review).execute()
        return result.data[0]["id"] if result.data else None

    def mark_contacted(self, review_id):
        self.client.table("reviews").update({"follow_up_status": "Contacted"}).eq("id", review_id).execute()

    def save_text_analysis(self, record):
        # Same table as the original SmartText AI project
        result = self.client.table("text_analyses").insert(record).execute()
        return result.data[0].get("id") if result.data else None


def create_store(base_dir, logger):
    """Use Supabase if configured and reachable, otherwise SQLite."""
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")

    if url and key:
        try:
            store = SupabaseStore(url, key)
            logger.warning("ShopSense storage: Supabase")
            return store
        except Exception:
            logger.exception("Supabase unavailable (check keys and that the 'reviews' table exists). "
                             "Falling back to SQLite.")

    path = os.getenv("DB_PATH", os.path.join(base_dir, "shopsense.db"))
    logger.warning("ShopSense storage: SQLite (%s)", path)
    return SQLiteStore(path)
