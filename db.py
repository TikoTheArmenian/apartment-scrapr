import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from config import settings


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY,
                post_id TEXT UNIQUE,
                post_url TEXT,
                author_name TEXT,
                author_profile_url TEXT,
                raw_text TEXT,
                listing_type TEXT,
                price TEXT,
                price_value INTEGER,
                location TEXT,
                bedrooms INTEGER,
                bathrooms INTEGER,
                available_date TEXT,
                duration TEXT,
                amenities TEXT,
                contact_info TEXT,
                post_summary TEXT,
                confidence REAL,
                source_group TEXT,
                scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS scan_runs (
                id INTEGER PRIMARY KEY,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                finished_at TIMESTAMP,
                posts_seen INTEGER DEFAULT 0,
                inserted_count INTEGER DEFAULT 0,
                parse_errors INTEGER DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_listings_active_scraped
            ON listings (is_active, scraped_at DESC);
            """
        )
        conn.commit()
    finally:
        conn.close()


def is_duplicate(post_id: str) -> bool:
    conn = get_conn()
    try:
        row = conn.execute('SELECT 1 FROM listings WHERE post_id = ? LIMIT 1', (post_id,)).fetchone()
        return row is not None
    finally:
        conn.close()


def _parse_price_value(price: Optional[str]) -> Optional[int]:
    if not price:
        return None
    match = re.search(r'(\d[\d,]*)', price)
    if not match:
        return None
    try:
        return int(match.group(1).replace(',', ''))
    except ValueError:
        return None


def save_listing(post: Dict[str, Any], parsed: Dict[str, Any]) -> bool:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO listings (
                post_id,
                post_url,
                author_name,
                author_profile_url,
                raw_text,
                listing_type,
                price,
                price_value,
                location,
                bedrooms,
                bathrooms,
                available_date,
                duration,
                amenities,
                contact_info,
                post_summary,
                confidence,
                source_group,
                scraped_at,
                is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, 1)
            """,
            (
                post.get('id'),
                post.get('url'),
                post.get('author_name'),
                post.get('author_profile_url'),
                post.get('text'),
                parsed.get('listing_type'),
                parsed.get('price'),
                _parse_price_value(parsed.get('price')),
                parsed.get('location'),
                parsed.get('bedrooms'),
                parsed.get('bathrooms'),
                parsed.get('available_date'),
                parsed.get('duration'),
                json.dumps(parsed.get('amenities') or []),
                parsed.get('contact_info'),
                parsed.get('post_summary'),
                parsed.get('confidence'),
                post.get('source_group'),
            ),
        )
        conn.commit()
        return conn.total_changes > 0
    finally:
        conn.close()


def record_scan_run(posts_seen: int, inserted_count: int, parse_errors: int) -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO scan_runs (started_at, finished_at, posts_seen, inserted_count, parse_errors)
            VALUES (CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, ?, ?, ?)
            """,
            (posts_seen, inserted_count, parse_errors),
        )
        conn.commit()
    finally:
        conn.close()


def get_last_scan() -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute(
            'SELECT started_at, finished_at, posts_seen, inserted_count, parse_errors FROM scan_runs ORDER BY id DESC LIMIT 1'
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_listings(
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    bedrooms: Optional[int] = None,
    listing_type: Optional[str] = None,
    sort: str = 'newest',
    limit: int = 100,
) -> List[Dict[str, Any]]:
    where_parts = ['is_active = 1']
    params: List[Any] = []

    if min_price is not None:
        where_parts.append('price_value IS NOT NULL AND price_value >= ?')
        params.append(min_price)

    if max_price is not None:
        where_parts.append('price_value IS NOT NULL AND price_value <= ?')
        params.append(max_price)

    if bedrooms is not None:
        where_parts.append('bedrooms = ?')
        params.append(bedrooms)

    if listing_type and listing_type != 'all':
        where_parts.append('listing_type = ?')
        params.append(listing_type)

    order_by = 'scraped_at DESC'
    if sort == 'price_asc':
        order_by = 'price_value IS NULL, price_value ASC, scraped_at DESC'
    elif sort == 'confidence_desc':
        order_by = 'confidence DESC, scraped_at DESC'

    sql = f"""
        SELECT * FROM listings
        WHERE {' AND '.join(where_parts)}
        ORDER BY {order_by}
        LIMIT ?
    """
    params.append(limit)

    conn = get_conn()
    try:
        rows = conn.execute(sql, tuple(params)).fetchall()
    finally:
        conn.close()

    now = datetime.now(timezone.utc)
    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item['amenities'] = json.loads(item.get('amenities') or '[]')
        except json.JSONDecodeError:
            item['amenities'] = []

        scraped_at = item.get('scraped_at')
        is_new = False
        if scraped_at:
            try:
                dt = datetime.fromisoformat(str(scraped_at).replace(' ', 'T')).replace(tzinfo=timezone.utc)
                is_new = (now - dt).total_seconds() <= 15 * 60
            except ValueError:
                is_new = False
        item['is_new'] = is_new
        results.append(item)

    return results
