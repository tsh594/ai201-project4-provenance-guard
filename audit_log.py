import sqlite3
import json
from datetime import datetime

DB_PATH = "audit.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content_id TEXT NOT NULL,
            creator_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            attribution TEXT,
            confidence REAL,
            signal_a REAL,
            signal_b REAL,
            signal_c REAL,
            status TEXT DEFAULT 'classified',
            appeal_reasoning TEXT
        )
    """)
    conn.commit()
    conn.close()

def log_entry(content_id, creator_id, attribution, confidence, signal_a, signal_b, signal_c=0.0, status="classified"):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    ts = datetime.utcnow().isoformat() + "Z"
    c.execute("""
        INSERT INTO audit_log 
        (content_id, creator_id, timestamp, attribution, confidence, signal_a, signal_b, signal_c, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (content_id, creator_id, ts, attribution, confidence, signal_a, signal_b, signal_c, status))
    conn.commit()
    conn.close()

def get_all_entries(limit=50):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("""
        SELECT * FROM audit_log ORDER BY id DESC LIMIT ?
    """, (limit,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def update_appeal(content_id, reasoning):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        UPDATE audit_log 
        SET status = 'under_review', appeal_reasoning = ?
        WHERE content_id = ?
    """, (reasoning, content_id))
    conn.commit()
    affected = c.rowcount
    conn.close()
    return affected > 0